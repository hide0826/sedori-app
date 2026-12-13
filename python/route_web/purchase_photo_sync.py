# -*- coding: utf-8 -*-
"""撮影・巡回の商品写真 ↔ 購入台帳（中古画像）の同期。"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from route_web.product_images import (
    _matches_product,
    _safe_asin,
    _safe_jan,
    _safe_sku,
    product_dir,
)

_log = logging.getLogger(__name__)


def _ensure_shared_importable() -> Path:
    shared = Path(__file__).resolve().parents[4] / "shared"
    path = str(shared)
    import sys

    if path not in sys.path:
        sys.path.insert(0, path)
    return shared


def _file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _existing_snapshot_hashes(token: str, image_paths: List[str]) -> Set[str]:
    """台帳の既存中古画像の内容ハッシュ。二重取込防止用。"""
    _ensure_shared_importable()
    from hit_snapshot import snapshots_dir

    root = snapshots_dir()
    found: Set[str] = set()
    for rel in image_paths:
        text = str(rel or "").replace("\\", "/").strip().lstrip("/")
        if not text:
            continue
        path = root / text
        if not path.is_file():
            continue
        try:
            found.add(_file_sha256(path.read_bytes()))
        except OSError:
            continue
    return found


def _matching_product_filenames(
    doc: Dict[str, Any],
    *,
    sku: str = "",
    jan: str = "",
    asin: str = "",
) -> List[str]:
    """route.json 上で同じ商品に紐づく画像ファイル名（未確定も含む）。"""
    sku_s = _safe_sku(sku)
    jan_s = _safe_jan(jan)
    asin_s = _safe_asin(asin)
    if not (sku_s or jan_s or asin_s):
        return []
    names: List[str] = []
    seen: Set[str] = set()
    lists: List[Any] = [doc.get("product_files") or []]
    for store in doc.get("stores") or []:
        if isinstance(store, dict):
            lists.append(store.get("product_files") or [])
    for items in lists:
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if not _matches_product(item, sku_s, jan_s, asin_s):
                continue
            name = str(item.get("file") or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            names.append(name)
    return names


def _candidate_row_for_product(
    doc: Dict[str, Any],
    *,
    sku: str = "",
    jan: str = "",
    asin: str = "",
) -> Dict[str, Any]:
    """突合用の1行を作る。撮影候補にあれば仕入額・日付も引き継ぐ。"""
    from route_web.route_purchases import list_route_purchases

    sku_s = _safe_sku(sku)
    jan_s = _safe_jan(jan)
    asin_s = _safe_asin(asin)
    route_date = str(doc.get("route_date") or "")
    row: Dict[str, Any] = {
        "sku": sku_s,
        "jan": jan_s,
        "asin": asin_s,
        "route_date": route_date,
        "purchase_date": route_date,
    }
    try:
        candidates = list_route_purchases(doc)
    except Exception:  # noqa: BLE001
        candidates = list(doc.get("photo_candidates") or [])
    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        cand_sku = _safe_sku(str(cand.get("sku") or ""))
        cand_jan = _safe_jan(str(cand.get("jan") or ""))
        cand_asin = _safe_asin(str(cand.get("asin") or ""))
        if sku_s:
            if cand_sku != sku_s:
                continue
        elif jan_s:
            if cand_jan != jan_s:
                continue
        elif asin_s:
            if cand_asin != asin_s:
                continue
        else:
            continue
        merged = dict(cand)
        if sku_s:
            merged["sku"] = sku_s
        if jan_s and not _safe_jan(str(merged.get("jan") or "")):
            merged["jan"] = jan_s
        if asin_s and not _safe_asin(str(merged.get("asin") or "")):
            merged["asin"] = asin_s
        if not merged.get("route_date"):
            merged["route_date"] = route_date
        if not merged.get("purchase_date"):
            merged["purchase_date"] = route_date
        return merged
    return row


def _find_purchase_for_route_product(
    doc: Dict[str, Any],
    *,
    sku: str = "",
    jan: str = "",
    asin: str = "",
) -> Optional[Dict[str, Any]]:
    """撮影候補／SKU／ASIN から購入台帳1件を探す。"""
    _ensure_shared_importable()
    from hit_snapshot import list_purchases
    from listing_thumb_enrich import _build_indexes, find_purchase_for_photo_row

    row = _candidate_row_for_product(doc, sku=sku, jan=jan, asin=asin)
    try:
        purchases = list_purchases(limit=0)
    except Exception as exc:  # noqa: BLE001
        _log.warning("購入台帳の読込に失敗: %s", exc)
        return None
    if not purchases:
        return None
    by_sku, by_asin = _build_indexes(purchases)
    try:
        return find_purchase_for_photo_row(
            row, by_sku=by_sku, by_asin=by_asin, used_tokens=set()
        )
    except Exception as exc:  # noqa: BLE001
        _log.warning("購入突合に失敗: %s", exc)
        return None


def sync_route_product_photos_to_purchase(
    folder: Path,
    doc: Dict[str, Any],
    *,
    sku: str = "",
    jan: str = "",
    asin: str = "",
) -> Dict[str, Any]:
    """
    撮影・巡回で撮った写真を購入一覧の中古画像へ反映し、
    「画像を使用する」を ON にする。

    同じ内容の画像は再取込しない。購入が無い／突合できないときはスキップ。
    """
    result: Dict[str, Any] = {
        "ok": False,
        "token": "",
        "added": 0,
        "skipped": 0,
        "reason": "",
        "paths": [],
    }
    filenames = _matching_product_filenames(doc, sku=sku, jan=jan, asin=asin)
    if not filenames:
        result["reason"] = "no_files"
        return result

    purchase = _find_purchase_for_route_product(doc, sku=sku, jan=jan, asin=asin)
    if not purchase:
        result["reason"] = "no_purchase"
        return result

    token = str(purchase.get("token") or "").strip()
    if not token:
        result["reason"] = "no_token"
        return result
    result["token"] = token

    _ensure_shared_importable()
    from hit_snapshot import append_purchase_image, product_temp_sku_of, update_purchase_image_paths
    from hit_studio import enqueue_studio, load_image_selection, save_image_selection

    existing_paths = [
        str(p).replace("\\", "/").strip().lstrip("/")
        for p in (purchase.get("image_paths") or [])
        if str(p or "").strip()
    ]
    known_hashes = _existing_snapshot_hashes(token, existing_paths)
    dest_dir = product_dir(folder)
    added_paths: List[str] = []

    for name in filenames:
        path = dest_dir / Path(name).name
        if not path.is_file():
            result["skipped"] += 1
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            result["skipped"] += 1
            continue
        if len(raw) < 200:
            result["skipped"] += 1
            continue
        digest = _file_sha256(raw)
        if digest in known_hashes:
            result["skipped"] += 1
            continue
        status, payload = append_purchase_image(token, raw, content_type="image/jpeg")
        if status != "ok":
            _log.warning(
                "巡回→購入の画像追加失敗 token=%s file=%s status=%s",
                token,
                name,
                status,
            )
            result["skipped"] += 1
            continue
        rel = str(payload.get("path") or "").strip()
        if rel:
            added_paths.append(rel)
            existing_paths = list(payload.get("image_paths") or existing_paths)
            known_hashes.add(digest)
            result["added"] += 1

    # 仮SKUが無く、巡回側に SKU があれば台帳へ載せる
    route_sku = _safe_sku(sku)
    if route_sku and not product_temp_sku_of(purchase):
        try:
            update_purchase_image_paths(
                token,
                existing_paths,
                product_temp_sku=route_sku,
            )
        except Exception as exc:  # noqa: BLE001
            _log.warning("仮SKU反映に失敗 token=%s: %s", token, exc)

    selection = load_image_selection(token, originals=existing_paths)
    selected_original = list(selection.get("selected_original") or [])
    for rel in added_paths:
        if rel and rel not in selected_original:
            selected_original.append(rel)
    # 新規が無くても、巡回で撮影終了したなら使用チェックを ON
    if not selected_original and existing_paths:
        # 今回追加が無く、未選択なら全元画像を採用候補にしない
        # （メルカリ元画像だけの誤採用を避ける）。追加分だけ選ぶ。
        pass
    if added_paths:
        try:
            save_image_selection(
                token,
                use_images=True,
                selected_original=selected_original,
                selected_studio=list(selection.get("selected_studio") or []),
                originals=existing_paths,
            )
        except Exception as exc:  # noqa: BLE001
            _log.warning("画像選択の保存に失敗 token=%s: %s", token, exc)
            result["reason"] = f"selection_failed:{exc}"
            return result
        try:
            enqueue_studio(token, force=True, reason="route_photo_sync")
        except Exception:  # noqa: BLE001
            _log.exception("studio キュー投入に失敗 token=%s", token)
    elif existing_paths and bool(selection.get("use_images")):
        # 既に購入側で使用中 → 追加なしでも成功扱い
        result["ok"] = True
        result["reason"] = "already_in_use"
        result["paths"] = selected_original
        return result
    elif existing_paths and not added_paths and result["skipped"] > 0:
        # 内容同一の再同期。チェックだけ ON（選択済みがあれば維持、無ければ追加済み相当のパスを維持）
        if selected_original:
            try:
                save_image_selection(
                    token,
                    use_images=True,
                    selected_original=selected_original,
                    selected_studio=list(selection.get("selected_studio") or []),
                    originals=existing_paths,
                )
            except Exception as exc:  # noqa: BLE001
                _log.warning("再同期時の選択保存失敗 token=%s: %s", token, exc)
        result["ok"] = True
        result["reason"] = "already_synced"
        result["paths"] = selected_original
        return result

    result["ok"] = bool(added_paths) or bool(selection.get("use_images"))
    result["paths"] = added_paths
    if not result["ok"]:
        result["reason"] = result["reason"] or "nothing_added"
    else:
        result["reason"] = "synced"
    _log.info(
        "巡回→購入 中古画像同期: token=%s added=%d skipped=%d",
        token,
        result["added"],
        result["skipped"],
    )
    return result
