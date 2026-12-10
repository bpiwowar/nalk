## Description

<!-- What does this change, and why? Link related issues (e.g. "Fixes #123"). -->

## Checklist

- [ ] Pre-commit hooks installed (`pre-commit install`) and `pre-commit run --all-files` passes
- [ ] Commit messages follow [Conventional Commits](https://www.conventionalcommits.org) (`feat: …`, `fix: …`)
- [ ] Tests added or updated, and `uv run pytest` passes
- [ ] Documentation updated (`docs/`, `lib/cathedra-slides/src/cathedra_slides/docs/`) if a feature or option changed
- [ ] Viewer rebuilt and `lib/cathedra-slides/src/cathedra_slides/data/` committed (if `lib/cathedra-slides/viewer/` changed)
- [ ] Links to upstream issues next to workarounds (see "Workarounds" in README.md)
