//! `find_calls(text, names)`: the calls to some functions in a Typst source,
//! read with Typst's parser (comments, nesting, escapes, multi-line calls),
//! for the tools that read or rewrite the sources (references, timings...).

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList};
use typst::syntax::ast;
use typst::syntax::{parse, LinkedNode, SyntaxKind};

/// Character offsets of the byte offsets (Python indexes strings by character).
struct Chars(Vec<usize>);
impl Chars {
    fn new(text: &str) -> Self {
        let mut at = vec![0; text.len() + 1];
        let mut n = 0;
        for (b, c) in text.char_indices() {
            for i in 0..c.len_utf8() {
                at[b + i] = n;
            }
            n += 1;
        }
        at[text.len()] = n;
        Chars(at)
    }
    fn of(&self, b: usize) -> usize {
        self.0[b]
    }
}

/// The function name of a callee: `f`, `pkg.f` -> `f`.
fn callee_name(e: ast::Expr) -> Option<String> {
    match e {
        ast::Expr::Ident(i) => Some(i.as_str().to_string()),
        ast::Expr::FieldAccess(f) => Some(f.field().as_str().to_string()),
        _ => None,
    }
}

/// The value of a string or label expression.
fn value_of(node: &LinkedNode) -> Option<String> {
    match node.cast::<ast::Expr>()? {
        ast::Expr::Str(s) => Some(s.get().to_string()),
        ast::Expr::Label(l) => Some(l.get().to_string()),
        _ => None,
    }
}

fn arg<'py>(
    py: Python<'py>,
    chars: &Chars,
    node: &LinkedNode,
) -> PyResult<Option<Bound<'py, PyDict>>> {
    let d = PyDict::new(py);
    let (name, value) = match node.kind() {
        SyntaxKind::Named => {
            let named = node.cast::<ast::Named>().unwrap();
            let value = node
                .children()
                .filter(|c| c.cast::<ast::Expr>().is_some())
                .last();
            (Some(named.name().as_str().to_string()), value)
        }
        SyntaxKind::Spread => (None, None),
        _ if node.cast::<ast::Expr>().is_some() => (None, Some(node.clone())),
        _ => return Ok(None), // parentheses, commas, spaces, comments
    };
    let r = node.range();
    d.set_item("start", chars.of(r.start))?;
    d.set_item("end", chars.of(r.end))?;
    d.set_item("name", name)?;
    match value {
        Some(v) => {
            d.set_item("kind", v.kind().name())?;
            d.set_item("value", value_of(&v))?;
            d.set_item("value_start", chars.of(v.range().start))?;
            d.set_item("value_end", chars.of(v.range().end))?;
        }
        None => {
            d.set_item("kind", node.kind().name())?;
            d.set_item("value", None::<String>)?;
        }
    }
    Ok(Some(d))
}

fn walk<'py>(
    py: Python<'py>,
    chars: &Chars,
    node: LinkedNode,
    names: &[String],
    out: &Bound<'py, PyList>,
) -> PyResult<()> {
    if let Some(call) = node.cast::<ast::FuncCall>() {
        if let Some(name) = callee_name(call.callee()).filter(|n| names.contains(n)) {
            let d = PyDict::new(py);
            let r = node.range();
            d.set_item("name", name)?;
            d.set_item("start", chars.of(r.start))?;
            d.set_item("end", chars.of(r.end))?;
            let args = PyList::empty(py);
            // the Args node: `(...)` then the trailing content blocks
            let (mut open, mut close) = (None, None);
            if let Some(a) = node.children().find(|c| c.kind() == SyntaxKind::Args) {
                for c in a.children() {
                    match c.kind() {
                        SyntaxKind::LeftParen if open.is_none() => {
                            open = Some(chars.of(c.offset()))
                        }
                        SyntaxKind::RightParen => close = Some(chars.of(c.offset())),
                        _ => {}
                    }
                    if let Some(x) = arg(py, chars, &c)? {
                        args.append(x)?;
                    }
                }
            }
            d.set_item("open", open)?;
            d.set_item("close", close)?;
            d.set_item("args", args)?;
            out.append(d)?;
        }
    }
    for c in node.children() {
        walk(py, chars, c, names, out)?;
    }
    Ok(())
}

