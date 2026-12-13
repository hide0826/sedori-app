#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
仕入履歴データベース操作クラス

SQLite データベース `python/desktop/data/hirio.db` 内に `purchases` テーブルを作成し、
仕入情報の保存・更新・参照を提供する。

主な用途:
- 仕入情報の管理（いつ・どこで・いくらで買ったか）
- 商品マスタ(products)への参照
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from .db_path_resolve import resolve_hirio_db_path


class PurchaseDatabase:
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
        cur = self.conn.cursor()
        
        # purchases テーブル（仕入履歴）
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS purchases (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              product_id INTEGER,
              sku TEXT UNIQUE NOT NULL,
              purchase_date TEXT,
              purchase_price INTEGER,
              quantity INTEGER DEFAULT 1,
              store_code TEXT,
              store_name TEXT,
              condition_code INTEGER,
              condition_note TEXT,
              receipt_id INTEGER,
              comment TEXT,
              other_cost INTEGER DEFAULT 0,
              storage_fee INTEGER DEFAULT 0,
              sales_channel TEXT DEFAULT 'Amazon',
              created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
              updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
              FOREIGN KEY (product_id) REFERENCES products(id)
            )
            """
        )

        # インデックス作成
        cur.execute("CREATE INDEX IF NOT EXISTS idx_purchases_sku ON purchases(sku)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_purchases_purchase_date ON purchases(purchase_date)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_purchases_store_code ON purchases(store_code)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_purchases_product_id ON purchases(product_id)")

        self.conn.commit()

        # 既存DBへのカラム追加（マイグレーション）
        self._migrate_columns(cur)

    def _migrate_columns(self, cur: sqlite3.Cursor) -> None:
        """不足しているカラムを追加する"""
        # テーブル情報を取得
        cur.execute("PRAGMA table_info(purchases)")
        existing_cols = {row["name"] for row in cur.fetchall()}

        # 追加すべきカラム定義 (name, type)（古物台帳用カラムは廃止・台帳は ledger_db を参照）
        new_columns = [
            # 画像カラム（Amazon Lファイル用）
            ("image_url_1", "TEXT"),
            ("image_url_2", "TEXT"),
            ("image_url_3", "TEXT"),
            ("image_url_4", "TEXT"),
            ("image_url_5", "TEXT"),
            ("image_url_6", "TEXT"),
            ("barcode_image_url", "TEXT"),  # バーコード画像用（識別用、Amazon Lファイルには使用しない）
            # 利益率とROI
            ("expected_margin", "REAL"),  # 想定利益率（%）
            ("expected_roi", "REAL"),     # 想定ROI（%）
            # 商品ステータス管理
            ("status", "TEXT DEFAULT 'ready'"),  # 'ready': 出品可能, 'damaged': 破損, 'unlistable': 登録不可, 'storage': 保管中, 'pending': 次回出品予定
            ("status_reason", "TEXT"),  # ステータス設定の理由・詳細
            # TA0/TA3 は廃止し、今後は TP0/TP1/TP2/TP3 のみを使用する
            ("tp0", "TEXT"),
            ("tp1", "TEXT"),
            ("tp2", "TEXT"),
            ("tp3", "TEXT"),
            ("tp0_source", "TEXT"),
            ("tp1_source", "TEXT"),
            ("tp2_source", "TEXT"),
            ("tp3_source", "TEXT"),
            ("status_set_at", "DATETIME"),  # ステータスを設定した日時
            # 出品日（在庫DBとの連携用・視認用）
            ("listed_date", "TEXT"),
            ("repricing_enabled", "INTEGER DEFAULT 1"),
            # 月別運用: 個別SKUの30日刻み改定ルール（JSON）とON/OFF
            ("ladder_enabled", "INTEGER DEFAULT 0"),
            ("ladder_rules", "TEXT"),
            ("sales_channel", "TEXT DEFAULT 'Amazon'"),
            # SP-API運用時に使う在庫保管手数料（現UIでは非表示運用可）
            ("storage_fee", "INTEGER DEFAULT 0"),
            # 返金再出品（:8790 /refunds）
            ("refund_checklist", "TEXT"),
            ("refund_checklist_updated_at", "TEXT"),
            ("relist_sku", "TEXT"),
            ("relist_from_sku", "TEXT"),
        ]

        for col_name, col_def in new_columns:
            if col_name not in existing_cols:
                try:
                    cur.execute(f"ALTER TABLE purchases ADD COLUMN {col_name} {col_def}")
                    # print(f"Added column {col_name} to purchases table")
                except Exception as e:
                    print(f"Error adding column {col_name}: {e}")
        
        # 旧カラム ta0/ta3 に値があり、新カラム tp0/tp3 が空なら移行（互換用ワンショット）
        try:
            if "tp0" in existing_cols or "tp3" in existing_cols:
                # 既存_cols は ALTER 前のスナップショットなので、列の有無はSQL側で吸収しておく
                pass
            cur.execute("UPDATE purchases SET tp0 = ta0 WHERE (tp0 IS NULL OR tp0 = '') AND ta0 IS NOT NULL AND ta0 <> ''")
            cur.execute("UPDATE purchases SET tp3 = ta3 WHERE (tp3 IS NULL OR tp3 = '') AND ta3 IS NOT NULL AND ta3 <> ''")
        except Exception:
            pass

        # 旧カラム ta0 / ta3 を削除（存在する場合のみ）
        # NOTE: SQLiteのバージョン差異で DROP COLUMN が使えない場合があるため例外は握りつぶす。
        try:
            cur.execute("PRAGMA table_info(purchases)")
            existing_cols_after_migration = {row["name"] for row in cur.fetchall()}
            if "ta0" in existing_cols_after_migration:
                cur.execute("ALTER TABLE purchases DROP COLUMN ta0")
            if "ta3" in existing_cols_after_migration:
                cur.execute("ALTER TABLE purchases DROP COLUMN ta3")
        except Exception:
            pass
        self.conn.commit()

    # ========= 基本操作 =========
    def upsert(self, purchase: Dict[str, Any]) -> int:
        """
        仕入情報を挿入/更新する
        
        Args:
            purchase: 仕入情報の辞書
        
        Returns:
            挿入/更新されたレコードのID
        """
        if not purchase.get("sku"):
            raise ValueError("sku is required")

        # 既存判定
        existing = self.get_by_sku(purchase["sku"])

        fields = [
            "product_id",
            "sku",
            "purchase_date",
            "purchase_price",
            "quantity",
            "store_code",
            "store_name",
            "condition_code",
            "condition_note",
            "receipt_id",
            "comment",
            "other_cost",
            "storage_fee",
            "sales_channel",
            "expected_margin",
            "expected_roi",
            "status",
            "status_reason",
            # TP0/TP1/TP2/TP3 のみを使用（旧 ta1/ta2/ta3 は読み取り専用の互換カラムとして残す）
            "tp0",
            "tp1",
            "tp2",
            "tp3",
            "tp0_source",
            "tp1_source",
            "tp2_source",
            "tp3_source",
            "status_set_at",
            "listed_date",
            "repricing_enabled",
            "ladder_enabled",
            "ladder_rules",
            "refund_checklist",
            "refund_checklist_updated_at",
            "relist_sku",
            "relist_from_sku",
        ]
        # purchase辞書に含まれるキーのみを対象とする
        
        # 画像カラムが含まれている場合は追加
        image_fields = [
            "image_url_1", "image_url_2", "image_url_3", "image_url_4", "image_url_5", "image_url_6",
            "barcode_image_url"
        ]
        for img_field in image_fields:
            if img_field in purchase:
                fields.append(img_field)
        
        cur = self.conn.cursor()
        if existing:
            # 更新（部分更新：指定されたキーのみ更新。未指定の列をNULLで上書きしない）
            update_fields = [k for k in fields if k != "sku" and k in purchase]
            if not update_fields:
                return int(existing["id"])
            set_clause = ",".join([f"{k}=?" for k in update_fields]) + ", updated_at=CURRENT_TIMESTAMP"
            update_values = [purchase.get(k) for k in update_fields] + [purchase["sku"]]
            cur.execute(f"UPDATE purchases SET {set_clause} WHERE sku=?", update_values)
            purchase_id = existing["id"]
        else:
            # 挿入（指定されたキーのみ。skuは必須）
            insert_fields = [k for k in fields if k == "sku" or k in purchase]
            placeholders = ",".join(["?"] * len(insert_fields))
            values = [purchase.get(k) for k in insert_fields]
            cur.execute(
                f"INSERT INTO purchases ({','.join(insert_fields)}) VALUES ({placeholders})",
                values,
            )
            purchase_id = cur.lastrowid
        
        self.conn.commit()
        return purchase_id

    def get_by_sku(self, sku: str) -> Optional[Dict[str, Any]]:
        """SKUで仕入情報を取得"""
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM purchases WHERE sku = ?", (sku,))
        row = cur.fetchone()
        return dict(row) if row else None

    def get_by_id(self, purchase_id: int) -> Optional[Dict[str, Any]]:
        """IDで仕入情報を取得"""
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def list_all(self) -> List[Dict[str, Any]]:
        """全仕入情報を取得（更新日時の新しい順）"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM purchases ORDER BY IFNULL(updated_at, created_at) DESC, sku DESC"
        )
        return [dict(r) for r in cur.fetchall()]

    def list_by_date(self, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """期間で仕入情報を取得"""
        cur = self.conn.cursor()
        where = []
        params: List[Any] = []
        if start_date:
            where.append("purchase_date >= ?")
            params.append(start_date)
        if end_date:
            where.append("purchase_date <= ?")
            params.append(end_date)
        sql = "SELECT * FROM purchases"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY purchase_date DESC, sku DESC"
        cur.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]

    def list_by_store(self, store_code: str) -> List[Dict[str, Any]]:
        """店舗コードで仕入情報を取得"""
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM purchases WHERE store_code = ? ORDER BY purchase_date DESC",
            (store_code,)
        )
        return [dict(r) for r in cur.fetchall()]

    def rename_sku(self, old_sku: str, new_sku: str) -> bool:
        """
        purchases テーブル上の主キー相当（sku 列）を変更する。
        new_sku が既に別行で使われている場合は ValueError。
        """
        old_sku = (old_sku or "").strip()
        new_sku = (new_sku or "").strip()
        if not old_sku or not new_sku:
            raise ValueError("old_sku と new_sku は必須です")
        if old_sku == new_sku:
            return True
        if self.get_by_sku(new_sku):
            raise ValueError(f"SKU「{new_sku}」は既に使用されています")
        existing = self.get_by_sku(old_sku)
        if not existing:
            return False
        cur = self.conn.cursor()
        cur.execute(
            "UPDATE purchases SET sku = ?, updated_at = CURRENT_TIMESTAMP WHERE sku = ?",
            (new_sku, old_sku),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def delete(self, sku: str) -> bool:
        """SKUで仕入情報を削除"""
        cur = self.conn.cursor()
        cur.execute("DELETE FROM purchases WHERE sku = ?", (sku,))
        self.conn.commit()
        return cur.rowcount > 0

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None
