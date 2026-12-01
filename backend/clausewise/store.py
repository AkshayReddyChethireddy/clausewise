"""SQLite persistence for uploaded contracts and their analysis."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Optional

from .models import ContractAnalysis


class ContractStore:
    def __init__(self, path: str = ":memory:"):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._conn.execute("""
            create table if not exists contracts (
                id text primary key,
                filename text not null,
                text text not null,
                analysis text not null,
                created_at text not null
            )""")
        self._conn.commit()

    def add(self, filename: str, text: str, analysis: ContractAnalysis) -> str:
        cid = uuid.uuid4().hex[:12]
        with self._lock:
            self._conn.execute("insert into contracts values (?, ?, ?, ?, ?)",
                               (cid, filename, text, analysis.model_dump_json(),
                                datetime.now(timezone.utc).isoformat()))
            self._conn.commit()
        return cid

    def get(self, cid: str) -> Optional[tuple[str, str, ContractAnalysis]]:
        row = self._conn.execute("select filename, text, analysis from contracts where id = ?", (cid,)).fetchone()
        if not row:
            return None
        return row[0], row[1], ContractAnalysis.model_validate_json(row[2])

    def list(self) -> list[dict]:
        rows = self._conn.execute(
            "select id, filename, analysis, created_at from contracts order by created_at desc").fetchall()
        out = []
        for cid, filename, analysis, created in rows:
            a = json.loads(analysis)
            out.append({
                "id": cid, "filename": filename, "title": a["title"], "created_at": created,
                "parties": a["terms"].get("parties", {}).get("value", []),
                "risk_counts": {s: sum(1 for r in a["risks"] if r["severity"] == s) for s in ("high", "medium", "low")},
            })
        return out

    def delete(self, cid: str) -> bool:
        with self._lock:
            cur = self._conn.execute("delete from contracts where id = ?", (cid,))
            self._conn.commit()
        return cur.rowcount > 0

    def all_ids(self) -> list[str]:
        return [r[0] for r in self._conn.execute("select id from contracts").fetchall()]
