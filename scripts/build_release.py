#!/usr/bin/env python3
"""Validate and build a byte-reproducible OPC Legal Skill release archive."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from release_metadata import parse_manifest


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifest.yaml"
GENERATED_DATABASE = Path("data/opc_legal_cn.db")
INTERNAL_RELEASE_MANIFEST = "RELEASE-MANIFEST.json"
VALIDATION_SCRIPTS = (
    "validate_schemas.py",
    "validate_data.py",
    "build_db.py",
    "calculate_tax_scenarios.py",
    "check_completeness.py",
    "check_guides.py",
)
EXCLUDED_NAMES = {".DS_Store", "Thumbs.db", INTERNAL_RELEASE_MANIFEST}
EXCLUDED_PARTS = {"__pycache__", ".git"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def parse_release_metadata() -> tuple[str, str]:
    manifest = parse_manifest(MANIFEST)
    version = manifest.get("package", {}).get("version")
    reviewed = manifest.get("reviewed_at")
    if not version or not reviewed:
        raise ValueError("manifest 缺少 package.version 或 reviewed_at")
    return str(version), str(reviewed)


def release_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if (
            relative == GENERATED_DATABASE
            or path.name in EXCLUDED_NAMES
            or path.suffix.lower() in EXCLUDED_SUFFIXES
            or any(part in EXCLUDED_PARTS for part in relative.parts)
        ):
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(ROOT).as_posix())


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_validations() -> None:
    for script_name in VALIDATION_SCRIPTS:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / script_name)],
            cwd=ROOT,
            check=False,
            text=True,
            encoding="utf-8",
            capture_output=True,
        )
        if result.stdout:
            print(result.stdout.rstrip())
        if result.returncode:
            if result.stderr:
                print(result.stderr.rstrip(), file=sys.stderr)
            raise SystemExit(f"发布校验失败：{script_name}")


def payload(version: str, reviewed: str) -> dict[str, bytes]:
    root_prefix = f"{ROOT.name}/"
    items = {
        root_prefix + path.relative_to(ROOT).as_posix(): path.read_bytes()
        for path in release_files()
    }
    file_records = [
        {
            "path": archive_path.removeprefix(root_prefix),
            "sha256": sha256_bytes(content),
            "size": len(content),
        }
        for archive_path, content in sorted(items.items())
    ]
    release_manifest = {
        "schema_version": "1.0",
        "package": ROOT.name,
        "version": version,
        "reviewed_at": reviewed,
        "hash_scope": "payload files excluding RELEASE-MANIFEST.json itself",
        "database": {
            "source": "data/seed.json",
            "generated_path": GENERATED_DATABASE.as_posix(),
            "included_in_package": False,
            "build_script": "scripts/build_db.py",
            "first_use_behavior": "scripts/query_db.py builds the database when absent",
        },
        "files": file_records,
    }
    items[root_prefix + INTERNAL_RELEASE_MANIFEST] = (
        json.dumps(
            release_manifest,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    return dict(sorted(items.items()))


def build_archive(
    output: Path,
    version: str,
    reviewed: str,
    overwrite: bool,
) -> tuple[str, int, dict[str, bytes]]:
    if output.exists() and not overwrite:
        raise FileExistsError(f"输出已存在；需要覆盖时使用 --overwrite：{output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    year, month, day = (int(part) for part in reviewed.split("-"))
    timestamp = (year, month, day, 0, 0, 0)
    archive_payload = payload(version, reviewed)

    handle, temp_name = tempfile.mkstemp(
        prefix=f"{output.stem}.",
        suffix=".building",
        dir=output.parent,
    )
    os.close(handle)
    Path(temp_name).unlink(missing_ok=True)
    try:
        with zipfile.ZipFile(temp_name, "w", compression=zipfile.ZIP_STORED) as archive:
            for archive_path, content in archive_payload.items():
                info = zipfile.ZipInfo(archive_path, timestamp)
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content)
        Path(temp_name).replace(output)
    finally:
        Path(temp_name).unlink(missing_ok=True)

    return sha256_file(output), len(archive_payload), archive_payload


def write_sidecars(
    output: Path,
    archive_hash: str,
    archive_payload: dict[str, bytes],
) -> None:
    output.with_suffix(output.suffix + ".sha256").write_text(
        f"{archive_hash}  {output.name}\n",
        encoding="utf-8",
        newline="\n",
    )
    lines = [
        f"{sha256_bytes(content)}  {archive_path}"
        for archive_path, content in archive_payload.items()
    ]
    output.with_suffix(".contents.sha256").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_source_release_manifest(archive_payload: dict[str, bytes]) -> None:
    archive_path = f"{ROOT.name}/{INTERNAL_RELEASE_MANIFEST}"
    (ROOT / INTERNAL_RELEASE_MANIFEST).write_bytes(archive_payload[archive_path])


def main() -> int:
    version, reviewed = parse_release_metadata()
    default_output = ROOT.parent / f"{ROOT.name}-skill.zip"

    parser = argparse.ArgumentParser(
        description="Validate and build a byte-reproducible Skill release ZIP."
    )
    parser.add_argument("--output", type=Path, default=default_output)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--skip-validation", action="store_true")
    args = parser.parse_args()

    output = args.output.resolve()
    if output.suffix.lower() != ".zip":
        parser.error("--output 必须是 .zip 文件")
    if not args.skip_validation:
        run_validations()
    archive_hash, file_count, archive_payload = build_archive(
        output,
        version,
        reviewed,
        args.overwrite,
    )
    write_sidecars(output, archive_hash, archive_payload)
    write_source_release_manifest(archive_payload)
    print(f"Built {output}")
    print(f"Package version: {version}; files: {file_count}; SHA-256: {archive_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
