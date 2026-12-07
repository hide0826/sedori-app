#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
月別（30日刻み）改定ルールの共通ロジック（PySide6 非依存）。

FastAPI（repricer_weekly）とデスクトップ UI の両方から利用する。
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPRICER_DAY_RANGES: List[tuple[int, int]] = [
    (1, 30), (31, 60), (61, 90), (91, 120), (121, 150),
    (151, 180), (181, 210), (211, 240), (241, 270),
    (271, 300), (301, 330), (331, 360), (361, 999),
]

# 月別運用表の12行目（1始まり）= 331-360日帯（0始まり index 11）
LADDER_ROW_INDEX_331_360 = 11

# 271-360日帯の終端日（売り切り500円向け）
CLEARANCE_BAND_ENDS: Tuple[int, ...] = (300, 330, 360)
DEFAULT_CLEARANCE_FINAL_PRICE = 500
DEFAULT_BREAK_EVEN_DAY = 270
WEIGHTED_POWER = 2.0  # 加重（後半加速）: t^2


def band_start_day_for_period_end(period_end: int) -> int:
    """ルールの days_from（帯の終端日）から、その帯の開始日を返す。"""
    for start, end in REPRICER_DAY_RANGES:
        if end == period_end:
            return start
    return 361 if period_end >= 999 else 1


def _is_ladder_row_elapsed_past(elapsed_days: Optional[int], end_day: int) -> bool:
    """経過日数が帯の終了日を超えていれば、その帯は編集不可（経過済み）。"""
    if elapsed_days is None:
        return False
    return elapsed_days > end_day


def parse_ladder_rules_json(raw: Any) -> List[Dict[str, Any]]:
    if raw is None or raw == "":
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []
    return []


def ladder_rules_to_json(rules: List[Dict[str, Any]]) -> str:
    return json.dumps(rules, ensure_ascii=False)


def row_index_for_break_even_day(break_even_day: int) -> int:
    """
    損益分岐日に対応する帯の行インデックス（0始まり）。
    その日を含む帯の終端行。見つからなければ 241-270（index 8）。
    """
    day = int(break_even_day or DEFAULT_BREAK_EVEN_DAY)
    if day < 1:
        day = DEFAULT_BREAK_EVEN_DAY
    for i, (start, end) in enumerate(REPRICER_DAY_RANGES):
        if start <= day <= end:
            return i
    # 360超などは最後の通常帯（331-360）
    return LADDER_ROW_INDEX_331_360


def margin_percent_from_target_price(
    sale_price: float,
    base_profit: float,
    target_price: float,
) -> Optional[float]:
    """目標到達価格での概算利益率(%)（手数料込み見込み利益基準・0.89補正式）。"""
    if target_price <= 0 or sale_price <= 0:
        return None
    profit = base_profit - 0.89 * (sale_price - target_price)
    return (profit / target_price) * 100.0


def target_price_from_margin_percent(
    sale_price: float,
    base_profit: float,
    margin_percent: float,
) -> Optional[float]:
    """概算利益率(%)から目標到達価格を逆算。"""
    m = float(margin_percent) / 100.0
    denom = m - 0.89
    if abs(denom) < 1e-9:
        return None
    price = (base_profit - 0.89 * sale_price) / denom
    if price <= 0:
        return None
    return price


def estimated_profit_yen(
    sale_price: float,
    base_profit: float,
    target_price: float,
) -> Optional[float]:
    """目標到達価格での概算利益（円）。"""
    if target_price <= 0 or sale_price <= 0:
        return None
    return float(base_profit - 0.89 * (sale_price - target_price))


def akaji_floor_price(target_price: float, akaji_drop_percent: float) -> Optional[int]:
    """目標到達価格と akaji% から下限価格（円）。"""
    if target_price <= 0:
        return None
    pct = max(0.0, min(100.0, float(akaji_drop_percent or 0)))
    return int(round(float(target_price) * (1.0 - pct / 100.0)))


