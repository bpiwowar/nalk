//! The Typst world of a deck: the course directory as the project root,
//! packages from a directory of the caller's first (cathedra's own Typst
//! packages, `@local/cathedra:<version>`, in the layout `--package-path`
//! reads), else as the typst CLI finds them (data and cache directories,
//! Typst Universe), fonts shared by every world of the process.

use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::{Arc, LazyLock};

use parking_lot::Mutex;
use typst::diag::FileResult;
use typst::foundations::{Bytes, Datetime, Dict, Duration, IntoValue};
use typst::syntax::{FileId, RootedPath, Source, VirtualPath, VirtualRoot};
use typst::text::{Font, FontBook};
use typst::utils::LazyHash;
use typst::{Library, LibraryExt, World};
use typst_kit::datetime::Time;
use typst_kit::diagnostics::DiagnosticWorld;
use typst_kit::downloader::SystemDownloader;
use typst_kit::files::{FileLoader, FileStore, FsRoot, SystemFiles};
use typst_kit::fonts::FontStore;
use typst_kit::packages::{FsPackages, SystemPackages};

/// Font stores by font directories: scanning the system fonts takes a while,
/// it is done once per process.
// Faster startup once typst-kit stops reading every system font file to
// index it: https://github.com/typst/typst/issues/8561
static FONTS: LazyLock<Mutex<HashMap<Vec<PathBuf>, Arc<FontStore>>>> =
    LazyLock::new(Default::default);

pub fn fonts(paths: &[PathBuf]) -> Arc<FontStore> {
    let mut all = FONTS.lock();
    all.entry(paths.to_vec())
        .or_insert_with(|| {
            let mut store = FontStore::new();
            for p in paths {
                store.extend(typst_kit::fonts::scan(p));
            }
            store.extend(typst_kit::fonts::system());
            store.extend(typst_kit::fonts::embedded());
            Arc::new(store)
        })
        .clone()
}

pub fn library(inputs: &HashMap<String, String>) -> LazyHash<Library> {
    let dict: Dict = inputs
        .iter()
        .map(|(k, v)| (k.as_str().into(), v.as_str().into_value()))
        .collect();
    LazyHash::new(Library::builder().with_inputs(dict).build())
}

/// The files of a world: a package of the caller's directory when it has
/// it, else the system's (the project, the system's packages).
pub struct Files {
    own: Option<FsPackages>,
    system: SystemFiles,
}

impl Files {
    /// The root a file is in.
    fn root(&self, id: FileId) -> FileResult<FsRoot> {
        if let (VirtualRoot::Package(spec), Some(own)) = (id.root(), &self.own) {
            if let Some(root) = own.obtain(spec) {
                return Ok(root);
            }
        }
        self.system.root(id)
    }

    /// A file's path on disk.
    pub fn resolve(&self, id: FileId) -> FileResult<PathBuf> {
        self.root(id)?.resolve(id.vpath())
    }
}

impl FileLoader for Files {
    fn load(&self, id: FileId) -> FileResult<Bytes> {
        self.root(id)?.load(id.vpath())
    }
}

pub struct SlidesWorld {
    root: PathBuf,
    workdir: PathBuf,
    main: FileId,
    library: LazyHash<Library>,
    fonts: Arc<FontStore>,
    files: FileStore<Files>,
    now: Time,
}

impl SlidesWorld {
    /// `packages`: a directory of packages (`<namespace>/<name>/<version>`)
    /// served before any other.
    pub fn new(
        root: &Path,
        main: &Path,
        packages: Option<&Path>,
        fonts: Arc<FontStore>,
        library: LazyHash<Library>,
    ) -> Result<Self, String> {
        let root = root
            .canonicalize()
            .map_err(|e| format!("root {}: {e}", root.display()))?;
        let main_path = main
            .canonicalize()
            .map_err(|e| format!("{}: {e}", main.display()))?;
        let vpath = VirtualPath::virtualize(&root, &main_path)
            .map_err(|_| format!("{} is not under {}", main.display(), root.display()))?;
        // File ids are interned for the whole process and never freed (about
        // 2^16 of them): fine for paths, not for ids made per compilation:
        // https://github.com/typst/typst/issues/7434
        let main = RootedPath::new(VirtualRoot::Project, vpath).intern();
        let user_agent = concat!("cathedra/", env!("CARGO_PKG_VERSION"));
        let packages_system = SystemPackages::new(SystemDownloader::new(user_agent));
        Ok(Self {
            workdir: std::env::current_dir().unwrap_or_else(|_| root.clone()),
            files: FileStore::new(Files {
                own: packages.map(FsPackages::new),
                system: SystemFiles::new(FsRoot::new(root.clone()), packages_system),
            }),
            root,
            main,
            library,
            fonts,
            now: Time::system(),
        })
    }

    pub fn set_library(&mut self, library: LazyHash<Library>) {
        self.library = library;
    }

    /// Prepares a new compilation: the files are read again (the sources
    /// edited in place, so that typst's incremental compilation applies).
    // Every file is read and hashed again, even an unchanged image: each
    // recompilation pays for all of them until
    // https://github.com/typst/typst/issues/9013
    pub fn reset(&mut self) {
        self.files.reset();
        self.now.reset();
    }

    /// A file's path on disk (a package's: in its cache).
    pub fn path(&self, id: FileId) -> Option<PathBuf> {
        self.files.loader().resolve(id).ok()
    }

    /// The files the last compilation read.
    pub fn dependencies(&mut self) -> Vec<PathBuf> {
        let (loader, deps) = self.files.dependencies();
        let mut out: Vec<PathBuf> = deps.filter_map(|id| loader.resolve(id).ok()).collect();
        out.sort();
        out
    }
}

impl World for SlidesWorld {
    fn library(&self) -> &LazyHash<Library> {
        &self.library
    }

    fn book(&self) -> &LazyHash<FontBook> {
        self.fonts.book()
    }

    fn main(&self) -> FileId {
        self.main
    }

    fn source(&self, id: FileId) -> FileResult<Source> {
        self.files.source(id)
    }

    fn file(&self, id: FileId) -> FileResult<Bytes> {
        self.files.file(id)
    }

    fn font(&self, index: usize) -> Option<Font> {
        self.fonts.font(index)
    }

    fn today(&self, offset: Option<Duration>) -> Option<Datetime> {
        self.now.today(offset)
    }
}

impl DiagnosticWorld for SlidesWorld {
    fn name(&self, id: FileId) -> String {
        let vpath = id.vpath();
        match id.root() {
            VirtualRoot::Project => vpath
                .realize(&self.root)
                .ok()
                .and_then(|p| pathdiff(&p, &self.workdir))
                .unwrap_or_else(|| vpath.get_without_slash().into()),
            VirtualRoot::Package(package) => format!("{package}{}", vpath.get_with_slash()),
        }
    }
}

/// `path` relative to `base` (both absolute), as the typst CLI prints it.
fn pathdiff(path: &Path, base: &Path) -> Option<String> {
    let p: Vec<_> = path.components().collect();
    let b: Vec<_> = base.components().collect();
    let common = p.iter().zip(&b).take_while(|(x, y)| x == y).count();
    if common == 0 {
        return None;
    }
    let mut out = PathBuf::new();
    for _ in common..b.len() {
        out.push("..");
    }
    for c in &p[common..] {
        out.push(c);
    }
    Some(out.to_string_lossy().into_owned())
}
