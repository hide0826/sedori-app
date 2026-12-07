#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
アマサーチCSV取込 × Discord購入一覧の突合。

- 同じ ASIN・日付差 ±3日以内の未登録購入から出品URLを埋める
- 画像を使用する=ON なら採用画像をネット仕入箱の商品画像へ保存
- URLを埋めた購入は Amazon登録済みにする
"""
from __future__ import annotations

import json
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

DATE_MATCH_DAYS = 3
CSV_DIR_NAME = "仕入CSV"
ONLINE_ROUTE_CODE = "NET"

_ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")


@dataclass
class MatchResult:
    url_filled: int = 0
    images_saved: int = 0
    image_files: int = 0
    registered: int = 0
    skipped_no_match: int = 0
    errors: List[str] = field(default_factory=list)

    def summary_lines(self) -> List[str]:
        lines = [
            f"出品URL自動入力: {self.url_filled}件",
            f"画像保存: {self.images_saved}件（ファイル {self.image_files}枚）",
            f"Amazon登録済み: {self.registered}件",
        ]
        if self.skipped_no_match:
            lines.append(f"照合なし: {self.skipped_no_match}件")
        if self.errors:
            lines.append("注意: " + " / ".join(self.errors[:5]))
            if len(self.errors) > 5:
                lines.append(f"…他 {len(self.errors) - 5}件")
        return lines


def _ensure_shared_on_path() -> Optional[Path]:
    here = Path(__file__).resolve()
    candidates: List[Path] = []
    for parent in here.parents:
        candidates.append(parent / "shared")
        if parent.name.upper() == "HIRIO":
            candidates.append(parent / "shared")
    candidates.extend([Path(r"C:\HIRIO\shared"), Path(r"D:\HIRIO\shared")])
    for shared in candidates:
        if shared.is_dir() and (shared / "hit_snapshot.py").is_file():
            text = str(shared)
            if text not in sys.path:
                sys.path.insert(0, text)
            return shared
    return None


def _ensure_route_web_importable() -> None:
    desktop_dir = Path(__file__).resolve().parents[1]
    python_dir = desktop_dir.parent
    for path in (str(python_dir), str(desktop_dir)):
        if path not in sys.path:
            sys.path.insert(0, path)


def normalize_asin(value: Any) -> str:
    text = str(value or "").strip().upper()
    text = re.sub(r"[^A-Z0-9]", "", text)
    if _ASIN_RE.match(text):
        return text
    return text[:16] if text else ""


def parse_inventory_date(value: Any) -> Optional[date]:
    """仕入れ日セルから日付だけ取る。"""
    if value is None or (isinstance(value, float) and value != value):  # NaN
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text or text.lower() in ("nan", "none", "nat"):
        return None
    # 2026/10/15 22:53 / 2026-10-15T22:53:00+09:00
    digits = re.findall(r"\d+", text)
    if len(digits) >= 3 and len(digits[0]) == 4:
        try:
            y, m, d = int(digits[0]), int(digits[1]), int(digits[2])
            return date(y, m, d)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(text.replace("/", "-")[:19]).date()
    except ValueError:
        return None


def parse_purchase_date(value: Any) -> Optional[date]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
        return dt.date()
    except ValueError:
        return parse_inventory_date(text)


def resolve_box_from_csv_path(csv_path: Optional[str]) -> Optional[Path]:
    """…/箱/仕入CSV/file.csv → 箱。"""
    if not csv_path:
        return None
    path = Path(csv_path)
    parent = path.parent
    if parent.name == CSV_DIR_NAME and parent.parent.is_dir():
        return parent.parent
    # 箱直下の CSV
    if (parent / "商品画像").is_dir() or (parent / "route.json").is_file():
        return parent
    return None


def resolve_target_box(
    csv_paths: Optional[Sequence[str]] = None,
) -> Optional[Path]:
    for raw in csv_paths or []:
        box = resolve_box_from_csv_path(raw)
        if box is not None and box.is_dir():
            return box
    try:
        from utils.settings_helper import get_online_purchase_last_box
    except ImportError:
        try:
            from desktop.utils.settings_helper import get_online_purchase_last_box  # type: ignore
        except ImportError:
            get_online_purchase_last_box = None  # type: ignore
    if get_online_purchase_last_box is not None:
        last = (get_online_purchase_last_box() or "").strip()
        if last and Path(last).is_dir():
            return Path(last)
    return None


def _cell(row: Any, *keys: str) -> str:
    for key in keys:
        try:
            if hasattr(row, "get"):
                value = row.get(key)
            else:
                value = row[key] if key in row else None
        except Exception:
            continue
        if value is None:
            continue
        text = str(value).strip()
        if text and text.lower() not in ("nan", "none"):
            return text
    return ""


def _load_purchases() -> List[Dict[str, Any]]:
    shared = _ensure_shared_on_path()
    if shared is None:
        return []
    from hit_snapshot import list_purchases

    return list_purchases(limit=0)


def _is_registered_row(row: Dict[str, Any]) -> bool:
    """SKU 付きの本登録のみ。仮の amazon_registered_at だけでは登録済みにしない。"""
    try:
        from hit_snapshot import is_amazon_registered

        return bool(is_amazon_registered(row))
    except Exception:  # noqa: BLE001
        if not bool(str(row.get("amazon_registered_at") or "").strip()):
            return False
        sku = str(row.get("amazon_registered_sku") or row.get("sku") or row.get("SKU") or "").strip()
        return bool(sku and sku != "未実装")


def _pick_purchase(
    asin: str,
    inv_date: Optional[date],
    purchases: Sequence[Dict[str, Any]],
    used_tokens: Set[str],
) -> Optional[Dict[str, Any]]:
    best: Optional[Tuple[int, int, str, Dict[str, Any]]] = None
    for row in purchases:
        token = str(row.get("token") or "").strip()
        if not token or token in used_tokens:
            continue
        # Amazon登録済みでも、CSV再取込で同じURLを再度埋めるため候補に含める
        row_asin = normalize_asin(row.get("asin"))
        if not row_asin or row_asin != asin:
            continue
        url = str(row.get("url") or "").strip()
        if not url:
            continue
        pur_date = parse_purchase_date(row.get("at"))
        if inv_date is None or pur_date is None:
            # 日付が片方無いときは候補にしない（誤爆防止）
            continue
        delta = abs((inv_date - pur_date).days)
        if delta > DATE_MATCH_DAYS:
            continue
        at = str(row.get("at") or "")
        # 差が小さいほど良い。同差なら未登録を優先、さらに新しい at を優先
        registered_rank = 1 if _is_registered_row(row) else 0
        if best is None:
            best = (delta, registered_rank, at, row)
            continue
        b_delta, b_reg, b_at, _ = best
        if (
            delta < b_delta
            or (delta == b_delta and registered_rank < b_reg)
            or (delta == b_delta and registered_rank == b_reg and at > b_at)
        ):
            best = (delta, registered_rank, at, row)
    return best[3] if best else None


def _route_meta(box: Path) -> Tuple[str, str]:
    """(route_date ISO, route_code)"""
    route_date = ""
    route_code = ONLINE_ROUTE_CODE
    path = box / "route.json"
    if path.is_file():
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                route_date = str(doc.get("route_date") or "").strip()
                code = str(doc.get("route_code") or "").strip()
                if code:
                    route_code = code
        except (OSError, json.JSONDecodeError):
            pass
    if not route_date:
        # 箱名末尾 YYYYMMDD
        digits = "".join(ch for ch in box.name if ch.isdigit())
        if len(digits) >= 8:
            ymd = digits[-8:]
            route_date = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
        else:
            route_date = date.today().isoformat()
    return route_date, route_code


def _copy_selected_images(
    *,
    token: str,
    purchase: Dict[str, Any],
    box: Path,
    asin: str,
    jan: str = "",
    sku: str = "",
    force: bool = False,
) -> int:
    """
    採用画像を箱の商品画像へ保存。保存枚数を返す。

    force=True のとき（SKU生成後の同期など）は「画像を使用する」OFFでも
    台帳の image_paths があればコピーする（スタンバイ中古撮影用）。
    """
    _ensure_shared_on_path()
    from hit_studio import enrich_purchase_with_studio
    from hit_snapshot import product_temp_sku_of, snapshots_dir

    enriched = enrich_purchase_with_studio(purchase)
    if not enriched.get("use_images") and not force:
        return 0
    rels = list(enriched.get("effective_image_paths") or [])
    if not rels and force:
        # 撮影画像があれば最優先。無ければ元画像
        force_paths = list(purchase.get("captured_image_paths") or []) or list(
            purchase.get("image_paths") or []
        )
        rels = [
            str(p).replace("\\", "/").strip().lstrip("/")
            for p in force_paths
            if str(p or "").strip()
        ]
    if not rels:
        return 0

    _ensure_route_web_importable()
    from route_web.product_images import (
        append_route_product_file,
        is_tmp_sku,
        remap_product_files_sku,
        save_product_upload,
    )
    from route_web.registry import route_json_path
    from route_web.schema import stamp_updated

    snap_root = snapshots_dir()
    route_date, route_code = _route_meta(box)
    saved = 0
    sku_for_file = str(sku or "").strip()
    temp_sku = product_temp_sku_of(purchase)
    if not sku_for_file or sku_for_file == "未実装":
        # 台帳の仮SKUがあればそれを使う（箱未定で撮影した紐付けキー）
        if temp_sku:
            sku_for_file = temp_sku
        else:
            ymd = "".join(ch for ch in str(route_date or "") if ch.isdigit())[:8] or "00000000"
            asin_tail = "".join(ch for ch in str(asin or "X").upper() if ch.isalnum())[-4:] or "X"
            token_tail = "".join(ch for ch in str(token or "X").upper() if ch.isalnum())[-4:] or "X"
            sku_for_file = f"TMP-{ymd}-{asin_tail}-{token_tail}"

    try:
        route_path = route_json_path(box)
    except Exception:
        route_path = box / "route.json"

    doc: Dict[str, Any] = {}
    if route_path.is_file():
        try:
            raw = json.loads(route_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                doc = raw
        except (OSError, json.JSONDecodeError):
            doc = {}

    # 本SKUがあるとき、箱内の仮SKUファイルを先に付け替え（二重コピー防止）
    real_sku = str(sku or "").strip()
    remapped = 0
    if (
        temp_sku
        and real_sku
        and real_sku != "未実装"
        and temp_sku != real_sku
        and is_tmp_sku(temp_sku)
        and not is_tmp_sku(real_sku)
    ):
        try:
            doc, remapped = remap_product_files_sku(box, doc, temp_sku, real_sku)
            if remapped:
                logger.info(
                    "仮SKU→本SKU付け替え: %s → %s (%d)",
                    temp_sku,
                    real_sku,
                    remapped,
                )
                sku_for_file = real_sku
        except Exception as exc:  # noqa: BLE001
            logger.warning("仮SKU付け替え失敗: %s", exc)

    # 付け替えで箱に載った分があれば、スナップからの再コピーはしない
    if remapped <= 0:
        for rel in rels:
            text = str(rel or "").replace("\\", "/").strip().lstrip("/")
            if not text:
                continue
            src = snap_root / text
            if not src.is_file():
                alt = snap_root / Path(text).name
                if alt.is_file():
                    src = alt
                else:
                    logger.warning("採用画像が無い: token=%s path=%s", token, text)
                    continue
            try:
                raw_bytes = src.read_bytes()
                filename = save_product_upload(
                    box,
                    route_date,
                    route_code,
                    raw_bytes,
                    original_name=src.name,
                    sku=sku_for_file,
                )
                doc = append_route_product_file(
                    doc,
                    filename,
                    jan=jan,
                    asin=asin,
                    sku=sku_for_file,
                )
                saved += 1
            except Exception as exc:  # noqa: BLE001
                logger.exception("画像保存失敗 token=%s: %s", token, exc)
                continue

    total = saved + remapped
    if total and doc:
        try:
            doc = stamp_updated(doc)
            route_path.parent.mkdir(parents=True, exist_ok=True)
            route_path.write_text(
                json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("route.json 更新失敗: %s", exc)
    return total


def sync_purchase_product_photos_to_box(
    *,
    purchase: Dict[str, Any],
    box: Path,
    asin: str = "",
    jan: str = "",
    sku: str = "",
) -> int:
    """
    スタンバイ／購入一覧で撮った中古写真をネット仕入箱へ同期する。

    本SKUがあればその名で保存（仮SKUから付け替え）。箱が無いときは呼ぶ側で箱を作る。
    """
    if not isinstance(purchase, dict) or box is None:
        return 0
    token = str(purchase.get("token") or "").strip()
    if not token:
        return 0
    asin_txt = str(asin or purchase.get("asin") or "").strip().upper()
    return _copy_selected_images(
        token=token,
        purchase=purchase,
        box=Path(box),
        asin=asin_txt,
        jan=str(jan or "").strip(),
        sku=str(sku or "").strip(),
        force=True,
    )


def sync_inventory_rows_product_photos(
    rows: Sequence[Dict[str, Any]],
    *,
    base_dir: Optional[Path] = None,
) -> Tuple[int, int]:
    """
    ネット仕入行（SKU付き）から購入台帳の中古写真を日付箱へ同期する。

    Returns:
        (同期した行数, 保存したファイル枚数)
    """
    _ensure_shared_on_path()
    from hit_snapshot import find_purchase_for_inventory_row

    try:
        from services.online_box import (
            resolve_default_online_root,
            resolve_or_create_online_box_for_ymd,
        )
    except ImportError:
        from desktop.services.online_box import (  # type: ignore
            resolve_default_online_root,
            resolve_or_create_online_box_for_ymd,
        )

    root = Path(base_dir) if base_dir else resolve_default_online_root()
    if root is None:
        return 0, 0

    rows_ok = 0
    files_ok = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        sku = str(row.get("SKU") or row.get("sku") or "").strip()
        if not sku or sku == "未実装":
            continue
        purchase = find_purchase_for_inventory_row(row)
        if purchase is None:
            continue
        paths = purchase.get("image_paths") or []
        if not paths:
            continue
        ymd = "".join(ch for ch in str(row.get("仕入れ日") or "") if ch.isdigit())[:8]
        if len(ymd) != 8:
            ymd = datetime.now().strftime("%Y%m%d")
        try:
            created = resolve_or_create_online_box_for_ymd(
                root, ymd, label="フリマ", register_web=False
            )
            box = Path(created.box_dir)
        except Exception as exc:  # noqa: BLE001
            logger.warning("箱の解決に失敗 ymd=%s: %s", ymd, exc)
            continue
        n = sync_purchase_product_photos_to_box(
            purchase=purchase,
            box=box,
            asin=str(row.get("ASIN") or ""),
            jan=str(row.get("JAN") or ""),
            sku=sku,
        )
        if n > 0:
            rows_ok += 1
            files_ok += n
    return rows_ok, files_ok


@dataclass
class ListingRegisterResult:
    """出品CSV生成時の購入一覧SKU登録結果。"""

    registered: int = 0
    already: int = 0
    skipped_no_sku: int = 0
    skipped_no_match: int = 0
    errors: List[str] = field(default_factory=list)

    def summary_lines(self) -> List[str]:
        lines = [
            f"購入一覧へSKU反映: {self.registered}件",
        ]
        if self.already:
            lines.append(f"既に登録済み: {self.already}件")
        if self.skipped_no_sku:
            lines.append(f"SKU無しでスキップ: {self.skipped_no_sku}件")
        if self.skipped_no_match:
            lines.append(f"購入一覧と未突合: {self.skipped_no_match}件")
        if self.errors:
            lines.append("注意: " + " / ".join(self.errors[:5]))
            if len(self.errors) > 5:
                lines.append(f"…他 {len(self.errors) - 5}件")
        return lines


def register_purchases_from_listing_rows(
    rows: Sequence[Any],
) -> ListingRegisterResult:
    """
    出品CSVに出した行（SKU付き）を購入一覧へ Amazon登録済みとして反映する。

    仕入データ／ネット仕入どちらも対象。出品URLの有無は問わない。
    ASIN＋仕入れ日±3日で購入台帳と突合し、実SKUがある行だけ mark する。
    """
    result = ListingRegisterResult()
    if not rows:
        return result

    shared = _ensure_shared_on_path()
    if shared is None:
        result.errors.append("shared フォルダが見つかりません")
        return result

    from hit_snapshot import mark_amazon_registered

    try:
        purchases = _load_purchases()
    except Exception as exc:  # noqa: BLE001
        result.errors.append(f"購入一覧の読込失敗: {exc}")
        return result

    used_tokens: Set[str] = set()
    for row in rows:
        sku_txt = _cell(row, "SKU", "sku")
        if not sku_txt or sku_txt == "未実装":
            result.skipped_no_sku += 1
            continue
        asin = normalize_asin(_cell(row, "ASIN", "asin"))
        if not asin:
            result.skipped_no_match += 1
            continue
        inv_raw = None
        try:
            if hasattr(row, "get"):
                inv_raw = row.get("仕入れ日")
                if inv_raw is None:
                    inv_raw = row.get("inventory_date")
            elif "仕入れ日" in row:
                inv_raw = row["仕入れ日"]
        except Exception:
            inv_raw = None
        inv_date = parse_inventory_date(inv_raw)
        purchase = _pick_purchase(asin, inv_date, purchases, used_tokens)
        if purchase is None:
            result.skipped_no_match += 1
            continue
        token = str(purchase.get("token") or "").strip()
        if not token:
            result.skipped_no_match += 1
            continue
        used_tokens.add(token)
        inv_date_txt = inv_date.isoformat() if inv_date else ""
        try:
            status, _ = mark_amazon_registered(
                token,
                asin=asin,
                inventory_date=inv_date_txt,
                sku=sku_txt,
            )
            if status == "ok":
                result.registered += 1
            elif status == "already":
                result.already += 1
            elif status == "no_sku":
                result.skipped_no_sku += 1
            else:
                result.errors.append(f"登録済み更新失敗:{token[:8]}… ({status})")
        except Exception as exc:  # noqa: BLE001
            logger.exception("出品CSV後のAmazon登録失敗 token=%s", token)
            result.errors.append(f"登録済み:{token[:8]}… {exc}")
    return result


def apply_hit_purchase_match(
    inventory_data: Any,
    *,
    csv_paths: Optional[Sequence[str]] = None,
    row_indices: Optional[Sequence[int]] = None,
) -> MatchResult:
    """
    ネット仕入 DataFrame に購入一覧を突合して副作用（URL埋め・画像・登録済み）を行う。

    inventory_data は pandas.DataFrame（呼び出し側の self.inventory_data）。
    row_indices が無いときは全行を対象（出品URLが空の行のみ更新）。
    """
    result = MatchResult()
    if inventory_data is None or len(inventory_data) == 0:
        return result

    shared = _ensure_shared_on_path()
    if shared is None:
        result.errors.append("shared フォルダが見つかりません")
        return result

    from hit_snapshot import mark_amazon_registered

    try:
        purchases = _load_purchases()
    except Exception as exc:  # noqa: BLE001
        result.errors.append(f"購入一覧の読込失敗: {exc}")
        return result

    box = resolve_target_box(csv_paths)
    if box is None:
        logger.info("ネット仕入箱が未確定（画像保存はスキップ、URL埋めは続行）")

    indices: List[int]
    if row_indices is not None:
        indices = [int(i) for i in row_indices]
    else:
        indices = list(inventory_data.index)

    used_tokens: Set[str] = set()
    if "出品URL" not in inventory_data.columns:
        inventory_data["出品URL"] = ""
    if "コンディション説明" not in inventory_data.columns:
        inventory_data["コンディション説明"] = ""

    for idx in indices:
        try:
            row = inventory_data.loc[idx]
        except Exception:
            continue
        existing_url = _cell(row, "出品URL", "listing_url")
        if existing_url:
            continue
        asin = normalize_asin(_cell(row, "ASIN", "asin"))
        if not asin:
            continue
        inv_date = parse_inventory_date(row.get("仕入れ日") if hasattr(row, "get") else row["仕入れ日"] if "仕入れ日" in row else None)
        purchase = _pick_purchase(asin, inv_date, purchases, used_tokens)
        if purchase is None:
            result.skipped_no_match += 1
            continue

        token = str(purchase.get("token") or "").strip()
        url = str(purchase.get("url") or "").strip()
        if not token or not url:
            result.skipped_no_match += 1
            continue

        inventory_data.at[idx, "出品URL"] = url
        note = str(purchase.get("condition_note") or "").strip()
        existing_note = _cell(row, "コンディション説明", "condition_note", "conditionNote")
        if note and not existing_note:
            inventory_data.at[idx, "コンディション説明"] = note
        result.url_filled += 1
        used_tokens.add(token)
        already_registered = _is_registered_row(purchase)

        # 登録済みの再取込では画像の二重保存を避け、URL埋めだけ行う
        if box is not None and not already_registered:
            try:
                n = _copy_selected_images(
                    token=token,
                    purchase=purchase,
                    box=box,
                    asin=asin,
                    jan=_cell(row, "JAN", "jan"),
                    sku=_cell(row, "SKU", "sku"),
                )
                if n > 0:
                    result.images_saved += 1
                    result.image_files += n
            except Exception as exc:  # noqa: BLE001
                logger.exception("画像コピー失敗 token=%s", token)
                result.errors.append(f"画像:{token[:8]}… {exc}")

        inv_date_txt = inv_date.isoformat() if inv_date else ""
        sku_txt = _cell(row, "SKU", "sku")
        try:
            status, _ = mark_amazon_registered(
                token,
                asin=asin,
                inventory_date=inv_date_txt,
                sku=sku_txt,
            )
            if status in ("ok", "already"):
                result.registered += 1
            elif status == "no_sku":
                # 未着などで SKU 未採番 → 登録済みにしない（エラー扱いしない）
                pass
            else:
                result.errors.append(f"登録済み更新失敗:{token[:8]}… ({status})")
        except Exception as exc:  # noqa: BLE001
            logger.exception("Amazon登録済み更新失敗 token=%s", token)
            result.errors.append(f"登録済み:{token[:8]}… {exc}")

    return result
