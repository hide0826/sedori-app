#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SP-API Finances（financialEventGroups）から Amazon 実振込を取得する。
"""

from __future__ import annotations

import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional


def _ensure_shared_on_path() -> Optional[Path]:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "shared" / "sp_api_client.py"
        if candidate.exists():
            shared = parent / "shared"
            shared_str = str(shared)
            if shared_str not in sys.path:
                sys.path.insert(0, shared_str)
            return shared
    return None


def build_sp_api_client():
    if _ensure_shared_on_path() is None:
        raise RuntimeError("C:/HIRIO/shared/sp_api_client.py が見つかりません。")
    from sp_api_client import SpApiClient  # noqa: WPS433

    return SpApiClient()


def started_after_iso(*, days: int = 90) -> str:
    days = max(1, min(180, int(days)))
    dt = datetime.now(timezone.utc) - timedelta(days=days)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _payload(body: Any) -> Dict[str, Any]:
    if not isinstance(body, dict):
        return {}
    inner = body.get("payload")
    if isinstance(inner, dict):
        return inner
    return body


def _to_int_money(raw: Any) -> Optional[int]:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        if isinstance(raw, float) and (math.isnan(raw) or math.isinf(raw)):
            return None
        return int(abs(round(float(raw))))
    s = str(raw).strip().replace(",", "").replace("¥", "")
    if not s:
        return None
    try:
        return int(abs(round(float(s))))
    except ValueError:
        return None


def _parse_deposit_date(raw: Any) -> Optional[str]:
    s = str(raw or "").strip()
    if not s:
        return None
    # 2026-11-15T00:00:00Z / with offset
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        # 日本日付に寄せる（振込日の見え方）
        if dt.tzinfo is not None:
            jst = timezone(timedelta(hours=9))
            dt = dt.astimezone(jst)
        return dt.date().isoformat()
    except ValueError:
        pass
    digits = "".join(ch for ch in s if ch.isdigit())
    if len(digits) >= 8:
        try:
            return datetime.strptime(digits[:8], "%Y%m%d").date().isoformat()
        except ValueError:
            return None
    return None


def parse_financial_event_groups_to_deposits(body: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """
    financialEventGroups 応答から振込行を正規化する。

    FundTransferDate があり金額が取れるグループだけ返す。
    """
    payload = _payload(body)
    groups = payload.get("FinancialEventGroupList") or []
    out: List[Dict[str, Any]] = []
    if not isinstance(groups, list):
        return out
    for g in groups:
        if not isinstance(g, dict):
            continue
        deposit_date = _parse_deposit_date(g.get("FundTransferDate"))
        if not deposit_date:
            continue
        status = str(g.get("FundTransferStatus") or "").strip().upper()
        # Failed は除外。Processing / Succeeded / 空は金額があれば採用
        if status in {"FAILED", "FAILURE"}:
            continue
        amount_node = g.get("OriginalTotal") or g.get("ConvertedTotal") or {}
        if isinstance(amount_node, dict):
            amount = _to_int_money(amount_node.get("CurrencyAmount"))
        else:
            amount = _to_int_money(amount_node)
        if amount is None or amount <= 0:
            continue
        settlement_id = str(g.get("FinancialEventGroupId") or "").strip()
        out.append(
            {
                "deposit_date": deposit_date,
                "amount_yen": int(amount),
                "settlement_id": settlement_id,
                "source_file": "sp-api:financialEventGroups",
                "fund_transfer_status": status or "",
            }
        )
    return out


def fetch_deposits_via_sp_api(
    client: Any = None,
    *,
    days: int = 90,
    should_cancel: Optional[Callable[[], bool]] = None,
    on_progress: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    SP-API から実振込を取得する。

    Returns:
        deposits, errors, finances_available, canceled
    """
    errors: List[str] = []
    deposits: List[Dict[str, Any]] = []
    finances_available = False
    canceled = False
    cli = client or build_sp_api_client()
    started = started_after_iso(days=days)
    if on_progress:
        on_progress(f"Finances financialEventGroups を取得中…（{days}日前〜）")

    next_token: Optional[str] = None
    pages = 0
    try:
        while True:
            if should_cancel and should_cancel():
                canceled = True
                break
            pages += 1
            if pages > 50:
                errors.append("ページ上限（50）に達したため打ち切りました。")
                break
            body = cli.list_financial_event_groups(
                started_after=None if next_token else started,
                next_token=next_token,
                max_results_per_page=100,
            )
            finances_available = True
            chunk = parse_financial_event_groups_to_deposits(body)
            deposits.extend(chunk)
            payload = _payload(body)
            next_token = str(payload.get("NextToken") or "").strip() or None
            if on_progress:
                on_progress(
                    f"取得ページ {pages}: 振込候補 +{len(chunk)}（累計 {len(deposits)}）"
                )
            if not next_token:
                break
            time.sleep(0.3)
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        if "403" in msg or "Unauthorized" in msg or "Access to requested resource is denied" in msg:
            errors.append(
                "Finances API が未許可です。"
                "Seller Central のアプリに「財務と会計（Finance and Accounting）」ロールを追加してください。"
            )
        else:
            errors.append(f"Finances: {exc}")

    # 同一 settlement_id は1件に（後勝ち）
    by_key: Dict[str, Dict[str, Any]] = {}
    for row in deposits:
        sid = str(row.get("settlement_id") or "")
        key = sid or f"{row.get('deposit_date')}:{row.get('amount_yen')}"
        by_key[key] = row
    merged = list(by_key.values())
    merged.sort(key=lambda r: (str(r.get("deposit_date") or ""), str(r.get("settlement_id") or "")))

    return {
        "deposits": merged,
        "errors": errors,
        "finances_available": finances_available,
        "canceled": canceled,
        "pages": pages,
    }
