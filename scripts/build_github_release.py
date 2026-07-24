#!/usr/bin/env python3
"""Build versioned GitHub Release assets outside the source repository."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil

from build_release import (
    ROOT,
    build_archive,
    parse_release_metadata,
    run_validations,
    write_source_release_manifest,
)


ARTICLE = ROOT / "article" / "中国大陆OPC互联网创业法律指北.md"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    version, reviewed = parse_release_metadata()
    default_output = ROOT.parent / "release-assets" / f"v{version}"

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=default_output)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--skip-validation", action="store_true")
    args = parser.parse_args()

    output_dir = args.output_dir.resolve()
    guide = output_dir / f"opc-legal-cn-guide-v{version}.md"
    skill_zip = output_dir / f"opc-legal-cn-skill-v{version}.zip"
    checksums = output_dir / "SHA256SUMS.txt"
    targets = (guide, skill_zip, checksums)

    existing = [path for path in targets if path.exists()]
    if existing and not args.overwrite:
        raise FileExistsError(
            "发布附件已存在；需要覆盖时使用 --overwrite："
            + ", ".join(str(path) for path in existing)
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    if not args.skip_validation:
        run_validations()

    shutil.copyfile(ARTICLE, guide)
    archive_hash, file_count, archive_payload = build_archive(
        skill_zip,
        version,
        reviewed,
        overwrite=args.overwrite,
    )
    write_source_release_manifest(archive_payload)

    checksum_lines = [
        f"{sha256_file(guide)}  {guide.name}",
        f"{archive_hash}  {skill_zip.name}",
    ]
    checksums.write_text(
        "\n".join(checksum_lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(f"Built GitHub Release assets in {output_dir}")
    print(f"Package version: {version}; ZIP files: {file_count}")
    for path in targets:
        print(f"{sha256_file(path)}  {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
