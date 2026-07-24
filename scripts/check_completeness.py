#!/usr/bin/env python3
"""Check single-article publication and internal event/task coverage."""

from __future__ import annotations

import json
from pathlib import Path
import re

from release_metadata import parse_manifest


SKILL = Path(__file__).resolve().parents[1]
SEED = SKILL / "data" / "seed.json"
CATALOG = SKILL / "data" / "task_catalog.json"
MANIFEST = SKILL / "manifest.yaml"
TEMPLATE_INDEX = SKILL / "references" / "template-generation-index.md"
POLICY = SKILL / "data" / "publication_policy.json"
OPC_POLICY_REGISTRY = SKILL / "data" / "opc_policy_registry.json"
REPOSITORY_FILES = (
    SKILL / "README.md",
    SKILL / "CHANGELOG.md",
    SKILL / "LICENSE.md",
    SKILL / ".gitignore",
    SKILL / ".gitattributes",
    SKILL / ".github" / "workflows" / "validate.yml",
)


def main() -> None:
    errors: list[str] = []
    for path in (
        SEED,
        CATALOG,
        MANIFEST,
        TEMPLATE_INDEX,
        POLICY,
        OPC_POLICY_REGISTRY,
        *REPOSITORY_FILES,
    ):
        if not path.exists():
            errors.append(f"missing required file: {path.relative_to(SKILL)}")
    if errors:
        raise SystemExit("\n".join(f"- {error}" for error in errors))

    data = json.loads(SEED.read_text(encoding="utf-8"))
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    manifest = parse_manifest(MANIFEST)
    policy_registry = json.loads(OPC_POLICY_REGISTRY.read_text(encoding="utf-8"))
    metadata = data.get("metadata", {})
    package = manifest.get("package", {})

    if not re.fullmatch(r"\d+\.\d+\.\d+", str(package.get("version", ""))):
        errors.append("manifest package.version 必须是三段式版本号")
    if package.get("license") != "MIT":
        errors.append("manifest package.license 必须为 MIT")
    if package.get("generated_database_in_package") is not False:
        errors.append("manifest 必须声明 generated_database_in_package: false")
    if package.get("database_source") != "data/seed.json":
        errors.append("manifest database_source 必须指向 data/seed.json")
    if package.get("internal_release_manifest") != "RELEASE-MANIFEST.json":
        errors.append("manifest 缺少包内 RELEASE-MANIFEST.json 声明")
    if manifest.get("archive_in_package") is not False:
        errors.append("manifest 必须明确 archive_in_package: false")
    if list(SKILL.glob("*.zip")):
        errors.append("源码仓库根目录不得提交发布ZIP")

    article_file = manifest.get("public_article_file")
    if article_file != catalog.get("public_product"):
        errors.append("manifest 与 task_catalog 的唯一公开文章不一致")
    if not article_file or not (SKILL / str(article_file)).exists():
        errors.append("唯一公开文章不存在")
    if manifest.get("public_article_status") != "published":
        errors.append("唯一公开文章必须标记 published")

    declared_stages = set(metadata.get("lifecycle_stages", []))
    actual_stages = {item["lifecycle_stage"] for item in data.get("event_rules", [])}
    if actual_stages != declared_stages:
        errors.append(
            "event stage coverage differs from seed metadata: "
            f"missing={sorted(declared_stages - actual_stages)}, "
            f"extra={sorted(actual_stages - declared_stages)}"
        )
    declared_models = set(metadata.get("business_models", []))
    actual_models = {
        model
        for item in data.get("event_rules", [])
        for model in item.get("business_models", [])
    }
    if actual_models != declared_models:
        errors.append(
            "event business-model coverage differs from seed metadata: "
            f"missing={sorted(declared_models - actual_models)}, "
            f"extra={sorted(actual_models - declared_models)}"
        )

    source_ids = {source["id"] for source in data.get("sources", [])}
    for event in data.get("event_rules", []):
        if not event.get("legal_basis"):
            errors.append(f"{event['id']}: event rule lacks legal_basis")
        for basis in event.get("legal_basis", []):
            if basis.get("source_id") not in source_ids:
                errors.append(f"{event['id']}: unknown source {basis.get('source_id')}")
        if event["obligation_level"] == "mandatory":
            if event["source_status"] not in {"effective", "amended"}:
                errors.append(f"{event['id']}: mandatory status is not current")
            if not event["required_actions"]:
                errors.append(f"{event['id']}: mandatory rule lacks actions")

    template_text = TEMPLATE_INDEX.read_text(encoding="utf-8")
    template_numbers = sorted(
        int(value)
        for value in set(
            re.findall(r"^\|\s*T(\d+)\s*\|", template_text, re.MULTILINE)
        )
    )
    if not template_numbers or template_numbers[0] != 1:
        errors.append("template-generation index must start at T01")
    elif template_numbers != list(range(1, template_numbers[-1] + 1)):
        errors.append("template-generation IDs must be contiguous")
    for warning in (
        "不包含可直接签署的成品模板",
        "工作稿",
        "不得把模型生成稿描述为正式标准模板",
    ):
        if warning not in template_text:
            errors.append(f"template index missing boundary warning: {warning}")

    tasks = catalog.get("tasks", [])
    task_by_id = {task["task_id"]: task for task in tasks}
    if len(task_by_id) != len(tasks):
        errors.append("task_catalog 存在重复 task_id")
    allowed_jurisdictions = set(catalog.get("allowed_jurisdictions", []))
    allowed_confidence = set(catalog.get("allowed_source_confidence", []))
    allowed_verification = set(catalog.get("allowed_verification_status", []))
    for task in tasks:
        task_id = task["task_id"]
        if task.get("status") != "internal":
            errors.append(f"{task_id}: status is not internal")
        if task.get("verification_status") not in allowed_verification:
            errors.append(f"{task_id}: invalid verification_status")
        if not set(task.get("jurisdiction", [])) <= allowed_jurisdictions:
            errors.append(f"{task_id}: invalid jurisdiction")
        if not set(task.get("source_confidence", [])) <= allowed_confidence:
            errors.append(f"{task_id}: invalid source_confidence")
        owner = SKILL / task["canonical_owner"]
        if not owner.exists():
            errors.append(f"{task_id}: canonical owner missing")
        unknown_dependencies = set(task.get("depends_on", [])) - set(task_by_id)
        if unknown_dependencies:
            errors.append(
                f"{task_id}: unknown dependencies {sorted(unknown_dependencies)}"
            )

    if not policy_registry.get("policies"):
        errors.append("OPC 城市政策核验库不得为空")
    if (SKILL / "published").exists() and any((SKILL / "published").rglob("*.md")):
        errors.append("published/ 仍含旧的多文章公开内容")

    if errors:
        print("Completeness check failed:")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    formal_stages = {
        stage for task in tasks for stage in task.get("lifecycle_stage", [])
    }
    print(
        f"OK: package {package['version']}; one public article; "
        f"{len(tasks)} internal modules; "
        f"{len(formal_stages)} module-covered lifecycle stages; "
        f"{len(declared_stages)} event-knowledge stages; "
        f"{len(declared_models)} business models; "
        f"{len(policy_registry['policies'])} verified OPC policy records; "
        f"{len(template_numbers)} template-generation entries."
    )


if __name__ == "__main__":
    main()
