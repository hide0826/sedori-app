#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作業スナップショットの保存・呼出・削除。"""

from __future__ import annotations

from desktop.services.inventory_work_snapshot import (
    MAX_WORK_SNAPSHOTS,
    clear_session_records,
    delete_work_snapshot,
    list_work_snapshots,
    load_session_records,
    load_work_snapshot,
    save_session_records,
    save_work_snapshot,
)


def test_save_list_load_and_modes_are_separate(tmp_path):
    save_work_snapshot("online", "ネットA", [{"商品名": "イヤホン"}], root=tmp_path)
    save_work_snapshot("store", "店舗A", [{"商品名": "本"}], root=tmp_path)
    online = list_work_snapshots("online", root=tmp_path)
    store = list_work_snapshots("store", root=tmp_path)
    assert len(online) == 1
    assert online[0]["name"] == "ネットA"
    assert len(store) == 1
    loaded = load_work_snapshot("online", online[0]["id"], root=tmp_path)
    assert loaded is not None
    assert loaded["records"][0]["商品名"] == "イヤホン"


def test_delete_work_snapshot(tmp_path):
    meta = save_work_snapshot("online", "消す", [{"商品名": "A"}], root=tmp_path)
    delete_work_snapshot("online", meta["id"], root=tmp_path)
    assert list_work_snapshots("online", root=tmp_path) == []
    assert load_work_snapshot("online", meta["id"], root=tmp_path) is None


def test_keeps_only_latest_limit(tmp_path):
    last_id = ""
    for i in range(MAX_WORK_SNAPSHOTS + 3):
        meta = save_work_snapshot("store", f"n{i}", [{"i": i}], root=tmp_path)
        last_id = meta["id"]
    items = list_work_snapshots("store", root=tmp_path)
    assert len(items) == MAX_WORK_SNAPSHOTS
    assert items[0]["id"] == last_id


def test_session_records_roundtrip(tmp_path):
    save_session_records("online", [{"商品名": "DVD", "ASIN": "B0TEST"}], root=tmp_path)
    rows = load_session_records("online", root=tmp_path)
    assert len(rows) == 1
    assert rows[0]["ASIN"] == "B0TEST"
    clear_session_records("online", root=tmp_path)
    assert load_session_records("online", root=tmp_path) == []


def test_empty_session_save_does_not_wipe_existing(tmp_path):
    save_session_records("online", [{"商品名": "残す"}], root=tmp_path)
    save_session_records("online", [], root=tmp_path)  # 空の誤保存は無視
    rows = load_session_records("online", root=tmp_path)
    assert len(rows) == 1
    assert rows[0]["商品名"] == "残す"
    save_session_records("online", [], root=tmp_path, allow_empty=True)
    assert load_session_records("online", root=tmp_path) == []
