#!/usr/bin/env python3
"""Verify internal hashes and byte-reproducibility of a release ZIP."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile


PACKAGE_ROOT = "opc-legal-cn"
RELEASE_MANIFEST = f"{PACKAGE_ROOT}/RELEASE-MANIFEST.json"
GENERATED_DATABASE = f"{PACKAGE_ROOT}/data/opc_legal_cn.db"


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_member_name(name: str) -> None:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe ZIP member: {name}")
    if not path.parts or path.parts[0] != PACKAGE_ROOT:
        raise ValueError(f"unexpected package root: {name}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    archive_path = args.archive.resolve()

    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        for name in names:
            validate_member_name(name)
        if len(names) != len(set(names)):
            raise ValueError("ZIP contains duplicate member names")
        if RELEASE_MANIFEST not in names:
            raise ValueError("ZIP lacks RELEASE-MANIFEST.json")
        if GENERATED_DATABASE in names:
            raise ValueError("generated SQLite database must not be packaged")

        release_manifest = json.loads(archive.read(RELEASE_MANIFEST))
        records = {
            f"{PACKAGE_ROOT}/{item['path']}": item
            for item in release_manifest.get("files", [])
        }
        payload_names = set(names) - {RELEASE_MANIFEST}
        if set(records) != payload_names:
            raise ValueError("internal release manifest does not match ZIP payload")
        for name, item in records.items():
            content = archive.read(name)
            if item.get("sha256") != sha256_bytes(content):
                raise ValueError(f"internal hash mismatch: {name}")
            if item.get("size") != len(content):
                raise ValueError(f"internal size mismatch: {name}")

        with tempfile.TemporaryDirectory(prefix="opc-release-verify-") as temp_name:
            temp_root = Path(temp_name)
            archive.extractall(temp_root)
            rebuilt = temp_root / "rebuilt.zip"
            build_script = temp_root / PACKAGE_ROOT / "scripts" / "build_release.py"
            result = subprocess.run(
                [
                    sys.executable,
                    str(build_script),
                    "--output",
                    str(rebuilt),
                    "--skip-validation",
                ],
                cwd=temp_root / PACKAGE_ROOT,
                check=False,
                text=True,
                encoding="utf-8",
                capture_output=True,
            )
            if result.returncode:
                if result.stdout:
                    print(result.stdout.rstrip(), file=sys.stderr)
                if result.stderr:
                    print(result.stderr.rstrip(), file=sys.stderr)
                raise SystemExit("rebuild from extracted ZIP failed")

            original_hash = sha256_file(archive_path)
            rebuilt_hash = sha256_file(rebuilt)
            if original_hash != rebuilt_hash:
                raise ValueError(
                    "release is not byte-reproducible: "
                    f"{original_hash} != {rebuilt_hash}"
                )

    print(
        f"Release verified: {len(names)} files; "
        f"SHA-256 {original_hash}; byte-identical rebuild."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