/// The calls to the functions `names` (by their name: `f(...)`, `pkg.f(...)`)
/// in a Typst file (markup), in source order, nested ones too:
/// `[{name, start, end, open, close, args}]` (`open`, `close`: the
/// parentheses, None for `f[…]`), `args` each `{name (a named argument),
/// kind (Typst's syntax kind of the value: "string", "label", "content
/// block"...), value (of a string, unescaped, or a label, without <>),
/// start, end (the argument), value_start, value_end}`. Offsets are
/// character indexes into `text`.
#[pyfunction]
pub fn find_calls<'py>(
    py: Python<'py>,
    text: &str,
    names: Vec<String>,
) -> PyResult<Bound<'py, PyList>> {
    let root = parse(text);
    let chars = Chars::new(text);
    let out = PyList::empty(py);
    walk(py, &chars, LinkedNode::new(&root), &names, &out)?;
    Ok(out)
}

fn walk_nodes<'py>(
    py: Python<'py>,
    chars: &Chars,
    node: LinkedNode,
    names: &[String],
    out: &Bound<'py, PyList>,
) -> PyResult<()> {
    let r = node.range();
    let item = |kind: &str| -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        d.set_item("kind", kind)?;
        d.set_item("start", chars.of(r.start))?;
        d.set_item("end", chars.of(r.end))?;
        Ok(d)
    };
    if let Some(h) = node.cast::<ast::Heading>() {
        let d = item("heading")?;
        d.set_item("level", h.depth().get())?;
        match node.children().find(|c| c.kind() == SyntaxKind::Markup) {
            Some(b) => {
                d.set_item("body_start", chars.of(b.range().start))?;
                d.set_item("body_end", chars.of(b.range().end))?;
            }
            None => {
                d.set_item("body_start", chars.of(r.end))?;
                d.set_item("body_end", chars.of(r.end))?;
            }
        }
        // its label (`= Title <label>`): in the heading, else right after it
        let label = node
            .children()
            .chain(
                node.children()
                    .filter(|c| c.kind() == SyntaxKind::Markup)
                    .flat_map(|b| b.children()),
            )
            .find(|c| c.kind() == SyntaxKind::Label)
            .or_else(|| {
                node.next_sibling()
                    .filter(|c| c.kind() == SyntaxKind::Label)
            })
            .and_then(|l| l.cast::<ast::Label>().map(|l| l.get().to_string()));
        d.set_item("label", label)?;
        out.append(d)?;
    } else if let Some(inc) = node.cast::<ast::ModuleInclude>() {
        let d = item("include")?;
        let path = match inc.source() {
            ast::Expr::Str(s) => Some(s.get().to_string()),
            _ => None,
        };
        d.set_item("path", path)?;
        out.append(d)?;
    } else if let Some(call) = node.cast::<ast::FuncCall>() {
        if let Some(name) = callee_name(call.callee()).filter(|n| names.contains(n)) {
            let d = item("call")?;
            d.set_item("name", name)?;
            out.append(d)?;
        }
    }
    for c in node.children() {
        walk_nodes(py, chars, c, names, out)?;
    }
    Ok(())
}

/// The structure of a Typst file (markup), in source order: its headings
/// (`{kind: "heading", level, label (None: none), start, end, body_start,
/// body_end}`), its
/// `#include`s (`{kind: "include", path (None when not a string), start,
/// end}`) and the calls to the functions `names` (`{kind: "call", name,
/// start, end}`). Offsets are character indexes into `text`; what is in
/// comments and raw blocks is not there.
#[pyfunction]
pub fn find_nodes<'py>(
    py: Python<'py>,
    text: &str,
    names: Vec<String>,
) -> PyResult<Bound<'py, PyList>> {
    let root = parse(text);
    let chars = Chars::new(text);
    let out = PyList::empty(py);
    walk_nodes(py, &chars, LinkedNode::new(&root), &names, &out)?;
    Ok(out)
}