def format_akaji_floor_summary(
    sale_price: float,
    base_profit: float,
    target_price: float,
    akaji_drop_percent: float,
) -> str:
    """akaji 下限の価格と概算利益の表示文字列。目標空は '-'。"""
    floor = akaji_floor_price(target_price, akaji_drop_percent)
    if floor is None or floor <= 0:
        return "-"
    profit = estimated_profit_yen(sale_price, base_profit, float(floor))
    if profit is None:
        return f"下限¥{floor:,}"
    rate = (profit / floor * 100.0) if floor else 0.0
    return f"下限¥{floor:,}（¥{int(round(profit)):,} / {rate:.1f}%）"


def _progress_t(k: int, n_steps: int, *, mode: str) -> float:
    if n_steps <= 0:
        return 1.0
    t = k / n_steps
    if str(mode or "even").strip().lower() in ("weighted", "accel", "加重"):
        return t ** WEIGHTED_POWER
    return t


def compute_ladder_fill_empty_prices(
    *,
    existing_prices_by_end: Dict[int, Optional[float]],
    sale_price: float,
    base_profit: float,
    break_even_day: int = DEFAULT_BREAK_EVEN_DAY,
    final_margin_percent: float = 0.0,
    mode: str = "even",
    elapsed_days: Optional[int] = None,
    clearance_to_500: bool = True,
    clearance_final_price: int = DEFAULT_CLEARANCE_FINAL_PRICE,
) -> tuple[Dict[int, Optional[float]], str, int]:
    """
    空欄の目標到達価格だけを埋める。

    - 既に値が入っている帯は上書きしない
    - 開始利益率: 埋め対象より前で埋まっている最後の帯、なければ販売予定価格時点
    - 終端: 損益分岐日の帯で final_margin_percent（既定0%）
    - mode: even（等間隔） / weighted（t^2 で後半加速）
    - clearance_to_500: 271-360の空欄を段階的に clearance_final_price へ
    """
    fills: Dict[int, Optional[float]] = {}
    if sale_price <= 0:
        return fills, "販売予定価格が0以下のため計算できません。", 0

    end_row = row_index_for_break_even_day(break_even_day)
    end_row = min(end_row, LADDER_ROW_INDEX_331_360)

    start_row: Optional[int] = None
    for i, (_start, end_day) in enumerate(REPRICER_DAY_RANGES):
        if i > end_row:
            break
        if _is_ladder_row_elapsed_past(elapsed_days, end_day):
            continue
        start_row = i
        break

    if start_row is None:
        # 損益分岐帯まで経過済みでも、クリアランス帯は埋められる場合あり
        start_row = end_row + 1

    # 開始利益率: 対象範囲より前〜内で埋まっている最後の価格
    start_price_hint: Optional[float] = None
    for i in range(0, min(end_row, len(REPRICER_DAY_RANGES) - 1) + 1):
        _s, end_day = REPRICER_DAY_RANGES[i]
        raw = existing_prices_by_end.get(end_day)
        try:
            p = float(raw) if raw is not None else 0.0
        except (TypeError, ValueError):
            p = 0.0
        if p > 0:
            start_price_hint = p

    if start_price_hint and start_price_hint > 0:
        start_margin = margin_percent_from_target_price(
            sale_price, base_profit, start_price_hint
        )
    else:
        start_margin = margin_percent_from_target_price(
            sale_price, base_profit, sale_price
        )
    if start_margin is None:
        start_margin = 0.0

    final_margin = float(final_margin_percent)
    n_steps = max(0, end_row - start_row)
    filled = 0

    if start_row <= end_row:
        for i in range(start_row, end_row + 1):
            if i >= len(REPRICER_DAY_RANGES):
                break
            _start, end_day = REPRICER_DAY_RANGES[i]
            if _is_ladder_row_elapsed_past(elapsed_days, end_day):
                continue
            raw = existing_prices_by_end.get(end_day)
            try:
                existing = float(raw) if raw is not None else 0.0
            except (TypeError, ValueError):
                existing = 0.0
            if existing > 0:
                continue

            t = _progress_t(i - start_row, n_steps, mode=mode)
            margin = start_margin + (final_margin - start_margin) * t
            price = target_price_from_margin_percent(sale_price, base_profit, margin)
            if price is None:
                continue
            if price > sale_price:
                price = sale_price
            price_i = float(int(round(price)))
            fills[end_day] = price_i
            filled += 1

    if clearance_to_500:
        c_filled = _fill_clearance_bands(
            fills,
            existing_prices_by_end=existing_prices_by_end,
            elapsed_days=elapsed_days,
            final_price=int(clearance_final_price or DEFAULT_CLEARANCE_FINAL_PRICE),
            start_price_hint=_last_known_price(
                existing_prices_by_end, fills, before_end=271
            ),
        )
        filled += c_filled

    if filled == 0:
        return fills, "埋められる空欄がありません（手入力済みか対象外）。", 0
    return fills, "", filled


