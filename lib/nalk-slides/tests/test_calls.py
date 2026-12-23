"""What nalk_typst.calls reads in the arguments and headings."""

from nalk_typst.calls import find_calls, find_labels


def call(text: str):
    (node,) = find_calls(text, ["f"])
    return node


def test_literals():
    node = call('#f("a", 2, ("b", ("c")), x: ("d",), y: some)')
    assert [a.literal for a in node.positional] == ["a", 2, ["b", "c"]]
    assert node.named("x").literal == ["d"]
    assert node.named("y").literal is None


def test_labels():
    assert find_labels("=== A <m:a>\n// <no>\n#f() <b>\n") == ["m:a", "b"]
