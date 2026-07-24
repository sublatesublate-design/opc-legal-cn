"""Small dependency-free parsers for release manifest and article front matter."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any


def parse_value(raw: str) -> Any:
    value = raw.strip()
    if (
        len(value) >= 2
        and value[0] == value[-1]
        and value[0] in {'"', "'"}
    ):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [parse_value(part) for part in inner.split(",")]
    if value == "true":
        return True
    if value == "false":
        return False
    return value


def parse_frontmatter(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path.name}: missing YAML front matter")
    try:
        end = next(index for index, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration as error:
        raise ValueError(f"{path.name}: unclosed YAML front matter") from error
    metadata: dict[str, Any] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([a-z_][a-z0-9_]*):\s*(.*)", line)
        if not match:
            raise ValueError(f"{path.name}: unsupported front matter line: {line}")
        metadata[match.group(1)] = parse_value(match.group(2))
    body = "\n".join(lines[end + 1 :]).lstrip("\n")
    return metadata, body


def parse_manifest(path: Path) -> dict[str, Any]:
    lines = path.read_text(encoding="utf-8").splitlines()
    result: dict[str, Any] = {"package": {}, "documents": []}
    section: str | None = None
    current_document: dict[str, Any] | None = None

    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line == "package:":
            section = "package"
            current_document = None
            continue
        if line == "documents:":
            section = "documents"
            current_document = None
            continue
        document_match = re.fullmatch(r"  - id:\s*(.+)", line)
        if section == "documents" and document_match:
            current_document = {"id": parse_value(document_match.group(1))}
            result["documents"].append(current_document)
            continue
        nested_match = re.fullmatch(r"    ([a-z_][a-z0-9_]*):\s*(.+)", line)
        if section == "documents" and current_document is not None and nested_match:
            current_document[nested_match.group(1)] = parse_value(nested_match.group(2))
            continue
        package_match = re.fullmatch(r"  ([a-z_][a-z0-9_]*):\s*(.+)", line)
        if section == "package" and package_match:
            result["package"][package_match.group(1)] = parse_value(package_match.group(2))
            continue
        top_match = re.fullmatch(r"([a-z_][a-z0-9_]*):\s*(.+)", line)
        if top_match:
            section = None
            current_document = None
            result[top_match.group(1)] = parse_value(top_match.group(2))
            continue
        raise ValueError(f"manifest contains unsupported line: {line}")
    return result
