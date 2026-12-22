"""Zero-dependency PEP 517 build backend for `pushrank` (pure Python stdlib).

Builds the sdist (`.tar.gz`) and the wheel (`.whl`) that PyPI needs, without
setuptools, hatchling, or any other build-time dependency.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import re
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Files and folders shipped in the sdist, relative to ROOT. Everything a user
# needs to rebuild the wheel and run the test suite and benchmark from source.
SDIST_INCLUDE = [
    "pyproject.toml",
    "_build_backend.py",
    "README.md",
    "LICENSE",
    "CITATION.cff",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "RELEASING.md",
    "CHANGELOG.md",
    "src",
    "tests",
    "benchmarks",
    "examples",
]

# Fixed timestamp (2020-01-01) so the sdist is reproducible.
_SDIST_MTIME = 1577836800


def _load_project() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def _dist_name(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def _skip(path: Path) -> bool:
    return "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"} or path.name == ".DS_Store"


def _absolutize_readme(text: str, repo_url: str) -> str:
    """Rewrite relative README links so they keep working on pypi.org.

    Images (``src=`` and ``![]()``) point at raw.githubusercontent.com; other
    links (``href=`` and ``[]()``) at the GitHub blob view.
    """
    repo_url = repo_url.rstrip("/")
    match = re.match(r"https://github\.com/([^/]+/[^/]+)", repo_url)
    if not match:
        return text
    slug = match.group(1)
    blob = f"https://github.com/{slug}/blob/main/"
    raw = f"https://raw.githubusercontent.com/{slug}/main/"

    def is_relative(target: str) -> bool:
        return not re.match(r"^([a-z][a-z0-9+.-]*:|#|/)", target, re.IGNORECASE)

    def fix_html_attr(m: re.Match) -> str:
        attr, target = m.group(1), m.group(2)
        if not is_relative(target):
            return m.group(0)
        base = raw if attr == "src" else blob
        return f'{attr}="{base}{target.removeprefix("./")}"'

    def fix_md_link(m: re.Match) -> str:
        bang, label, target = m.group(1), m.group(2), m.group(3)
        if not is_relative(target):
            return m.group(0)
        base = raw if bang else blob
        return f"{bang}[{label}]({base}{target.removeprefix('./')})"

    text = re.sub(r'\b(src|href)="([^"]+)"', fix_html_attr, text)
    text = re.sub(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)", fix_md_link, text)
    return text


def _metadata_text(project: dict) -> str:
    license_expr = project.get("license", "Apache-2.0")
    if isinstance(license_expr, dict):
        license_expr = license_expr.get("text", "Apache-2.0")

    lines = [
        "Metadata-Version: 2.1",
        f"Name: {project['name']}",
        f"Version: {project['version']}",
        f"Summary: {project.get('description', '')}",
        f"License: {license_expr}",
        f"Requires-Python: {project.get('requires-python', '>=3.11')}",
    ]
    if project.get("keywords"):
        lines.append(f"Keywords: {','.join(project['keywords'])}")
    for author in project.get("authors", []):
        if author.get("email"):
            label = f"{author['name']} <{author['email']}>" if author.get("name") else author["email"]
            lines.append(f"Author-email: {label}")
        elif author.get("name"):
            lines.append(f"Author: {author['name']}")
    for classifier in project.get("classifiers", []):
        lines.append(f"Classifier: {classifier}")
    for label, url in project.get("urls", {}).items():
        lines.append(f"Project-URL: {label}, {url}")
    for req in project.get("dependencies", []):
        lines.append(f"Requires-Dist: {req}")
    for extra, reqs in project.get("optional-dependencies", {}).items():
        lines.append(f"Provides-Extra: {extra}")
        for req in reqs:
            lines.append(f'Requires-Dist: {req}; extra == "{extra}"')

    readme = ROOT / "README.md"
    if readme.is_file():
        body = _absolutize_readme(
            readme.read_text(encoding="utf-8"),
            project.get("urls", {}).get("Repository", ""),
        )
        lines.extend(["Description-Content-Type: text/markdown", "", body])
    return "\n".join(lines) + "\n"


def _wheel_text() -> str:
    return "\n".join(
        [
            "Wheel-Version: 1.0",
            "Generator: pushrank-stdlib-backend",
            "Root-Is-Purelib: true",
            "Tag: py3-none-any",
            "",
        ]
    )


def _entry_points_text(project: dict) -> str:
    scripts = project.get("scripts", {})
    if not scripts:
        return ""
    body = "".join(f"{name} = {target}\n" for name, target in scripts.items())
    return "[console_scripts]\n" + body


def _hash_bytes(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _dist_info_files(project: dict) -> dict[str, bytes]:
    files = {
        "METADATA": _metadata_text(project).encode("utf-8"),
        "WHEEL": _wheel_text().encode("utf-8"),
    }
    entry_points = _entry_points_text(project)
    if entry_points:
        files["entry_points.txt"] = entry_points.encode("utf-8")
    license_file = ROOT / "LICENSE"
    if license_file.is_file():
        files["LICENSE"] = license_file.read_bytes()
    return files


def build_wheel(
    wheel_directory: str,
    config_settings: dict | None = None,
    metadata_directory: str | None = None,
) -> str:
    _ = config_settings, metadata_directory
    project = _load_project()
    dist = _dist_name(project["name"])
    version = project["version"]
    wheel_name = f"{dist}-{version}-py3-none-any.whl"
    wheel_path = Path(wheel_directory) / wheel_name
    dist_info = f"{dist}-{version}.dist-info"

    records: list[tuple[str, str, int]] = []
    src_root = ROOT / "src"

    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(src_root.rglob("*")):
            if not file_path.is_file() or _skip(file_path):
                continue
            arcname = file_path.relative_to(src_root).as_posix()
            data = file_path.read_bytes()
            zf.writestr(arcname, data)
            records.append((arcname, _hash_bytes(data), len(data)))

        for name, data in _dist_info_files(project).items():
            arcname = f"{dist_info}/{name}"
            zf.writestr(arcname, data)
            records.append((arcname, _hash_bytes(data), len(data)))

        record_name = f"{dist_info}/RECORD"
        record_lines = [f"{p},{h},{sz}" for p, h, sz in records]
        record_lines.append(f"{record_name},,")
        zf.writestr(record_name, ("\n".join(record_lines) + "\n").encode("utf-8"))

    return wheel_name


def build_sdist(sdist_directory: str, config_settings: dict | None = None) -> str:
    _ = config_settings
    project = _load_project()
    base = f"{_dist_name(project['name'])}-{project['version']}"
    sdist_name = f"{base}.tar.gz"

    paths: list[Path] = []
    for entry in SDIST_INCLUDE:
        path = ROOT / entry
        if path.is_file():
            paths.append(path)
        elif path.is_dir():
            paths.extend(p for p in path.rglob("*") if p.is_file() and not _skip(p))
    paths.sort()

    def add(tf: tarfile.TarFile, arcname: str, data: bytes, mode: int = 0o644) -> None:
        info = tarfile.TarInfo(f"{base}/{arcname}")
        info.size = len(data)
        info.mtime = _SDIST_MTIME
        info.mode = mode
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        tf.addfile(info, io.BytesIO(data))

    with tarfile.open(Path(sdist_directory) / sdist_name, "w:gz", format=tarfile.PAX_FORMAT) as tf:
        add(tf, "PKG-INFO", _metadata_text(project).encode("utf-8"))
        for path in paths:
            add(tf, path.relative_to(ROOT).as_posix(), path.read_bytes())

    return sdist_name


def build_editable(
    wheel_directory: str,
    config_settings: dict | None = None,
    metadata_directory: str | None = None,
) -> str:
    """PEP 660 editable wheel: a `.pth` file that puts ROOT/src on sys.path.

    Edits under src/ take effect immediately, without reinstalling.
    """
    _ = config_settings, metadata_directory
    project = _load_project()
    dist = _dist_name(project["name"])
    version = project["version"]
    wheel_name = f"{dist}-{version}-py3-none-any.whl"
    dist_info = f"{dist}-{version}.dist-info"

    files: dict[str, bytes] = {
        f"__editable__.{dist}-{version}.pth": (str(ROOT / "src") + "\n").encode("utf-8"),
    }
    for name, data in _dist_info_files(project).items():
        files[f"{dist_info}/{name}"] = data

    records: list[tuple[str, str, int]] = []
    with zipfile.ZipFile(Path(wheel_directory) / wheel_name, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, data in files.items():
            zf.writestr(arcname, data)
            records.append((arcname, _hash_bytes(data), len(data)))
        record_name = f"{dist_info}/RECORD"
        record_lines = [f"{p},{h},{sz}" for p, h, sz in records]
        record_lines.append(f"{record_name},,")
        zf.writestr(record_name, ("\n".join(record_lines) + "\n").encode("utf-8"))

    return wheel_name


def get_requires_for_build_wheel(config_settings: dict | None = None) -> list[str]:
    _ = config_settings
    return []


def get_requires_for_build_sdist(config_settings: dict | None = None) -> list[str]:
    _ = config_settings
    return []


def get_requires_for_build_editable(config_settings: dict | None = None) -> list[str]:
    _ = config_settings
    return []


def prepare_metadata_for_build_wheel(
    metadata_directory: str,
    config_settings: dict | None = None,
) -> str:
    _ = config_settings
    project = _load_project()
    dist_info = f"{_dist_name(project['name'])}-{project['version']}.dist-info"
    target = Path(metadata_directory) / dist_info
    os.makedirs(target, exist_ok=True)
    for name, data in _dist_info_files(project).items():
        (target / name).write_bytes(data)
    return dist_info
