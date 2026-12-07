#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""月別ラダー: 空欄埋め・加重・クリアランス・akaji表示・360日SKU収集。"""

from __future__ import annotations

import unittest

from utils.repricer_ladder_core import (
    REPRICER_DAY_RANGES,
    akaji_floor_price,
    collect_skus_over_days,
    compute_ladder_fill_empty_prices,
    format_akaji_floor_summary,
    preview_targets_at_days,
    row_index_for_break_even_day,
)


class TestLadderFillEmpty(unittest.TestCase):
    def test_break_even_row_270(self):
        self.assertEqual(row_index_for_break_even_day(270), 8)  # 241-270
        self.assertEqual(row_index_for_break_even_day(60), 1)

    def test_fill_empty_keeps_anchors(self):
        existing = {end: None for _s, end in REPRICER_DAY_RANGES}
        existing[60] = 10440.0
        existing[90] = 9980.0
        fills, err, filled = compute_ladder_fill_empty_prices(
            existing_prices_by_end=existing,
            sale_price=11310.0,
            base_profit=4979.0,
            break_even_day=270,
            final_margin_percent=0.0,
            mode="even",
            clearance_to_500=False,
        )
        self.assertEqual(err, "")
        self.assertGreater(filled, 0)
        self.assertNotIn(60, fills)  # 手入力は埋め結果に出さない（上書きしない）
        self.assertNotIn(90, fills)
        # 損益分岐帯まで何か埋まっている
        self.assertIn(270, fills)
        self.assertIsNotNone(fills[270])
        self.assertGreater(float(fills[270]), 0)

    def test_weighted_lower_than_even_midway(self):
        existing = {end: None for _s, end in REPRICER_DAY_RANGES}
        even, _, _ = compute_ladder_fill_empty_prices(
            existing_prices_by_end=existing,
            sale_price=10000.0,
            base_profit=4000.0,
            break_even_day=270,
            final_margin_percent=0.0,
            mode="even",
            clearance_to_500=False,
        )
        weighted, _, _ = compute_ladder_fill_empty_prices(
            existing_prices_by_end=existing,
            sale_price=10000.0,
            base_profit=4000.0,
            break_even_day=270,
            final_margin_percent=0.0,
            mode="weighted",
            clearance_to_500=False,
        )
        # 中盤（例: 150日帯）は加重の方が高めに残りやすい（後半加速＝前半は緩い）
        self.assertIn(150, even)
        self.assertIn(150, weighted)
        self.assertGreaterEqual(float(weighted[150]), float(even[150]) - 1)

    def test_clearance_500(self):
        existing = {end: None for _s, end in REPRICER_DAY_RANGES}
        existing[270] = 3000.0
        fills, err, filled = compute_ladder_fill_empty_prices(
            existing_prices_by_end=existing,
            sale_price=10000.0,
            base_profit=4000.0,
            break_even_day=270,
            final_margin_percent=0.0,
            mode="even",
            clearance_to_500=True,
            clearance_final_price=500,
        )
        self.assertEqual(err, "")
        self.assertIn(360, fills)
        self.assertEqual(int(fills[360]), 500)
        self.assertGreater(filled, 0)

    def test_akaji_floor(self):
        self.assertEqual(akaji_floor_price(10440, 2), 10231)
        txt = format_akaji_floor_summary(11310, 4979, 10440, 2)
        self.assertIn("下限¥", txt)
        self.assertIn("%", txt)

    def test_preview(self):
        prices = {60: 10000.0, 180: 8000.0, 270: 6000.0}
        prev = preview_targets_at_days(prices, [60, 180, 270])
        self.assertEqual(prev[60], 10000)
        self.assertEqual(prev[180], 8000)
        self.assertEqual(prev[270], 6000)

    def test_collect_over360(self):
        rows = [
            {"sku": "A", "days": 400},
            {"sku": "B", "days": 100},
            {"sku": "C", "days": 361},
        ]
        skus, total = collect_skus_over_days(rows, day_threshold=360, limit=20)
        self.assertEqual(total, 2)
        self.assertEqual(set(skus), {"A", "C"})


if __name__ == "__main__":
    unittest.main()
