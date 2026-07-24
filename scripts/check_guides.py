#!/usr/bin/env python3
"""Validate the single public article and internal procedure modules."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from release_metadata import parse_frontmatter, parse_manifest


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "manifest.yaml"
CATALOG = ROOT / "data" / "task_catalog.json"
POLICY = ROOT / "data" / "publication_policy.json"
SEED = ROOT / "data" / "seed.json"
ARTICLE_ROOT = ROOT / "article"
PROCEDURE_ROOT = ROOT / "procedures"
REQUIRED_FRONTMATTER = {
    "document_id",
    "document_type",
    "jurisdiction",
    "reviewed_at",
    "source_confidence",
    "source_ids",
    "canonical_owner",
    "verification",
}


def headings(body: str) -> list[str]:
    return re.findall(r"^#{1,6}\s+(.+?)\s*$", body, re.MULTILINE)


def external_urls(body: str) -> list[str]:
    return sorted(set(re.findall(r"https?://[^)\]\s>\"`]+", body)))


def local_markdown_links(body: str) -> list[str]:
    return re.findall(r"\]\((?!https?://|#)([^)]+)\)", body)


def check_live_url(url: str) -> tuple[str, str]:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 release-audit/2.0"})
    try:
        with urlopen(request, timeout=15) as response:
            return ("ok", f"{response.status} {url}")
    except HTTPError as error:
        if error.code in {401, 403, 405, 429}:
            return ("reachable", f"{error.code} {url}")
        if error.code in {404, 410}:
            return ("dead", f"{error.code} {url}")
        return ("unverified", f"HTTP {error.code} {url}")
    except (URLError, TimeoutError, ConnectionError, OSError, ValueError) as error:
        return ("unverified", f"{type(error).__name__} {url}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-links", action="store_true")
    args = parser.parse_args()

    failures: list[str] = []
    warnings: list[str] = []
    manifest = parse_manifest(MANIFEST)
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    source_by_id = {source["id"]: source for source in seed.get("sources", [])}
    reviewed_at = manifest.get("reviewed_at")
    article_file = manifest.get("public_article_file")
    article_path = ROOT / str(article_file)

    article_files = sorted(ARTICLE_ROOT.glob("*.md"))
    if article_files != [article_path]:
        failures.append(
            "article/ 必须且只能包含 manifest 指定的一篇文章："
            f"{[item.name for item in article_files]}"
        )
    if not article_path.exists():
        failures.append(f"missing public article: {article_file}")
        article_text = ""
    else:
        article_text = article_path.read_text(encoding="utf-8")

    article_policy = policy["article"]
    if len(article_text) < article_policy["minimum_body_characters"]:
        failures.append(
            f"public article too short: {len(article_text)} characters"
        )
    maximum_characters = int(
        article_policy.get("maximum_body_characters", 0)
    )
    if maximum_characters and len(article_text) > maximum_characters:
        failures.append(
            f"public article too long: {len(article_text)} characters"
        )
    article_headings = headings(article_text)
    chapter_headings = [item for item in article_headings if re.match(r"第.+章 ", item)]
    required_chapters = article_policy["required_chapter_titles"]
    if chapter_headings != required_chapters:
        failures.append(
            "public article chapter sequence differs from policy: "
            f"{chapter_headings}"
        )
    expected_chapters = int(manifest.get("public_article_expected_chapters", 0))
    if len(chapter_headings) != expected_chapters:
        failures.append("public article chapter count differs from manifest")
    for term in article_policy["required_terms"]:
        if term not in article_text:
            failures.append(f"public article lacks required term: {term}")
    for token in article_policy["forbidden_external_article_paths"]:
        if token in article_text:
            failures.append(f"public article exposes multi-article route: {token}")
    if local_markdown_links(article_text):
        failures.append(
            f"public article contains links to other files: "
            f"{local_markdown_links(article_text)}"
        )
    for token in policy["forbidden_reader_tokens"]:
        if token in article_text:
            failures.append(f"public article contains forbidden token: {token}")

    footnote_heading = article_policy.get(
        "footnote_heading", "## 正文注释"
    )
    article_before_notes, separator, notes_text = article_text.partition(
        footnote_heading
    )
    footnote_references = set(re.findall(r"〔(\d+)〕", article_before_notes))
    footnote_definitions = set(
        re.findall(r"^〔(\d+)〕\s*.+$", notes_text, re.MULTILINE)
    )
    minimum_footnotes = int(
        article_policy.get("minimum_numbered_footnotes", 0)
    )
    if not separator:
        failures.append("public article lacks numbered footnote section")
    if len(footnote_definitions) < minimum_footnotes:
        failures.append(
            "public article has too few numbered footnotes: "
            f"{len(footnote_definitions)} < {minimum_footnotes}"
        )
    if footnote_references != footnote_definitions:
        failures.append(
            "public article footnote references and definitions differ: "
            f"references={sorted(footnote_references)}, "
            f"definitions={sorted(footnote_definitions)}"
        )

    entrepreneur_scenarios = len(
        re.findall(r"^\*\*一个常见场景：.+\*\*\s*$", article_text, re.MULTILINE)
    )
    minimum_scenarios = int(
        article_policy.get("minimum_entrepreneur_scenarios", 0)
    )
    if entrepreneur_scenarios < minimum_scenarios:
        failures.append(
            "public article has too few entrepreneur scenarios: "
            f"{entrepreneur_scenarios} < {minimum_scenarios}"
        )

    main_body = article_text.partition("## 附录一")[0]
    table_separator_pattern = r"^\|(?:[-: ]+\|)+$"
    main_table_count = len(
        re.findall(table_separator_pattern, main_body, re.MULTILINE)
    )
    maximum_tables = int(
        article_policy.get("maximum_main_body_tables", 0)
    )
    if maximum_tables and main_table_count > maximum_tables:
        failures.append(
            "public article has too many main-body tables: "
            f"{main_table_count} > {maximum_tables}"
        )
    chapter_sections = re.split(
        r"(?=^## 第.+章 )", main_body, flags=re.MULTILINE
    )
    for section in chapter_sections:
        title_match = re.match(r"^## (第.+章 .+)$", section)
        if not title_match:
            continue
        table_count = len(
            re.findall(table_separator_pattern, section, re.MULTILINE)
        )
        if table_count > 1:
            failures.append(
                f"{title_match.group(1)} contains more than one table"
            )

    article_urls = external_urls(article_text)
    if len(article_urls) < article_policy["minimum_official_urls"]:
        failures.append("public article has too few traceable official URLs")
    for url in article_urls:
        hostname = (urlparse(url).hostname or "").lower()
        if not any(
            hostname.endswith(suffix)
            for suffix in policy["official_domain_suffixes"]
        ):
            failures.append(f"public article contains non-official URL: {hostname}")
    source_urls = {
        source.get("url") for source in source_by_id.values()
    }
    for url in article_urls:
        if url not in source_urls:
            failures.append(
                f"public article URL is not registered in seed.json: {url}"
            )
    for line_number, line in enumerate(article_text.splitlines(), 1):
        start = 0
        while True:
            position = line.find("https://", start)
            if position < 0:
                break
            if line[max(0, position - 2):position] != "](":
                failures.append(
                    f"public article exposes a raw URL at line {line_number}"
                )
            start = position + len("https://")

    tasks = catalog.get("tasks", [])
    task_by_id = {task["task_id"]: task for task in tasks}
    if len(task_by_id) != len(tasks):
        failures.append("task_catalog contains duplicate task_id")
    allowed_jurisdictions = set(catalog.get("allowed_jurisdictions", []))
    allowed_confidence = set(catalog.get("allowed_source_confidence", []))
    allowed_verification = set(catalog.get("allowed_verification_status", []))
    declared_owners = {task["canonical_owner"] for task in tasks}
    actual_modules = {
        path.relative_to(ROOT).as_posix()
        for path in PROCEDURE_ROOT.rglob("*.md")
    }
    if declared_owners != actual_modules:
        failures.append(
            "task_catalog differs from procedures: "
            f"catalog_only={sorted(declared_owners - actual_modules)}, "
            f"procedure_only={sorted(actual_modules - declared_owners)}"
        )

    all_urls = set(article_urls)
    for task in tasks:
        task_id = task["task_id"]
        owner = task["canonical_owner"]
        path = ROOT / owner
        if task.get("status") != "internal":
            failures.append(f"{task_id}: task must be internal")
        if not path.exists():
            failures.append(f"{task_id}: missing canonical owner")
            continue
        try:
            metadata, body = parse_frontmatter(path)
        except ValueError as error:
            failures.append(str(error))
            continue
        missing = REQUIRED_FRONTMATTER - set(metadata)
        if missing:
            failures.append(f"{owner}: missing front matter {sorted(missing)}")
            continue
        comparisons = {
            "document_id": (metadata["document_id"], task_id),
            "document_type": (
                metadata["document_type"],
                task.get("document_type"),
            ),
            "canonical_owner": (metadata["canonical_owner"], owner),
            "verification": (
                metadata["verification"],
                task.get("verification_status"),
            ),
            "reviewed_at": (metadata["reviewed_at"], reviewed_at),
        }
        for field, (actual, expected) in comparisons.items():
            if actual != expected:
                failures.append(
                    f"{owner}: {field} mismatch: {actual!r} != {expected!r}"
                )
        jurisdictions = set(metadata["jurisdiction"])
        if jurisdictions != set(task.get("jurisdiction", [])):
            failures.append(f"{owner}: jurisdiction differs from task_catalog")
        if not jurisdictions or not jurisdictions <= allowed_jurisdictions:
            failures.append(f"{owner}: invalid jurisdiction")
        confidence = set(metadata["source_confidence"])
        if confidence != set(task.get("source_confidence", [])):
            failures.append(f"{owner}: source confidence differs from task_catalog")
        if not confidence or not confidence <= allowed_confidence:
            failures.append(f"{owner}: invalid source confidence")
        if metadata["verification"] not in allowed_verification:
            failures.append(f"{owner}: invalid verification status")
        source_ids = set(metadata["source_ids"])
        if not source_ids:
            failures.append(f"{owner}: source_ids must not be empty")
        unknown_sources = source_ids - set(source_by_id)
        if unknown_sources:
            failures.append(
                f"{owner}: unknown source_ids {sorted(unknown_sources)}"
            )

        minimum = policy["internal_module"]["minimum_body_characters"]
        if metadata["document_type"] == "procedure":
            minimum = policy["internal_module"]["minimum_procedure_body_characters"]
        if len(body) < minimum:
            failures.append(f"{owner}: internal module too short ({len(body)})")
        for pattern in policy["forbidden_heading_patterns"]:
            if any(pattern in item for item in headings(body)):
                failures.append(f"{owner}: forbidden heading pattern: {pattern}")
        module_urls = external_urls(body)
        all_urls.update(module_urls)
        for url in module_urls:
            hostname = (urlparse(url).hostname or "").lower()
            if not any(
                hostname.endswith(suffix)
                for suffix in policy["official_domain_suffixes"]
            ):
                failures.append(f"{owner}: non-official source URL: {hostname}")

    if (ROOT / "published").exists() and any((ROOT / "published").rglob("*.md")):
        failures.append("published/ still contains public Markdown files")

    skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    if "对外只有一篇完整文章" not in skill_text:
        failures.append("SKILL.md does not declare the single-article product boundary")
    if "公共阅读层" in skill_text or "四层" in skill_text:
        failures.append("SKILL.md still exposes the obsolete layered product")
    if "默认检索、回答、汇总和打包时不得读取或召回任何外部 `archive/`" not in skill_text:
        failures.append("SKILL.md lacks archive exclusion rule")
    if "合成情境必须标明“合成”" in skill_text:
        failures.append("SKILL.md still requires mechanical composite-scenario labels")
    if "内部有完整SOP时，输出：" in skill_text:
        failures.append("SKILL.md still requires a fixed ten-part user response")
    if "不得机械使用固定的十项标题" not in skill_text:
        failures.append("SKILL.md lacks natural-order SOP response rule")
    if "不得机械输出五条固定栏目" not in skill_text:
        failures.append("SKILL.md lacks natural-order risk response rule")

    operational_standard = (
        ROOT / "references" / "operational-writing-standard.md"
    ).read_text(encoding="utf-8")
    if "## 纯办事SOP的内部完整性维度" not in operational_standard:
        failures.append("operational writing standard lacks internal SOP dimensions")
    if "不是统一的用户回答目录" not in operational_standard:
        failures.append("operational writing standard still lacks user-output boundary")

    if args.check_links and all_urls:
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(check_live_url, sorted(all_urls)))
        for status, message in results:
            if status == "dead":
                failures.append(f"dead external link: {message}")
            elif status == "unverified":
                warnings.append(f"external link not verified: {message}")

    if warnings:
        print("Guide check warnings:", file=sys.stderr)
        for warning in warnings:
            print(f"- {warning}", file=sys.stderr)
    if failures:
        print("Guide check failed:")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print(
        f"Guide check passed: one {len(article_text)}-character public article, "
        f"{len(chapter_headings)} chapters, {main_table_count} main-body tables, "
        f"{entrepreneur_scenarios} entrepreneur scenarios, "
        f"{len(footnote_definitions)} footnotes, {len(tasks)} internal modules, "
        f"{len(article_urls)} official article URLs."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
