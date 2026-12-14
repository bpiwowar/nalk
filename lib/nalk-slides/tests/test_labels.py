from nalk_slides.labels import add_labels, label_files, module_id


def test_add_labels(tmp_path):
    text = (
        '#module-meta(\n  id: "colours",\n)\n'
        "== Colours\n"
        "=== The sky\n"
        "=== The sky\n"
        "=== Kept <colours:mine>\n"
        "=== $alpha$ and #strong[beta]\n"
        "```\n=== not a heading\n```\n"
    )
    f = tmp_path / "colours.typ"
    f.write_text(text)
    assert module_id(text, f) == "colours"
    new, changes = add_labels(text, "colours")
    assert [c.line for c in changes] == [5, 6, 8]
    assert "=== The sky <colours:the-sky>\n=== The sky <colours:the-sky-2>" in new
    assert "=== Kept <colours:mine>\n" in new
    assert "<colours:alpha-and-beta>" in new
    assert "=== not a heading\n" in new
    # idempotent
    assert label_files([f])[f]
    assert label_files([f]) == {}
