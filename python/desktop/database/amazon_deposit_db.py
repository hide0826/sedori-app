#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Amazon 実振込（トランザクションレポートの「振込」行）を hirio.db に保存する。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .db_path_resolve import resolve_hirio_db_path


class AmazonDepositDatabase:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = resolve_hirio_db_path(db_path)
        self.conn: Optional[sqlite3.Connection] = None
        self._ensure_dir()
        self._connect()
        self._init_schema()

    def _ensure_dir(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> None:
        if self.conn is None:
            self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row

    def _init_schema(self) -> None:
        assert self.conn is not None
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS amazon_deposits (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              deposit_date TEXT NOT NULL,
              amount_yen INTEGER NOT NULL,
              settlement_id TEXT NOT NULL DEFAULT '',
              source_file TEXT,
              imported_at TEXT,
              UNIQUE (deposit_date, amount_yen, settlement_id)
            )
            """
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_amazon_deposits_date "
            "ON amazon_deposits(deposit_date)"
        )
        self.conn.commit()

    def upsert_many(self, rows: List[Dict[str, Any]], *, source_file: str = "") -> int:
        """
        振込行を upsert。戻り値は挿入または更新した件数。
        """
        assert self.conn is not None
        if not rows:
            return 0
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = self.conn.cursor()
        n = 0
        for row in rows:
            deposit_date = str(row.get("deposit_date") or "").strip()[:10]
            if not deposit_date:
                continue
            try:
                amount = int(row.get("amount_yen") or 0)
            except (TypeError, ValueError):
                continue
            if amount == 0:
                continue
            settlement_id = str(row.get("settlement_id") or "").strip()
            cur.execute(
                """
                INSERT INTO amazon_deposits
                  (deposit_date, amount_yen, settlement_id, source_file, imported_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(deposit_date, amount_yen, settlement_id) DO UPDATE SET
                  source_file=excluded.source_file,
                  imported_at=excluded.imported_at
                """,
                (
                    deposit_date,
                    amount,
                    settlement_id,
                    str(source_file or row.get("source_file") or ""),
                    now,
                ),
            )
            n += 1
        self.conn.commit()
        return n

    def list_all(self) -> List[Dict[str, Any]]:
        assert self.conn is not None
        cur = self.conn.execute(
            """
            SELECT deposit_date, amount_yen, settlement_id, source_file, imported_at
            FROM amazon_deposits
            ORDER BY deposit_date DESC, id DESC
            """
        )
        return [dict(r) for r in cur.fetchall()]

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None
