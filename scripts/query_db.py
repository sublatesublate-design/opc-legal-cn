#!/usr/bin/env python3
"""Query the generated OPC legal SQLite database."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "opc_legal_cn.db"


def ensure_database() -> None:
    if DB.exists():
        return
    builder = ROOT / "scripts" / "build_db.py"
    result = subprocess.run(
        [sys.executable, str(builder)],
        cwd=ROOT,
        check=False,
    )
    if result.returncode or not DB.exists():
        raise SystemExit(f"Database build failed: {builder}")


def rows(connection: sqlite3.Connection, query: str, params: tuple = ()) -> None:
    connection.row_factory = sqlite3.Row
    found = connection.execute(query, params).fetchall()
    if not found:
        print("No results.")
        return
    for item in found:
        print(" | ".join(f"{key}={item[key]}" for key in item.keys()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    search = sub.add_parser("search", help="Full-text-like search across rules, sources, and cases")
    search.add_argument("term")

    rules = sub.add_parser("rules", help="List rules, optionally by topic")
    rules.add_argument("--topic")

    events = sub.add_parser("events", help="List event rules by lifecycle stage, business model, or level")
    events.add_argument("--stage")
    events.add_argument("--business-model")
    events.add_argument("--level")

    matrix = sub.add_parser(
        "matrix",
        help="Project events into Agent facts, authority, steps, result, failure, and referral fields",
    )
    matrix.add_argument("--stage")
    matrix.add_argument("--business-model")

    cases = sub.add_parser("cases", help="List cases, optionally by topic substring")
    cases.add_argument("--topic")

    city = sub.add_parser("city", help="List startup steps for a city")
    city.add_argument("--name", required=True, choices=["北京", "深圳", "上海", "杭州"])

    sources = sub.add_parser("sources", help="List sources, optionally by status or topic")
    sources.add_argument("--status")
    sources.add_argument("--topic")

    args = parser.parse_args()
    ensure_database()

    with sqlite3.connect(DB) as connection:
        if args.command == "search":
            term = f"%{args.term}%"
            rows(
                connection,
                """
                SELECT 'rule' AS kind, r.id, r.topic, r.proposition AS result,
                       s.status, s.url
                FROM rules r JOIN sources s ON s.id = r.source_id
                WHERE r.proposition LIKE ? OR COALESCE(r.notes, '') LIKE ?
                   OR r.topic LIKE ?
                UNION ALL
                SELECT 'source', s.id, GROUP_CONCAT(st.topic, ','),
                       s.title, s.status, s.url
                FROM sources s JOIN source_topics st ON st.source_id = s.id
                WHERE s.title LIKE ? OR s.issuer LIKE ? OR st.topic LIKE ?
                GROUP BY s.id
                UNION ALL
                SELECT 'case', c.id, c.topic, c.name || '：' || c.holding,
                       s.status, s.url
                FROM cases c JOIN sources s ON s.id = c.source_id
                WHERE c.name LIKE ? OR c.topic LIKE ? OR c.holding LIKE ?
                UNION ALL
                SELECT 'event', e.id, e.lifecycle_stage,
                       e.title || '：' || e.trigger_event,
                       e.source_status, ''
                FROM event_rules e
                WHERE e.title LIKE ? OR e.trigger_event LIKE ?
                   OR e.required_actions LIKE ? OR e.recommended_actions LIKE ?
                ORDER BY kind, id
                """,
                (term,) * 13,
            )
        elif args.command == "rules":
            if args.topic:
                rows(
                    connection,
                    """
                    SELECT r.id, r.topic, r.risk, r.proposition, r.article,
                           s.status, s.url
                    FROM rules r JOIN sources s ON s.id = r.source_id
                    WHERE r.topic = ? ORDER BY r.risk DESC, r.id
                    """,
                    (args.topic,),
                )
            else:
                rows(
                    connection,
                    """
                    SELECT r.id, r.topic, r.risk, r.proposition,
                           s.status, s.url
                    FROM rules r JOIN sources s ON s.id = r.source_id
                    ORDER BY r.topic, r.id
                    """,
                )
        elif args.command == "events":
            clauses: list[str] = []
            params: list[str] = []
            if args.stage:
                clauses.append("lifecycle_stage = ?")
                params.append(args.stage)
            if args.business_model:
                clauses.append("business_models LIKE ?")
                params.append(f'%"{args.business_model}"%')
            if args.level:
                clauses.append("obligation_level = ?")
                params.append(args.level)
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            rows(
                connection,
                f"""
                SELECT id, title, lifecycle_stage, obligation_level, trigger_event,
                       deadline, responsible_role, required_documents,
                       evidence_to_retain, source_status, last_verified_at,
                       needs_local_verification
                FROM event_rules
                {where}
                ORDER BY lifecycle_stage, obligation_level, id
                """,
                tuple(params),
            )
        elif args.command == "matrix":
            clauses: list[str] = []
            params: list[str] = []
            if args.stage:
                clauses.append("lifecycle_stage = ?")
                params.append(args.stage)
            if args.business_model:
                clauses.append("business_models LIKE ?")
                params.append(f'%"{args.business_model}"%')
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            rows(
                connection,
                f"""
                SELECT event_id, user_facts, lifecycle_stage, business_models,
                       registration_place, obligation_level,
                       competent_authority, materials, mandatory_steps,
                       recommended_steps, completion_result, failure_branch,
                       evidence, legal_basis, source_status, last_verified_at,
                       professional_referral
                FROM agent_task_matrix
                {where}
                ORDER BY lifecycle_stage, obligation_level, event_id
                """,
                tuple(params),
            )
        elif args.command == "cases":
            if args.topic:
                rows(
                    connection,
                    """
                    SELECT c.name, c.court, c.docket, c.topic, c.holding,
                           c.opc_use, s.url
                    FROM cases c JOIN sources s ON s.id = c.source_id
                    WHERE c.topic LIKE ? ORDER BY c.id
                    """,
                    (f"%{args.topic}%",),
                )
            else:
                rows(
                    connection,
                    """
                    SELECT c.name, c.court, c.docket, c.topic, c.holding,
                           c.opc_use, s.url
                    FROM cases c JOIN sources s ON s.id = c.source_id
                    ORDER BY c.topic, c.id
                    """,
                )
        elif args.command == "city":
            rows(
                connection,
                """
                SELECT c.city, c.sequence, c.step, s.url
                FROM city_steps c JOIN sources s ON s.id = c.source_id
                WHERE c.city = ? ORDER BY c.sequence
                """,
                (args.name,),
            )
        elif args.command == "sources":
            clauses: list[str] = []
            params: list[str] = []
            if args.status:
                clauses.append("s.status = ?")
                params.append(args.status)
            if args.topic:
                clauses.append("st.topic = ?")
                params.append(args.topic)
            where = " WHERE " + " AND ".join(clauses) if clauses else ""
            rows(
                connection,
                f"""
                SELECT s.id, s.title, s.issuer, s.status, s.effective_date,
                       s.expiry_date, GROUP_CONCAT(st.topic, ',') AS topics, s.url
                FROM sources s JOIN source_topics st ON st.source_id = s.id
                {where}
                GROUP BY s.id ORDER BY s.status, s.title
                """,
                tuple(params),
            )


if __name__ == "__main__":
    main()
