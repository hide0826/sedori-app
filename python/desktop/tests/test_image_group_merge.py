#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""JANグループ D&D マージ（並び替え）の単体テスト。"""

from __future__ import annotations

from datetime import datetime

from desktop.services.image_service import ImageRecord, ImageService
from desktop.ui.image_manager.support import reorder_records_into_group


def _rec(path: str, jan: str | None = None) -> ImageRecord:
    return ImageRecord(
        path=path,
        capture_dt=datetime(2026, 1, 1, 12, 0, 0),
        jan_candidate=jan,
        width=100,
        height=100,
    )


def test_reorder_merges_split_same_jan_into_one_group():
    """同一 JAN が別商品の間で分断されていても、先のグループへ寄せると1グループになる。"""
    jan_a = "4984824847149"
    jan_b = "4950096186002"
    records = [
        _rec("item-10.jpg", jan_a),
        _rec("item-100.jpg", jan_b),
        _rec("item-11.jpg", jan_a),
    ]
    svc = ImageService()
    before = svc.group_by_jan(records)
    assert [g.jan for g in before] == [jan_a, jan_b, jan_a]
    assert len(before[0].images) == 1
    assert len(before[2].images) == 1

    target_paths = [img.path for img in before[0].images]
    merged, count = reorder_records_into_group(
        records,
        move_paths=["item-11.jpg"],
        target_group_paths=target_paths,
        new_group_key=jan_a,
    )
    assert count == 1
    assert [r.path for r in merged] == ["item-10.jpg", "item-11.jpg", "item-100.jpg"]

    after = svc.group_by_jan(merged)
    assert [g.jan for g in after] == [jan_a, jan_b]
    assert [r.path for r in after[0].images] == ["item-10.jpg", "item-11.jpg"]
    assert [r.path for r in after[1].images] == ["item-100.jpg"]


def test_reorder_assigns_new_jan_when_moving_to_other_group():
    """別 JAN グループへ落とすと JAN が変わり、そのグループに隣接する。"""
    records = [
        _rec("a.jpg", "11111111"),
        _rec("b.jpg", "22222222"),
        _rec("c.jpg", "33333333"),
    ]
    merged, count = reorder_records_into_group(
        records,
        move_paths=["c.jpg"],
        target_group_paths=["a.jpg"],
        new_group_key="11111111",
    )
    assert count == 1
    assert [r.path for r in merged] == ["a.jpg", "c.jpg", "b.jpg"]
    assert merged[0].jan_candidate == "11111111"
    assert merged[1].jan_candidate == "11111111"
    assert merged[2].jan_candidate == "22222222"

    groups = ImageService().group_by_jan(merged)
    assert [g.jan for g in groups] == ["11111111", "22222222"]
    assert len(groups[0].images) == 2


def test_reorder_preserves_drop_order_for_multiple_images():
    records = [
        _rec("g1a.jpg", "11111111"),
        _rec("other.jpg", "22222222"),
        _rec("x.jpg", "33333333"),
        _rec("y.jpg", "33333333"),
    ]
    merged, count = reorder_records_into_group(
        records,
        move_paths=["y.jpg", "x.jpg"],
        target_group_paths=["g1a.jpg"],
        new_group_key="11111111",
    )
    assert count == 2
    assert [r.path for r in merged] == ["g1a.jpg", "y.jpg", "x.jpg", "other.jpg"]
    assert all(r.jan_candidate == "11111111" for r in merged[:3])
