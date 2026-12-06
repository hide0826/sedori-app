# -*- coding: utf-8 -*-
"""確定済み商品画像の JAN / ASIN を画像DBへ先に書き、次のスキャンでバーコードを読ませない。"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PRODUCT_DIR_NAME = "商品画像"


def _digits(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _normalize_asin(value: Any) -> str:
    s = str(value or "").strip().upper()
    if not s:
        return ""
    lower = s.lower()
    if lower.startswith("asin:"):
        s = s[5:]
    return "".join(c for c in s if c.isalnum())


def _product_files(
    folder: Path,
    *,
    confirmed_only: bool,
) -> List[Tuple[Path, str, str]]:
    """(path, jan, asin) のリスト。jan / asin のどちらかがあれば含める。"""
    route_json = Path(folder) / "route.json"
    if not route_json.is_file():
        return []
    try:
        doc = json.loads(route_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(doc, dict):
        return []
    found: List[Tuple[Path, str, str]] = []
    product_dir = Path(folder) / PRODUCT_DIR_NAME

    def take(items: Any) -> None:
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if confirmed_only and not item.get("confirmed"):
                continue
            jan = _digits(item.get("jan"))
            asin = _normalize_asin(item.get("asin"))
            name = str(item.get("file") or "").strip()
            if not name:
                continue
            if not jan.isdigit() and not asin:
                continue
            found.append((product_dir / name, jan if jan.isdigit() else "", asin))

    take(doc.get("product_files"))
    for store in doc.get("stores") or []:
        if isinstance(store, dict):
            take(store.get("product_files"))
    return found


def confirmed_product_files(folder: Path) -> List[Tuple[Path, str, str]]:
    return _product_files(folder, confirmed_only=True)


def linked_product_files(folder: Path) -> List[Tuple[Path, str, str]]:
    """JAN または ASIN が付いている商品画像。撮影終了前も含む。"""
    return _product_files(folder, confirmed_only=False)


def route_folder_for_image_dir(directory: str | Path) -> Optional[Path]:
    """画像フォルダから、スマホ撮影の route.json がある箱を探す。"""
    path = Path(directory)
    if (path / "route.json").is_file():
        return path
    if path.name == PRODUCT_DIR_NAME and (path.parent / "route.json").is_file():
        return path.parent
    return None


def seed_product_jan(path: Path, jan: str, *, db: Any = None, asin: str = "") -> bool:
    """1枚を画像DBへ書く。スキャンはこの JAN/ASIN を使い、バーコードを読み直さない。"""
    jan_s = _digits(jan)
    asin_s = _normalize_asin(asin)
    image = Path(path)
    if (not jan_s.isdigit() and not asin_s) or not image.is_file():
        return False
    own = db is None
    if own:
        from database.image_db import ImageDatabase

        db = ImageDatabase()
    try:
        last_error: Optional[BaseException] = None
        payload: Dict[str, Any] = {
            "file_path": str(image),
            "jan": jan_s if jan_s.isdigit() else None,
            "asin": asin_s or None,
            "rotation": 0,
        }
        for _attempt in range(6):
            try:
                db.upsert(payload)
                return True
            except sqlite3.OperationalError as exc:
                last_error = exc
                time.sleep(0.4)
        if last_error is not None:
            raise last_error
        return False
    finally:
        if own:
            db.close()


def seed_product_asin(path: Path, asin: str, *, db: Any = None) -> bool:
    """ASINのみの写真を画像DBへ書く。"""
    return seed_product_jan(path, "", db=db, asin=asin)


def _seed_pairs(pairs: List[Tuple[Path, str, str]], *, db: Any = None) -> int:
    if not pairs:
        return 0
    own = db is None
    if own:
        from database.image_db import ImageDatabase

        db = ImageDatabase()
    count = 0
    try:
        for path, jan, asin in pairs:
            if seed_product_jan(path, jan, db=db, asin=asin):
                count += 1
    finally:
        if own:
            db.close()
    return count


def seed_confirmed_jans(folder: Path, *, db: Any = None) -> int:
    return _seed_pairs(confirmed_product_files(folder), db=db)


def seed_linked_jans(folder: Path, *, db: Any = None) -> int:
    """撮影済みで JAN または ASIN がある画像を、撮影終了前でも画像DBへ書く。"""
    return _seed_pairs(linked_product_files(folder), db=db)


def _iter_route_product_file_dicts(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    lists: List[Any] = [doc.get("product_files") or []]
    for store in doc.get("stores") or []:
        if isinstance(store, dict):
            lists.append(store.get("product_files") or [])
    for files in lists:
        for item in files or []:
            if isinstance(item, dict):
                rows.append(item)
    return rows


def resolve_sku_from_route_box(
    image_dir: str | Path,
    *,
    filenames: Optional[List[str]] = None,
    jan: str = "",
    asin: str = "",
) -> str:
    """
    いま開いている箱の route.json だけから SKU を決める。

    他箱・過去の同じ ASIN 仕入は見ない（古いASINリストを混ぜない）。
    優先順:
      1. 画像ファイル名が product_files[].file と一致 → その sku
      2. この箱内で JAN / ASIN に紐づく sku が一意 → その sku
    """
    route_folder = route_folder_for_image_dir(image_dir)
    if route_folder is None:
        return ""
    route_json = route_folder / "route.json"
    if not route_json.is_file():
        return ""
    try:
        doc = json.loads(route_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    if not isinstance(doc, dict):
        return ""

    want_names = {
        Path(str(name or "")).name.strip().lower()
        for name in (filenames or [])
        if str(name or "").strip()
    }
    jan_digits = _digits(jan)
    asin_norm = _normalize_asin(asin)

    file_skus: List[str] = []
    jan_skus: set[str] = set()
    asin_skus: set[str] = set()
    for item in _iter_route_product_file_dicts(doc):
        sku = str(item.get("sku") or item.get("SKU") or "").strip()
        if not sku:
            continue
        file_name = Path(str(item.get("file") or "")).name.strip()
        if want_names and file_name.lower() in want_names:
            file_skus.append(sku)
        item_jan = _digits(item.get("jan") or item.get("JAN") or "")
        item_asin = _normalize_asin(item.get("asin") or item.get("ASIN") or "")
        if jan_digits and item_jan and item_jan == jan_digits:
            jan_skus.add(sku)
        if asin_norm and item_asin and item_asin == asin_norm:
            asin_skus.add(sku)

    if file_skus:
        # 同一グループ内で複数SKUになったら最多を採用
        counts: Dict[str, int] = {}
        for sku in file_skus:
            counts[sku] = counts.get(sku, 0) + 1
        return max(counts.items(), key=lambda kv: kv[1])[0]
    if len(jan_skus) == 1:
        return next(iter(jan_skus))
    if len(asin_skus) == 1:
        return next(iter(asin_skus))
    return ""


def consume_one_scan_request(
    image_widget: Any = None,
    *,
    pending_path: Optional[Path] = None,
    db: Any = None,
) -> Optional[Dict[str, Any]]:
    """依頼が1件あれば JAN/ASIN を種まきし、画像管理が来ていればスキャンする。"""
    from route_web.scan_requests import peek_scans, remove_scan

    rows = peek_scans(pending_path)
    if not rows:
        return None
    item = rows[0]
    folder = Path(str(item.get("folder") or ""))
    result: Dict[str, Any] = {
        "web_id": item.get("web_id"),
        "folder": str(folder),
        "seeded": 0,
        "scanned": False,
        "error": "",
    }
    try:
        result["seeded"] = seed_linked_jans(folder, db=db)
        product_dir = folder / PRODUCT_DIR_NAME
        if image_widget is not None and product_dir.is_dir() and hasattr(image_widget, "set_directory"):
            image_widget.set_directory(str(product_dir), scan=True)
            result["scanned"] = True
        elif image_widget is None:
            result["error"] = "画像管理がまだ開いていません"
            return result
    except Exception as exc:
        result["error"] = str(exc)
    result_path = folder / "scan_result.json"
    try:
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    remove_scan(str(folder), path=pending_path)
    return result
