# Changelog

All notable changes to PushRank are listed here. Versions follow
[PEP 440](https://peps.python.org/pep-0440/); see [RELEASING.md](RELEASING.md).

## Unreleased

### Fixed
- README: the remaining four places that described a 7-lock Audit Gate (architecture
  diagram, mode table, workflow step, `audit_draft` MCP tool) now say 8, matching the
  engine. Only the v0.2 benchmark baseline is still described as 7-lock.
- `auditor.py` comments label all 8 locks (Lock 8, Exclusion & Placeholder, was unlabelled).

## 0.2.0a3 — 2026-12-22

### Added
- `pushrank --version` / `-V` and `pushrank version` (`--json` for scripts).
- `pushrank version --check` compares the installed version with the latest PyPI
  release and prints the upgrade command.
- `pushrank help [command]`; running `pushrank` with no arguments now shows help
  instead of an error.
- Mistyped commands suggest the closest match (`pushrank biuld` → `build`).
- `pushrank completion bash|zsh` prints a tab-completion script.
- Grouped help output with getting-started examples and docs/issues links.
- PyPI badge, `RELEASING.md`, and this changelog.

### Fixed
- `pip install -e .` is now a real editable install: edits under `src/` take effect
  without reinstalling (previously the package was copied into site-packages).
- README: three of the places that still said the Audit Gate has 7 locks now say 8
  (four more were missed; fixed in the next release).

## 0.2.0a2 — 2026-12-22

### Added
- First release on PyPI: `pip install --pre pushrank`.
- Zero-dependency build backend now produces an sdist as well as a wheel, with full
  PyPI metadata; relative README links are rewritten so they work on pypi.org.
- Release workflow publishing via PyPI Trusted Publishing.

## 0.2.0a1 — 2026-12-19

- Initial open-source release on GitHub.