def _last_known_price(
    existing: Dict[int, Optional[float]],
    fills: Dict[int, Optional[float]],
    *,
    before_end: int,
) -> Optional[float]:
    last: Optional[float] = None
    for _s, end_day in REPRICER_DAY_RANGES:
        if end_day >= before_end:
            break
        for src in (fills, existing):
            raw = src.get(end_day)
            try:
                p = float(raw) if raw is not None else 0.0
            except (TypeError, ValueError):
                p = 0.0
            if p > 0:
                last = p
                break
    return last


def _fill_clearance_bands(
    fills: Dict[int, Optional[float]],
    *,
    existing_prices_by_end: Dict[int, Optional[float]],
    elapsed_days: Optional[int],
    final_price: int,
    start_price_hint: Optional[float],
) -> int:
    """271-360の空欄を、直前価格から final_price へ等間隔で寄せる。"""
    final_p = max(1, int(final_price or DEFAULT_CLEARANCE_FINAL_PRICE))
    empty_ends: List[int] = []
    for end_day in CLEARANCE_BAND_ENDS:
        if _is_ladder_row_elapsed_past(elapsed_days, end_day):
            continue
        raw = existing_prices_by_end.get(end_day)
        try:
            existing = float(raw) if raw is not None else 0.0
        except (TypeError, ValueError):
            existing = 0.0
        if existing > 0:
            continue
        empty_ends.append(end_day)

    if not empty_ends:
        return 0

    start_p = float(start_price_hint) if start_price_hint and start_price_hint > 0 else float(final_p)
    if start_p < final_p:
        start_p = float(final_p)

    n = len(empty_ends)
    filled = 0
    for i, end_day in enumerate(empty_ends):
        # 最後の空欄帯で final_p に到達
        t = 1.0 if n <= 1 else (i + 1) / n
        price = start_p + (final_p - start_p) * t
        price_i = int(round(price))
        price_i = max(final_p, min(int(round(start_p)), price_i))
        fills[end_day] = float(price_i)
        filled += 1
    return filled


def preview_targets_at_days(
    prices_by_end: Dict[int, Optional[float]],
    days_list: Sequence[int],
) -> Dict[int, Optional[int]]:
    """指定経過日数時点の帯の目標到達価格（その日を含む帯の end）。"""
    out: Dict[int, Optional[int]] = {}
    for day in days_list:
        d = int(day)
        matched_end: Optional[int] = None
        for start, end in REPRICER_DAY_RANGES:
            if start <= d <= end:
                matched_end = end
                break
        if matched_end is None:
            out[d] = None
            continue
        raw = prices_by_end.get(matched_end)
        try:
            p = float(raw) if raw is not None else 0.0
        except (TypeError, ValueError):
            p = 0.0
        out[d] = int(round(p)) if p > 0 else None
    return out


def collect_skus_over_days(
    rows: Sequence[Any],
    *,
    day_threshold: int = 360,
    sku_key: str = "sku",
    days_key: str = "days",
    limit: int = 20,
) -> tuple[List[str], int]:
    """
    経過日数が threshold 超の SKU 一覧（表示用に limit 件まで）と総数。
    rows は dict または属性アクセス可能な行。
    """
    found: List[str] = []
    total = 0
    for row in rows:
        if isinstance(row, dict):
            sku = str(row.get(sku_key) or row.get("SKU") or "").strip()
            days_raw = row.get(days_key)
            if days_raw is None:
                days_raw = row.get("days_since_listed")
        else:
            sku = str(getattr(row, sku_key, None) or getattr(row, "SKU", "") or "").strip()
            days_raw = getattr(row, days_key, None)
        if not sku:
            continue
        try:
            days_i = int(float(days_raw))
        except (TypeError, ValueError):
            continue
        if days_i > int(day_threshold):
            total += 1
            if len(found) < max(0, int(limit)):
                found.append(sku)
    return found, total
