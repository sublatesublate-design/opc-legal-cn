#!/usr/bin/env python3
"""Build the generated SQLite research database from data/seed.json."""

from __future__ import annotations

from contextlib import closing
import json
import os
import sqlite3
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seed.json"
DB = ROOT / "data" / "opc_legal_cn.db"
BUILDING_DB = ROOT / "data" / "opc_legal_cn.db.building"


SCHEMA = """
PRAGMA page_size = 4096;
PRAGMA auto_vacuum = NONE;
PRAGMA foreign_keys = ON;

CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    issuer TEXT NOT NULL,
    status TEXT NOT NULL,
    effective_date TEXT,
    expiry_date TEXT,
    accessed TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE
);

CREATE TABLE source_topics (
    source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    topic TEXT NOT NULL,
    PRIMARY KEY (source_id, topic)
);

CREATE TABLE rules (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    proposition TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    article TEXT,
    risk TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE event_rules (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    lifecycle_stage TEXT NOT NULL,
    business_models TEXT NOT NULL,
    trigger_event TEXT NOT NULL,
    applicable_conditions TEXT NOT NULL,
    obligation_level TEXT NOT NULL,
    required_actions TEXT NOT NULL,
    recommended_actions TEXT NOT NULL,
    deadline TEXT,
    responsible_role TEXT NOT NULL,
    required_documents TEXT NOT NULL,
    evidence_to_retain TEXT NOT NULL,
    legal_consequence TEXT NOT NULL,
    jurisdiction TEXT NOT NULL,
    legal_basis TEXT NOT NULL,
    source_authority TEXT NOT NULL,
    source_status TEXT NOT NULL,
    effective_from TEXT,
    effective_to TEXT,
    last_verified_at TEXT NOT NULL,
    needs_local_verification INTEGER NOT NULL CHECK(needs_local_verification IN (0, 1))
);

CREATE TABLE cases (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    court TEXT NOT NULL,
    docket TEXT,
    topic TEXT NOT NULL,
    holding TEXT NOT NULL,
    opc_use TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id)
);

CREATE TABLE city_steps (
    city TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    step TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES sources(id),
    PRIMARY KEY (city, sequence)
);

CREATE INDEX idx_sources_status ON sources(status);
CREATE INDEX idx_topics_topic ON source_topics(topic);
CREATE INDEX idx_rules_topic ON rules(topic);
CREATE INDEX idx_event_stage ON event_rules(lifecycle_stage);
CREATE INDEX idx_event_level ON event_rules(obligation_level);
CREATE INDEX idx_event_verified ON event_rules(last_verified_at);
CREATE INDEX idx_cases_topic ON cases(topic);

CREATE VIEW agent_task_matrix AS
SELECT
    id AS event_id,
    trigger_event || '；适用条件：' || applicable_conditions AS user_facts,
    lifecycle_stage,
    business_models,
    jurisdiction AS registration_place,
    trigger_event,
    obligation_level,
    source_authority AS competent_authority,
    required_documents AS materials,
    required_actions AS mandatory_steps,
    recommended_actions AS recommended_steps,
    title || '；完成证据：' || evidence_to_retain AS completion_result,
    legal_consequence AS failure_branch,
    evidence_to_retain AS evidence,
    legal_basis,
    source_status,
    last_verified_at,
    CASE
        WHEN lifecycle_stage IN (
            'growth_and_financing',
            'incident_and_dispute',
            'dissolution_and_liquidation',
            'deregistration_or_bankruptcy'
        ) OR needs_local_verification = 1
        THEN '按具体问题向律师、会计师、税务师、安全人员或属地机关交接，并保存答复和交付物'
        ELSE '根据事实风险决定是否专业分流'
    END AS professional_referral
FROM event_rules;
"""


def main() -> None:
    data = json.loads(SEED.read_text(encoding="utf-8"))
    DB.parent.mkdir(parents=True, exist_ok=True)
    BUILDING_DB.unlink(missing_ok=True)
    try:
        with closing(sqlite3.connect(BUILDING_DB)) as connection:
            connection.executescript(SCHEMA)
            connection.executemany(
                "INSERT INTO metadata(key, value) VALUES (?, ?)",
                [(key, str(value)) for key, value in data["metadata"].items()],
            )
            for source in data["sources"]:
                connection.execute(
                    """
                    INSERT INTO sources(
                        id, title, issuer, status, effective_date, expiry_date, accessed, url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source["id"],
                        source["title"],
                        source["issuer"],
                        source["status"],
                        source.get("effective_date"),
                        source.get("expiry_date"),
                        source["accessed"],
                        source["url"],
                    ),
                )
                connection.executemany(
                    "INSERT INTO source_topics(source_id, topic) VALUES (?, ?)",
                    [(source["id"], topic) for topic in source["topics"]],
                )
            connection.executemany(
                """
                INSERT INTO rules(id, topic, proposition, source_id, article, risk, notes)
                VALUES (:id, :topic, :proposition, :source_id, :article, :risk, :notes)
                """,
                data["rules"],
            )
            event_columns = (
                "id", "title", "lifecycle_stage", "business_models", "trigger_event",
                "applicable_conditions", "obligation_level", "required_actions",
                "recommended_actions", "deadline", "responsible_role",
                "required_documents", "evidence_to_retain", "legal_consequence",
                "jurisdiction", "legal_basis", "source_authority", "source_status",
                "effective_from", "effective_to", "last_verified_at",
                "needs_local_verification",
            )
            event_rows = []
            for event in data["event_rules"]:
                row = []
                for column in event_columns:
                    value = event[column]
                    if isinstance(value, (list, dict)):
                        value = json.dumps(value, ensure_ascii=False)
                    elif isinstance(value, bool):
                        value = int(value)
                    row.append(value)
                event_rows.append(tuple(row))
            placeholders = ", ".join("?" for _ in event_columns)
            connection.executemany(
                f"INSERT INTO event_rules({', '.join(event_columns)}) VALUES ({placeholders})",
                event_rows,
            )
            connection.executemany(
                """
                INSERT INTO cases(id, name, court, docket, topic, holding, opc_use, source_id)
                VALUES (:id, :name, :court, :docket, :topic, :holding, :opc_use, :source_id)
                """,
                data["cases"],
            )
            connection.executemany(
                """
                INSERT INTO city_steps(city, sequence, step, source_id)
                VALUES (:city, :sequence, :step, :source_id)
                """,
                data["city_steps"],
            )
            connection.commit()
            connection.execute("VACUUM")
        os.replace(BUILDING_DB, DB)
    finally:
        BUILDING_DB.unlink(missing_ok=True)
    print(
        f"Built {DB} with {len(data['sources'])} sources, "
        f"{len(data['rules'])} rules, {len(data['cases'])} cases, "
        f"{len(data['event_rules'])} event rules, and "
        f"{len(data['city_steps'])} city steps."
    )


if __name__ == "__main__":
    main()
