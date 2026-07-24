#!/usr/bin/env python3
"""Validate the human-editable OPC legal research seed."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seed.json"
POLICY_REGISTRY = ROOT / "data" / "opc_policy_registry.json"
ALLOWED_STATUSES = {
    "effective",
    "future",
    "draft",
    "expired",
    "historical",
    "case",
    "policy",
    "standard",
    "article",
}
ALLOWED_RISKS = {"low", "medium", "high", "critical"}
LIFECYCLE_STAGES = {
    "pre_incorporation",
    "entity_selection",
    "incorporation",
    "post_incorporation",
    "product_launch",
    "commercial_operation",
    "team_building",
    "growth_and_financing",
    "incident_and_dispute",
    "suspension",
    "sale_or_transfer",
    "dissolution_and_liquidation",
    "deregistration_or_bankruptcy",
}
BUSINESS_MODELS = {
    "b2b_saas",
    "consumer_app",
    "ai_service",
    "content_platform",
    "ecommerce",
    "marketplace_platform",
    "software_outsourcing",
    "online_membership",
    "creator_business",
    "cross_border_service",
}
OBLIGATION_LEVELS = {"mandatory", "conditional", "recommended", "informational"}
EVENT_SOURCE_STATUSES = {
    "effective",
    "amended",
    "repealed",
    "draft",
    "local_practice",
    "judicial_view",
}


def require(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def main() -> None:
    data = json.loads(SEED.read_text(encoding="utf-8"))
    policy_registry = json.loads(POLICY_REGISTRY.read_text(encoding="utf-8"))
    errors: list[str] = []
    cutoff = date.fromisoformat(data["metadata"]["research_cutoff"])
    sources = data.get("sources", [])
    source_ids = [source.get("id") for source in sources]
    source_id_set = set(source_ids)

    require(len(source_ids) == len(source_id_set), "Duplicate source id", errors)
    urls: set[str] = set()
    for source in sources:
        sid = source.get("id", "<missing>")
        require(source.get("status") in ALLOWED_STATUSES, f"{sid}: invalid status", errors)
        url = source.get("url", "")
        parsed = urlparse(url)
        require(parsed.scheme == "https" and bool(parsed.netloc), f"{sid}: invalid HTTPS URL", errors)
        require(url not in urls, f"{sid}: duplicate URL", errors)
        urls.add(url)
        require(bool(source.get("issuer")), f"{sid}: missing issuer", errors)
        require(bool(source.get("accessed")), f"{sid}: missing accessed date", errors)
        require(bool(source.get("topics")), f"{sid}: missing topics", errors)
        if source.get("effective_date"):
            effective = date.fromisoformat(source["effective_date"])
            if effective > cutoff:
                require(
                    source["status"] in {"future", "draft"},
                    f"{sid}: future effective date must be future/draft",
                    errors,
                )
        if source.get("expiry_date"):
            expiry = date.fromisoformat(source["expiry_date"])
            if expiry < cutoff:
                require(source["status"] == "expired", f"{sid}: expired by cutoff", errors)

    ids_by_type: set[str] = set()
    for kind in ("rules", "cases"):
        for item in data.get(kind, []):
            item_id = item.get("id", "<missing>")
            require(item_id not in ids_by_type, f"Duplicate item id: {item_id}", errors)
            ids_by_type.add(item_id)
            require(
                item.get("source_id") in source_id_set,
                f"{kind}/{item_id}: unknown source_id",
                errors,
            )
            if kind == "rules":
                require(item.get("risk") in ALLOWED_RISKS, f"{item_id}: invalid risk", errors)

    city_keys: set[tuple[str, int]] = set()
    for step in data.get("city_steps", []):
        key = (step.get("city"), step.get("sequence"))
        require(key not in city_keys, f"Duplicate city step: {key}", errors)
        city_keys.add(key)
        require(step.get("source_id") in source_id_set, f"{key}: unknown source", errors)

    for city in ("北京", "深圳", "上海", "杭州"):
        require(any(key[0] == city for key in city_keys), f"Missing city: {city}", errors)

    policy_ids: set[str] = set()
    allowed_policy_statuses = {"effective", "future", "draft", "expired"}
    for policy in policy_registry.get("policies", []):
        policy_id = policy.get("policy_id", "<missing>")
        require(policy_id not in policy_ids, f"Duplicate OPC policy: {policy_id}", errors)
        policy_ids.add(policy_id)
        require(
            policy.get("document_status") in allowed_policy_statuses,
            f"{policy_id}: invalid policy status",
            errors,
        )
        require(
            policy.get("source_id") in source_id_set,
            f"{policy_id}: unknown source_id",
            errors,
        )
        parsed = urlparse(policy.get("official_url", ""))
        require(
            parsed.scheme == "https" and parsed.hostname is not None
            and parsed.hostname.endswith(".gov.cn"),
            f"{policy_id}: official_url must be a government HTTPS URL",
            errors,
        )
        for field in (
            "city",
            "policy_name",
            "issuer",
            "issued_at",
            "eligible_entities",
            "establishment_time_requirement",
            "industry_requirements",
            "support_items",
            "competitive_application",
            "last_verified_at",
            "verification_notes",
        ):
            require(policy.get(field) not in (None, "", []), f"{policy_id}: missing {field}", errors)
        try:
            issued = date.fromisoformat(policy.get("issued_at", ""))
            verified = date.fromisoformat(policy.get("last_verified_at", ""))
            require(issued <= cutoff, f"{policy_id}: issued after cutoff", errors)
            require(verified <= cutoff, f"{policy_id}: verified after cutoff", errors)
        except (TypeError, ValueError):
            errors.append(f"{policy_id}: invalid policy date")
        if policy.get("effective_from") and policy.get("effective_to"):
            require(
                date.fromisoformat(policy["effective_from"])
                <= date.fromisoformat(policy["effective_to"]),
                f"{policy_id}: effective_to precedes effective_from",
                errors,
            )

    event_ids: set[str] = set()
    covered_stages: set[str] = set()
    for event in data.get("event_rules", []):
        event_id = event.get("id", "<missing>")
        require(event_id not in event_ids, f"Duplicate event rule: {event_id}", errors)
        event_ids.add(event_id)
        stage = event.get("lifecycle_stage")
        require(stage in LIFECYCLE_STAGES, f"{event_id}: invalid lifecycle_stage", errors)
        if stage in LIFECYCLE_STAGES:
            covered_stages.add(stage)
        models = event.get("business_models")
        require(isinstance(models, list), f"{event_id}: business_models must be a list", errors)
        if isinstance(models, list):
            require(
                set(models).issubset(BUSINESS_MODELS),
                f"{event_id}: invalid business model",
                errors,
            )
        level = event.get("obligation_level")
        require(level in OBLIGATION_LEVELS, f"{event_id}: invalid obligation_level", errors)
        status = event.get("source_status")
        require(status in EVENT_SOURCE_STATUSES, f"{event_id}: invalid source_status", errors)
        conditions = event.get("applicable_conditions")
        required_actions = event.get("required_actions")
        recommended_actions = event.get("recommended_actions")
        require(isinstance(conditions, list), f"{event_id}: conditions must be a list", errors)
        require(isinstance(required_actions, list), f"{event_id}: required_actions must be a list", errors)
        require(isinstance(recommended_actions, list), f"{event_id}: recommended_actions must be a list", errors)
        if level == "mandatory":
            require(bool(required_actions), f"{event_id}: mandatory rule needs required_actions", errors)
            require(
                status in {"effective", "amended"},
                f"{event_id}: mandatory rule needs effective/amended status",
                errors,
            )
        if level == "conditional":
            require(bool(conditions), f"{event_id}: conditional rule needs conditions", errors)
        if status in {"draft", "repealed"}:
            require(
                level in {"recommended", "informational"},
                f"{event_id}: draft/repealed source cannot create a current duty",
                errors,
            )
        basis = event.get("legal_basis")
        require(isinstance(basis, list) and bool(basis), f"{event_id}: legal_basis required", errors)
        if isinstance(basis, list):
            for item in basis:
                require(
                    item.get("source_id") in source_id_set,
                    f"{event_id}: unknown legal basis source",
                    errors,
                )
        require(
            isinstance(event.get("needs_local_verification"), bool),
            f"{event_id}: needs_local_verification must be boolean",
            errors,
        )
        try:
            verified = date.fromisoformat(event.get("last_verified_at", ""))
            require(verified <= cutoff, f"{event_id}: verification date after cutoff", errors)
        except (TypeError, ValueError):
            errors.append(f"{event_id}: invalid last_verified_at")
        if event.get("effective_from") and event.get("effective_to"):
            require(
                date.fromisoformat(event["effective_from"])
                <= date.fromisoformat(event["effective_to"]),
                f"{event_id}: effective_to precedes effective_from",
                errors,
            )

    missing_stages = LIFECYCLE_STAGES - covered_stages
    require(not missing_stages, f"Missing lifecycle stages: {sorted(missing_stages)}", errors)

    if errors:
        print("Validation failed:")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print(
        f"OK: {len(sources)} sources, {len(data['rules'])} rules, "
        f"{len(data['event_rules'])} event rules, {len(data['cases'])} cases, "
        f"{len(data['city_steps'])} city steps, {len(policy_ids)} OPC policies; "
        f"cutoff {cutoff.isoformat()}."
    )


if __name__ == "__main__":
    main()
