"""Zero-dependency PEP 517 build backend for `pushrank` (pure Python stdlib)."""

from __future__ import annotations

import base64
import hashlib
import os
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _project_meta() -> tuple[str, str, str, str, str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = data["project"]
    name = project["name"]
    version = project["version"]
    summary = project.get("description", "")
    requires_python = project.get("requires-python", ">=3.11")
    license_expr = project.get("license", "Apache-2.0")
    if isinstance(license_expr, dict):
        license_expr = license_expr.get("text", "Apache-2.0")
    return name, version, summary, requires_python, str(license_expr)


def _dist_name(name: str) -> str:
    return name.replace("-", "_")


def _metadata_text(
    name: str, version: str, summary: str, requires_python: str, license_expr: str
) -> str:
    lines = [
        "Metadata-Version: 2.1",
        f"Name: {name}",
        f"Version: {version}",
        f"Summary: {summary}",
        f"Requires-Python: {requires_python}",
        f"License: {license_expr}",
    ]
    readme = ROOT / "README.md"
    if readme.is_file():
        lines.extend(
            [
                "Description-Content-Type: text/markdown",
                "",
                readme.read_text(encoding="utf-8"),
            ]
        )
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


def _entry_points_text() -> str:
    return "[console_scripts]\npushrank = pushrank.cli:main\n"


def _hash_bytes(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_wheel(
    wheel_directory: str,
    config_settings: dict | None = None,
    metadata_directory: str | None = None,
) -> str:
    _ = config_settings, metadata_directory
    name, version, summary, requires_python, license_expr = _project_meta()
    dist = _dist_name(name)
    wheel_name = f"{dist}-{version}-py3-none-any.whl"
    wheel_path = Path(wheel_directory) / wheel_name
    dist_info = f"{dist}-{version}.dist-info"

    records: list[tuple[str, str, int]] = []
    src_root = ROOT / "src"

    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(src_root.rglob("*")):
            if not file_path.is_file():
                continue
            if "__pycache__" in file_path.parts or file_path.suffix == ".pyc":
                continue
            arcname = file_path.relative_to(src_root).as_posix()
            data = file_path.read_bytes()
            zf.writestr(arcname, data)
            records.append((arcname, _hash_bytes(data), len(data)))

        meta_files: dict[str, bytes] = {
            f"{dist_info}/METADATA": _metadata_text(
                name, version, summary, requires_python, license_expr
            ).encode("utf-8"),
            f"{dist_info}/WHEEL": _wheel_text().encode("utf-8"),
            f"{dist_info}/entry_points.txt": _entry_points_text().encode("utf-8"),
        }
        license_file = ROOT / "LICENSE"
        if license_file.is_file():
            meta_files[f"{dist_info}/LICENSE"] = license_file.read_bytes()

        for arcname, data in meta_files.items():
            zf.writestr(arcname, data)
            records.append((arcname, _hash_bytes(data), len(data)))

        record_name = f"{dist_info}/RECORD"
        record_lines = [f"{p},{h},{sz}" for p, h, sz in records]
        record_lines.append(f"{record_name},,")
        zf.writestr(record_name, ("\n".join(record_lines) + "\n").encode("utf-8"))

    return wheel_name


def build_editable(
    wheel_directory: str,
    config_settings: dict | None = None,
    metadata_directory: str | None = None,
) -> str:
    return build_wheel(wheel_directory, config_settings, metadata_directory)


def get_requires_for_build_wheel(config_settings: dict | None = None) -> list[str]:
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
    name, version, summary, requires_python, license_expr = _project_meta()
    dist = _dist_name(name)
    dist_info = f"{dist}-{version}.dist-info"
    target = Path(metadata_directory) / dist_info
    os.makedirs(target, exist_ok=True)
    (target / "METADATA").write_text(
        _metadata_text(name, version, summary, requires_python, license_expr),
        encoding="utf-8",
    )
    (target / "WHEEL").write_text(_wheel_text(), encoding="utf-8")
    (target / "entry_points.txt").write_text(_entry_points_text(), encoding="utf-8")
    license_file = ROOT / "LICENSE"
    if license_file.is_file():
        (target / "LICENSE").write_text(license_file.read_text(encoding="utf-8"), encoding="utf-8")
    return dist_info
