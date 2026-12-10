"""The course's lock (cathedra_notebooks.uvutils): its own, or its workspace's."""

import textwrap

from cathedra_notebooks.uvutils import find_lock, get_uv_versions

LOCK = textwrap.dedent(
    """
    version = 1
    requires-python = ">=3.11"

    [[package]]
    name = "aaa-tooling"
    version = "0.1.0"
    source = { editable = "tooling" }
    [package.metadata]
    requires-dist = [{ name = "rich" }]

    [[package]]
    name = "numpy"
    version = "2.0.1"
    source = { registry = "https://pypi.org/simple" }

    [[package]]
    name = "my-course"
    version = "0.1.0"
    source = { editable = "course" }
    dependencies = [{ name = "numpy" }]
    [package.metadata]
    requires-dist = [{ name = "numpy" }]

    [[package]]
    name = "rich"
    version = "13.0.0"
    source = { registry = "https://pypi.org/simple" }
    """
)


def test_a_workspace_members_lock(tmp_path):
    (tmp_path / "uv.lock").write_text(LOCK)
    member = tmp_path / "course"
    member.mkdir()
    (member / "pyproject.toml").write_text("[project]\nname = 'My_Course'\n")
    lock = find_lock(member)
    assert lock == (tmp_path / "uv.lock").resolve()
    info = get_uv_versions(str(lock), str(member / "pyproject.toml"))
    # the member's own entry, not the workspace's first one
    assert info.packages == {"numpy": "2.0.1"}


def test_a_projects_own_lock(tmp_path):
    (tmp_path / "uv.lock").write_text(LOCK)
    (tmp_path / "pyproject.toml").write_text("[build-system]\nrequires = []\n")
    assert find_lock(tmp_path) == (tmp_path / "uv.lock").resolve()
    info = get_uv_versions(str(tmp_path / "uv.lock"), str(tmp_path / "pyproject.toml"))
    assert info.packages == {"rich": "13.0.0"}  # no name: the first entry
