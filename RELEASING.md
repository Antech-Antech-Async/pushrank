# Releasing PushRank

PushRank is published to [PyPI](https://pypi.org/project/pushrank/) by
[`.github/workflows/release.yml`](.github/workflows/release.yml) whenever a GitHub
Release is published. Uploads use PyPI Trusted Publishing, so no API token is stored
anywhere.

## Steps

1. **Pick the next version** ([PEP 440](https://peps.python.org/pep-0440/)):
   - alpha: `0.2.0a3` → tag `v0.2.0a3`
   - beta / release candidate: `0.2.0b1`, `0.2.0rc1`
   - stable: `0.2.0`, then `0.2.1` for fixes, `0.3.0` for new features
2. **Bump the version** in all four places and add a `CHANGELOG.md` entry, on a branch, and merge via PR:
   - `pyproject.toml` → `version = "X"`
   - `src/pushrank/__init__.py` → `__version__ = "X"`
   - `CITATION.cff` → `version:` 
   - `README.md` → citation block `version = {...}`
3. **Create the release** from `main` (add `--prerelease` for `a`/`b`/`rc` versions):
   ```bash
   gh release create vX --prerelease --target main --title "vX" --generate-notes
   ```
4. **Approve the deployment.** The `publish` job waits on the `pypi` environment:
   Actions → the "Release to PyPI" run → **Review deployments** → `pypi` → **Approve**.
5. **Verify:** `pip install --pre pushrank==X && pushrank doctor`.

## Guard rails

- The workflow refuses to publish if the tag (minus the leading `v`) does not equal the
  `pyproject.toml` version.
- Tests, the methodology benchmark, and `twine check --strict` must pass before upload.
- Only tags matching `v*` can deploy to the `pypi` environment, and each deployment
  needs a maintainer's approval.
- **PyPI never accepts the same version twice**, even after a file is deleted. If a
  release is broken, fix it and publish the next version; use "Yank" on PyPI to hide
  the broken one from new installs.

## Going stable

When moving from alpha to `0.x.0` stable, also update the `Development Status`
classifier in `pyproject.toml` (e.g. `4 - Beta` or `5 - Production/Stable`), and drop
`--pre` from the install commands in `README.md` and on the landing page
(`pushrank-landing-page`).
