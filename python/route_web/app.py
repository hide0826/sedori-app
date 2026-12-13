# -*- coding: utf-8 -*-
"""ルート時刻入力 FastAPI（:8792）。Phase 1〜1.5 / 2 / 5。巡回と商品撮影は別画面。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
import logging
import sys
import threading

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from route_web import ROUTE_WEB_PORT

_log = logging.getLogger(__name__)
from route_web.date_rename import RouteDateRenameError, change_route_date, parse_route_date
from route_web.csv_inbox import (
    append_csv_file,
    inbox_dir,
    list_inbox_files,
    list_route_csv_files,
    move_from_inbox,
    save_csv_upload,
)
from route_web.product_images import (
    product_dir,
    resolve_sku_for_product_upload,
    save_product_upload,
    append_product_file,
    append_route_product_file,
    confirm_product_group,
    confirm_route_product_group,
    confirmed_product_groups,
    discard_product_group,
    list_no_image_products,
    mark_no_image,
    clear_no_image,
    route_file_code,
)
from route_web.quick_photos import list_recent as list_quick_photos, save_quick_upload
from route_web.prepare import load_prep_status, prepare_route_folder
from route_web.purchase_photo_sync import sync_route_product_photos_to_purchase
from route_web.route_purchases import (
    list_route_purchases,
    list_use_images_products,
    lookup_photo_jan,
    lookup_photo_model,
    nearby_route_products,
)
from route_web.scan_requests import enqueue_scan
from route_web.receipts import (
    append_receipt_file,
    append_warranty_file,
    find_store,
    receipt_dir,
    save_receipt_upload,
    save_warranty_upload,
)
from route_web.registry import (
    list_route_summaries,
    load_route_json,
    resolve_folder,
    save_route_json,
)
from route_web.schema import stamp_updated
from route_web.store_notes_sync import (
    enrich_store_coords_from_master,
    enrich_store_notes_from_master,
    sync_changed_store_notes_to_master,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
PAGE_PATH = STATIC_DIR / "route.html"
PHOTOS_PATH = STATIC_DIR / "route_photos.html"
PHOTOS_DONE_PATH = STATIC_DIR / "route_photos_done.html"
QUICK_PHOTOS_PATH = STATIC_DIR / "quick_photos.html"
INDEX_PATH = STATIC_DIR / "index.html"
ICON_PATH = STATIC_DIR / "icon.png"
MANIFEST_PATH = STATIC_DIR / "manifest.webmanifest"
# C:\HIRIO\repo\sedori-app.github\python\route_web → 4つ上が C:\HIRIO
_HIRIO_ROOT = Path(__file__).resolve().parents[4]
TWS_BATTERY_DIR = _HIRIO_ROOT / "tws-battery-check"

app = FastAPI(title="HIRIO Route Web", version="0.3.0")
_prepare_guard = threading.Lock()
_prepare_running: set[str] = set()

# メルカリ出品スナップショット（撮影リストのサムネ用）
_HIT_SNAPSHOTS = _HIRIO_ROOT / "shared" / "hit_snapshots"
try:
    _HIT_SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    app.mount(
        "/hit-media",
        StaticFiles(directory=str(_HIT_SNAPSHOTS)),
        name="hit-media",
    )
except OSError as _hit_media_exc:  # noqa: BLE001
    _log.warning("hit-media mount skipped: %s", _hit_media_exc)


class InboxMoveBody(BaseModel):
    filename: str


class ConfirmBody(BaseModel):
    sku: str = ""
    jan: str = ""
    asin: str = ""


def _page_html(web_id: str) -> str:
    if not PAGE_PATH.is_file():
        raise HTTPException(status_code=500, detail="route.html missing")
    html = PAGE_PATH.read_text(encoding="utf-8")
    return html.replace("__WEB_ID__", web_id)


def _index_html() -> str:
    if not INDEX_PATH.is_file():
        raise HTTPException(status_code=500, detail="index.html missing")
    return INDEX_PATH.read_text(encoding="utf-8")


def _require_doc(web_id: str) -> Dict[str, Any]:
    doc = load_route_json(web_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"route not found: {web_id}")
    return doc


def _require_folder(web_id: str) -> Path:
    folder = resolve_folder(web_id)
    if folder is None:
        raise HTTPException(status_code=404, detail="folder missing")
    return folder


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "route_web", "version": "0.3.0"}


@app.get("/icon.png")
@app.get("/apple-touch-icon.png")
@app.get("/apple-touch-icon-precomposed.png")
@app.get("/favicon.ico")
def route_icon() -> FileResponse:
    if not ICON_PATH.is_file():
        raise HTTPException(status_code=404, detail="icon missing")
    return FileResponse(ICON_PATH, media_type="image/png")


@app.get("/manifest.webmanifest")
def route_manifest() -> FileResponse:
    if not MANIFEST_PATH.is_file():
        raise HTTPException(status_code=404, detail="manifest missing")
    return FileResponse(MANIFEST_PATH, media_type="application/manifest+json")


@app.get("/", response_class=HTMLResponse)
def index_page() -> HTMLResponse:
    """固定URL。スマホはこのページだけブックマークすればよい。"""
    return HTMLResponse(_index_html())


@app.get("/quick-photos", response_class=HTMLResponse)
def quick_photos_page() -> HTMLResponse:
    """ルート紐付けなし。とりあえず中古写真を残す画面。"""
    if not QUICK_PHOTOS_PATH.is_file():
        raise HTTPException(status_code=500, detail="quick_photos.html missing")
    return HTMLResponse(QUICK_PHOTOS_PATH.read_text(encoding="utf-8"))


@app.get("/api/quick-photos")
def api_quick_photos_list() -> JSONResponse:
    try:
        items = list_quick_photos()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"list error: {exc}") from exc
    return JSONResponse({"items": items, "root": r"D:\せどり総合\中古画像一時"})


@app.post("/api/quick-photos")
async def api_quick_photos_upload(
    file: UploadFile = File(...),
    note: str = Form(""),
) -> JSONResponse:
    raw = await file.read()
    try:
        saved = save_quick_upload(raw, original_name=file.filename or "", note=note or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"save error: {exc}") from exc
    return JSONResponse({"ok": True, **saved})


@app.get("/api/routes")
def api_routes() -> JSONResponse:
    # ネット仕入れリスト上の箱を自動登録（スマホ一覧に出す）
    try:
        from route_web.online_sync import sync_online_boxes_into_registry

        sync_online_boxes_into_registry()
    except Exception as exc:
        # 一覧取得自体は落とさない
        print(f"[route_web] online sync skipped: {exc}")
    try:
        return JSONResponse({"routes": list_route_summaries()})
    except Exception as exc:
        return JSONResponse(
            {"routes": [], "error": str(exc)},
            status_code=500,
        )


@app.get("/api/csv-inbox")
def api_csv_inbox() -> JSONResponse:
    try:
        path = str(inbox_dir())
        files = list_inbox_files()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"inbox error: {exc}") from exc
    return JSONResponse({"inbox_path": path, "files": files})


@app.get("/route/{web_id}/photos/done", response_class=HTMLResponse)
def route_photos_done_page(web_id: str) -> HTMLResponse:
    _require_doc(web_id)
    if not PHOTOS_DONE_PATH.is_file():
        raise HTTPException(status_code=500, detail="route_photos_done.html missing")
    html = PHOTOS_DONE_PATH.read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__WEB_ID__", web_id))


@app.get("/route/{web_id}/photos", response_class=HTMLResponse)
def route_photos_page(web_id: str) -> HTMLResponse:
    _require_doc(web_id)
    if not PHOTOS_PATH.is_file():
        raise HTTPException(status_code=500, detail="route_photos.html missing")
    html = PHOTOS_PATH.read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__WEB_ID__", web_id))


@app.get("/route/{web_id}", response_class=HTMLResponse)
def route_page(web_id: str):
    doc = _require_doc(web_id)
    kind = str(doc.get("box_kind") or "").strip().lower()
    code = str(doc.get("route_code") or "").strip().upper()
    if kind == "online" or code == "NET":
        return RedirectResponse(url=f"/route/{web_id}/photos", status_code=302)
    return HTMLResponse(_page_html(web_id))


@app.get("/api/route/{web_id}")
def get_route(web_id: str) -> JSONResponse:
    doc = enrich_store_notes_from_master(_require_doc(web_id))
    doc = enrich_store_coords_from_master(doc)
    return JSONResponse(doc)


@app.put("/api/route/{web_id}")
def put_route(web_id: str, body: Dict[str, Any]) -> JSONResponse:
    existing = _require_doc(web_id)
    folder = _require_folder(web_id)
    body = dict(body)
    incoming_date = str(body.get("route_date") or "").strip()
    if incoming_date:
        try:
            new_iso = parse_route_date(incoming_date)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        old_raw = str(existing.get("route_date") or "").strip()
        old_iso = ""
        if old_raw:
            try:
                old_iso = parse_route_date(old_raw)
            except ValueError:
                old_iso = ""
        if old_iso and new_iso != old_iso:
            try:
                body = change_route_date(folder, body, old_iso, new_iso)
            except RouteDateRenameError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        body["route_date"] = new_iso
    body["web_id"] = web_id
    if not body.get("folder_path"):
        body["folder_path"] = existing.get("folder_path") or str(folder)
    body["schema_version"] = existing.get("schema_version") or 1
    body = stamp_updated(body)
    try:
        sync_changed_store_notes_to_master(existing, body)
    except Exception as exc:
        print(f"店舗マスタ備考同期エラー: {exc}")
    save_route_json(web_id, body)
    return JSONResponse(body)


@app.get("/api/route/{web_id}/csv")
def get_route_csv(web_id: str) -> JSONResponse:
    folder = _require_folder(web_id)
    return JSONResponse({"files": list_route_csv_files(folder)})


@app.post("/api/route/{web_id}/csv/from-inbox")
def move_csv_from_inbox(web_id: str, body: InboxMoveBody) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    name = Path(body.filename or "").name
    if not name:
        raise HTTPException(status_code=400, detail="filename required")
    try:
        saved = move_from_inbox(folder, name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"move failed: {exc}") from exc
    doc = append_csv_file(doc, saved)
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    return JSONResponse(
        {
            "ok": True,
            "filename": saved,
            "csv_files": doc.get("csv_files") or [],
            "route": doc,
            "inbox": list_inbox_files(),
            "route_csv": list_route_csv_files(folder),
        }
    )


@app.post("/api/route/{web_id}/csv")
async def upload_csv(web_id: str, file: UploadFile = File(...)) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    try:
        saved = save_csv_upload(folder, raw, original_name=file.filename or "")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"save failed: {exc}") from exc
    doc = append_csv_file(doc, saved)
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    return JSONResponse(
        {
            "ok": True,
            "filename": saved,
            "csv_files": doc.get("csv_files") or [],
            "route": doc,
            "route_csv": list_route_csv_files(folder),
        }
    )


@app.post("/api/route/{web_id}/stores/{store_code}/receipts")
async def upload_receipt(
    web_id: str,
    store_code: str,
    file: UploadFile = File(...),
) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    if find_store(doc, store_code) is None:
        raise HTTPException(status_code=404, detail=f"store not found: {store_code}")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    try:
        filename = save_receipt_upload(
            folder,
            str(doc.get("route_date") or ""),
            store_code,
            raw,
            original_name=file.filename or "",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"save failed: {exc}") from exc

    try:
        doc = append_receipt_file(doc, store_code, filename)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    return JSONResponse(
        {
            "ok": True,
            "filename": filename,
            "store_code": store_code,
            "receipt_files": find_store(doc, store_code).get("receipt_files") or [],
            "route": doc,
        }
    )


@app.get("/api/route/{web_id}/receipts/{filename}")
def get_receipt_file(web_id: str, filename: str):
    folder = _require_folder(web_id)
    name = Path(filename).name
    path = receipt_dir(folder) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="file not found")
    return FileResponse(path)


@app.post("/api/route/{web_id}/stores/{store_code}/warranties")
async def upload_warranty(
    web_id: str,
    store_code: str,
    file: UploadFile = File(...),
) -> JSONResponse:
    """保証書画像。保存先はレシート画像/、ファイル名に war- を付ける。"""
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    if find_store(doc, store_code) is None:
        raise HTTPException(status_code=404, detail=f"store not found: {store_code}")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    try:
        filename = save_warranty_upload(
            folder,
            str(doc.get("route_date") or ""),
            store_code,
            raw,
            original_name=file.filename or "",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"save failed: {exc}") from exc

    try:
        doc = append_warranty_file(doc, store_code, filename)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    return JSONResponse(
        {
            "ok": True,
            "filename": filename,
            "store_code": store_code,
            "warranty_files": find_store(doc, store_code).get("warranty_files") or [],
            "route": doc,
        }
    )


@app.post("/api/route/{web_id}/stores/{store_code}/products")
async def upload_product(
    web_id: str,
    store_code: str,
    file: UploadFile = File(...),
    jan: Optional[str] = Form(None),
    asin: Optional[str] = Form(None),
    sku: Optional[str] = Form(None),
) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    if find_store(doc, store_code) is None:
        raise HTTPException(status_code=404, detail=f"store not found: {store_code}")

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    route_date = str(doc.get("route_date") or "")
    sku_resolved = resolve_sku_for_product_upload(
        doc,
        sku=sku or "",
        jan=jan or "",
        asin=asin or "",
        route_date=route_date,
    )
    try:
        filename = save_product_upload(
            folder,
            route_date,
            store_code,
            raw,
            original_name=file.filename or "",
            sku=sku_resolved,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"save failed: {exc}") from exc

    try:
        doc = append_product_file(
            doc,
            store_code,
            filename,
            jan=jan or "",
            asin=asin or "",
            sku=sku_resolved,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    st = find_store(doc, store_code)
    return JSONResponse(
        {
            "ok": True,
            "filename": filename,
            "store_code": store_code,
            "sku": sku_resolved,
            "jan": (jan or "").strip(),
            "asin": (asin or "").strip(),
            "product_files": (st or {}).get("product_files") or [],
            "route": doc,
        }
    )


def _seed_saved_jan(folder: Path, filename: str, jan: str, asin: str = "") -> bool:
    """保存した写真の JAN / ASIN を画像DBへ書く。失敗しても写真自体は残す。"""
    if not str(jan or "").strip() and not str(asin or "").strip():
        return False
    try:
        from route_web.desktop_bridge import ensure_desktop_importable

        ensure_desktop_importable()
        from services.route_product_seed import seed_product_jan

        return bool(
            seed_product_jan(
                product_dir(folder) / filename,
                jan or "",
                asin=asin or "",
            )
        )
    except Exception:
        return False


@app.post("/api/route/{web_id}/products")
async def upload_route_product(
    web_id: str,
    file: UploadFile = File(...),
    jan: Optional[str] = Form(None),
    asin: Optional[str] = Form(None),
    sku: Optional[str] = Form(None),
) -> JSONResponse:
    """商品写真をルート単位で保存する。店舗は選ばない。"""
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    code = route_file_code(doc)
    route_date = str(doc.get("route_date") or "")
    sku_resolved = resolve_sku_for_product_upload(
        doc,
        sku=sku or "",
        jan=jan or "",
        asin=asin or "",
        route_date=route_date,
    )
    try:
        filename = save_product_upload(
            folder,
            route_date,
            code,
            raw,
            original_name=file.filename or "",
            sku=sku_resolved,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"save failed: {exc}") from exc
    doc = append_route_product_file(
        doc,
        filename,
        jan=jan or "",
        asin=asin or "",
        sku=sku_resolved,
    )
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    seeded = _seed_saved_jan(folder, filename, jan or "", asin or "")
    return JSONResponse(
        {
            "ok": True,
            "filename": filename,
            "sku": sku_resolved,
            "jan": (jan or "").strip(),
            "asin": (asin or "").strip(),
            "image_db": seeded,
            "route_code": str(doc.get("route_code") or ""),
            "route_name": str(doc.get("route_name") or ""),
            "product_files": doc.get("product_files") or [],
        }
    )


@app.get("/api/route/{web_id}/products/done")
def get_done_products(web_id: str) -> JSONResponse:
    doc = _require_doc(web_id)
    groups = confirmed_product_groups(doc)
    by_sku: Dict[str, Dict[str, Any]] = {}
    by_jan: Dict[str, Dict[str, Any]] = {}
    by_asin: Dict[str, Dict[str, Any]] = {}
    try:
        for row in list_route_purchases(doc):
            sku = str(row.get("sku") or "").strip()
            jan = str(row.get("jan") or "")
            asin = str(row.get("asin") or "")
            if sku and sku not in by_sku:
                by_sku[sku] = row
            if jan and jan not in by_jan:
                by_jan[jan] = row
            if asin and asin not in by_asin:
                by_asin[asin] = row
    except Exception:
        by_sku = {}
        by_jan = {}
        by_asin = {}
    done = []
    seen = set()

    def _append_done(
        sku: str,
        jan: str,
        asin: str,
        files: list,
        no_image: bool,
        *,
        use_purchase_images: bool = False,
        product_name: str = "",
        condition: str = "",
    ) -> None:
        key = ""
        if sku:
            key = "sku:" + sku
        elif jan:
            key = "jan:" + jan
        elif asin:
            key = "asin:" + asin
        if not key or key in seen:
            return
        seen.add(key)
        row = by_sku.get(sku) or by_jan.get(jan) or by_asin.get(asin) or {}
        done.append(
            {
                "sku": sku or row.get("sku") or "",
                "jan": jan or row.get("jan") or "",
                "asin": asin or row.get("asin") or "",
                "files": files,
                "no_image": no_image,
                "use_purchase_images": use_purchase_images,
                "product_name": product_name or row.get("product_name") or "",
                "condition": condition or row.get("condition") or "",
                "route_name": str(doc.get("route_name") or ""),
                "route_date": str(doc.get("route_date") or ""),
            }
        )

    no_image_keys = set()
    for item in list_no_image_products(doc):
        sku = item.get("sku") or ""
        jan = item.get("jan") or ""
        asin = item.get("asin") or ""
        if sku:
            no_image_keys.add("sku:" + sku)
        elif jan:
            no_image_keys.add("jan:" + jan)
        elif asin:
            no_image_keys.add("asin:" + asin)
    for group in groups:
        sku = group.get("sku") or ""
        jan = group.get("jan") or ""
        asin = group.get("asin") or ""
        if sku:
            key = "sku:" + sku
        elif jan:
            key = "jan:" + jan
        else:
            key = "asin:" + asin if asin else ""
        _append_done(sku, jan, asin, group["files"], key in no_image_keys)
    for item in list_no_image_products(doc):
        _append_done(
            item.get("sku") or "",
            item.get("jan") or "",
            item.get("asin") or "",
            [],
            True,
        )
    try:
        use_image_rows = list_use_images_products(doc)
    except Exception as exc:  # noqa: BLE001
        _log.warning("use_images 撮影済み判定に失敗: %s", exc)
        use_image_rows = []
    for item in use_image_rows:
        _append_done(
            item.get("sku") or "",
            item.get("jan") or "",
            item.get("asin") or "",
            [],
            False,
            use_purchase_images=True,
            product_name=str(item.get("product_name") or ""),
            condition=str(item.get("condition") or ""),
        )
    return JSONResponse({"done": done})


@app.post("/api/route/{web_id}/products/reopen")
def reopen_route_products(web_id: str, body: ConfirmBody) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    discarded = False
    try:
        doc = discard_product_group(
            doc,
            folder,
            jan=body.jan or "",
            asin=body.asin or "",
            sku=body.sku or "",
        )
        discarded = True
    except ValueError:
        discarded = False
    try:
        doc, cleared = clear_no_image(
            doc,
            jan=body.jan or "",
            asin=body.asin or "",
            sku=body.sku or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not discarded and not cleared:
        raise HTTPException(status_code=400, detail="reshoot target not found")
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    return JSONResponse({"ok": True})


@app.post("/api/route/{web_id}/products/no-image")
def mark_route_product_no_image(web_id: str, body: ConfirmBody) -> JSONResponse:
    """写真を撮らず、画像不要として撮影済みへ移す。"""
    doc = _require_doc(web_id)
    try:
        doc = mark_no_image(
            doc,
            jan=body.jan or "",
            asin=body.asin or "",
            sku=body.sku or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    return JSONResponse({"ok": True})


@app.post("/api/route/{web_id}/products/confirm")
def confirm_route_products(web_id: str, body: ConfirmBody) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    try:
        doc = confirm_route_product_group(
            doc,
            jan=body.jan or "",
            asin=body.asin or "",
            sku=body.sku or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    purchase_sync: Dict[str, Any] = {}
    try:
        purchase_sync = sync_route_product_photos_to_purchase(
            folder,
            doc,
            sku=body.sku or "",
            jan=body.jan or "",
            asin=body.asin or "",
        )
    except Exception as exc:  # noqa: BLE001
        _log.warning("撮影終了→購入一覧への中古画像同期に失敗: %s", exc)
        purchase_sync = {"ok": False, "reason": str(exc)}
    return JSONResponse(
        {"ok": True, "route": doc, "purchase_sync": purchase_sync}
    )


@app.get("/api/route/{web_id}/products/{filename}")
def get_product_file(web_id: str, filename: str):
    folder = _require_folder(web_id)
    name = Path(filename).name
    path = product_dir(folder) / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="file not found")
    return FileResponse(path)


def _run_prepare(web_id: str, folder: Path) -> None:
    try:
        prepare_route_folder(folder)
    finally:
        with _prepare_guard:
            _prepare_running.discard(web_id)


@app.post("/api/route/{web_id}/prepare")
def start_prepare(web_id: str) -> JSONResponse:
    folder = _require_folder(web_id)
    with _prepare_guard:
        if web_id in _prepare_running:
            return JSONResponse({"status": "running", "prep": load_prep_status(folder)})
        _prepare_running.add(web_id)
    threading.Thread(target=_run_prepare, args=(web_id, folder), daemon=True).start()
    return JSONResponse({"status": "started", "prep": load_prep_status(folder)})


@app.get("/api/route/{web_id}/prepare")
def get_prepare(web_id: str) -> JSONResponse:
    folder = _require_folder(web_id)
    status = load_prep_status(folder)
    with _prepare_guard:
        if web_id in _prepare_running and status.get("status") != "running":
            status = dict(status)
            status["status"] = "running"
    return JSONResponse(status)


def _ensure_shared_on_path() -> Path:
    """C:\\HIRIO\\shared を import 可能にする。"""
    shared = Path(__file__).resolve().parents[4] / "shared"
    path = str(shared)
    if path not in sys.path:
        sys.path.insert(0, path)
    return shared


def _enrich_purchase_images(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    撮影リスト用のサムネを付ける。

    1. メルカリ出品の1枚目（hit_snapshots / CDN）
    2. 無ければ Amazon SP-API メイン画像（キャッシュ優先）
    """
    if not rows:
        return rows
    enriched = rows
    try:
        _ensure_shared_on_path()
        from listing_thumb_enrich import enrich_rows_with_listing_thumbs

        enriched = enrich_rows_with_listing_thumbs(enriched)
    except Exception as exc:  # noqa: BLE001
        _log.warning("メルカリサムネ付与に失敗: %s", exc)
    try:
        _ensure_shared_on_path()
        from asin_image_cache import enrich_rows_with_main_images

        return enrich_rows_with_main_images(enriched, max_fetch=40)
    except Exception as exc:  # noqa: BLE001
        _log.warning("Amazon 画像付与に失敗: %s", exc)
        return enriched


def _enrich_nearby_images(groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for group in groups or []:
        if not isinstance(group, dict):
            continue
        item = dict(group)
        purchases = item.get("purchases") or []
        if isinstance(purchases, list) and purchases:
            item["purchases"] = _enrich_purchase_images(
                [row for row in purchases if isinstance(row, dict)]
            )
        out.append(item)
    return out


@app.get("/api/route/{web_id}/purchases")
def get_route_purchases(web_id: str) -> JSONResponse:
    doc = _require_doc(web_id)
    rows = _enrich_purchase_images(list_route_purchases(doc))
    kind = str(doc.get("box_kind") or "").strip().lower()
    is_online = kind == "online" or str(doc.get("route_code") or "").strip().upper() == "NET"
    nearby = [] if rows or is_online else _enrich_nearby_images(nearby_route_products(doc))
    if rows:
        message = ""
    elif is_online:
        message = "先にネット仕入タブで「スマホ商品撮影」を押し、候補を書き出してください"
    elif nearby:
        message = "このルートの仕入はまだDBにありません。日付の近いルートの商品です"
    else:
        message = "先に仕入管理で箱を保存してください"
    return JSONResponse(
        {
            "purchases": rows,
            "nearby_routes": nearby,
            "empty": not rows and not nearby,
            "message": message,
        }
    )


@app.get("/vendor/html5-qrcode.min.js")
def vendor_html5_qrcode() -> FileResponse:
    path = STATIC_DIR / "vendor" / "html5-qrcode.min.js"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="html5-qrcode missing")
    return FileResponse(path, media_type="application/javascript")


@app.get("/api/management-id/{management_id}")
def api_management_id_lookup(management_id: str) -> JSONResponse:
    """箱ラベルの管理IDから購入台帳を引き、商品撮影の突合キーを返す。"""
    try:
        _ensure_shared_on_path()
        from hit_snapshot import (
            find_purchase_by_management_id,
            parse_management_id_from_scan,
            purchase_amazon_sku,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"shared import failed: {exc}") from exc

    mid = parse_management_id_from_scan(management_id)
    if not mid:
        raise HTTPException(status_code=400, detail="invalid management_id")
    row = find_purchase_by_management_id(mid)
    if row is None:
        raise HTTPException(status_code=404, detail="not found")
    return JSONResponse(
        {
            "ok": True,
            "management_id": mid,
            "token": str(row.get("token") or ""),
            "title": str(row.get("title") or ""),
            "asin": str(row.get("asin") or "").strip().upper(),
            "sku": purchase_amazon_sku(row),
            "product_temp_sku": str(row.get("product_temp_sku") or "").strip(),
        }
    )


@app.post("/api/route/{web_id}/barcode")
async def read_route_barcode(
    web_id: str,
    file: UploadFile = File(...),
    jan: Optional[str] = Form(None),
) -> JSONResponse:
    doc = _require_doc(web_id)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")
    from route_web.barcode_read import decode_jan_bytes

    decoded = decode_jan_bytes(raw)
    looked = lookup_photo_jan(doc, (jan or "").strip() or decoded)
    candidates = looked.get("candidates") or []
    if isinstance(candidates, list):
        candidates = _enrich_purchase_images(
            [row for row in candidates if isinstance(row, dict)]
        )
    nearby = looked.get("nearby_routes") or []
    if isinstance(nearby, list):
        nearby = _enrich_nearby_images(nearby)
    return JSONResponse(
        {
            "jan": looked.get("jan") or "",
            "level": looked.get("level") or "none",
            "candidates": candidates,
            "nearby_routes": nearby,
            "message": looked.get("message") or "",
        }
    )


@app.post("/api/route/{web_id}/model-ocr")
async def read_route_model_ocr(
    web_id: str,
    file: UploadFile = File(...),
) -> JSONResponse:
    """箱・本体の型番を OCR し、商品タイトルに型番が載っている候補を返す。"""
    doc = _require_doc(web_id)
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty file")

    from route_web.model_ocr import extract_model_from_image

    mime = (file.content_type or "image/jpeg").strip() or "image/jpeg"
    ocr = extract_model_from_image(raw, mime_type=mime)
    model = (ocr.model_raw or "").strip()
    jan = (ocr.jan or "").strip()

    looked: Dict[str, Any] = {
        "model": model,
        "level": "none",
        "candidates": [],
        "nearby_routes": [],
        "message": ocr.error or "型番を読み取れませんでした",
    }
    if model:
        looked = lookup_photo_model(doc, model)
    elif jan:
        # 型番が取れなくても JAN が読めたらバーコード照合に回す
        jan_looked = lookup_photo_jan(doc, jan)
        looked = {
            "model": "",
            "level": jan_looked.get("level") or "none",
            "candidates": jan_looked.get("candidates") or [],
            "nearby_routes": jan_looked.get("nearby_routes") or [],
            "message": jan_looked.get("message") or "",
        }
    elif not ocr.ok:
        looked["message"] = ocr.error or looked["message"]

    # 型番候補が空で JAN があるときは JAN 候補を足す
    if model and jan and not (looked.get("candidates") or []):
        jan_looked = lookup_photo_jan(doc, jan)
        if jan_looked.get("candidates"):
            looked = {
                "model": model,
                "level": jan_looked.get("level") or "none",
                "candidates": jan_looked.get("candidates") or [],
                "nearby_routes": jan_looked.get("nearby_routes") or [],
                "message": (
                    f"型番「{model}」はタイトルに見つからず、"
                    f"写真の JAN で候補を出しました"
                ),
            }

    candidates = looked.get("candidates") or []
    if isinstance(candidates, list):
        candidates = _enrich_purchase_images(
            [row for row in candidates if isinstance(row, dict)]
        )
    nearby = looked.get("nearby_routes") or []
    if isinstance(nearby, list):
        nearby = _enrich_nearby_images(nearby)

    return JSONResponse(
        {
            "ok": bool(ocr.ok or candidates),
            "model": looked.get("model") or model,
            "model_norm": ocr.model_norm or "",
            "jan": jan,
            "confidence": ocr.confidence,
            "evidence": ocr.evidence or "",
            "ocr_text": ocr.ocr_text or "",
            "elapsed_ms": ocr.elapsed_ms,
            "level": looked.get("level") or "none",
            "candidates": candidates,
            "nearby_routes": nearby,
            "message": looked.get("message") or "",
            "error": "" if (ocr.ok or candidates) else (ocr.error or ""),
        }
    )


@app.post("/api/route/{web_id}/stores/{store_code}/products/confirm")
def confirm_products(web_id: str, store_code: str, body: ConfirmBody) -> JSONResponse:
    doc = _require_doc(web_id)
    folder = _require_folder(web_id)
    try:
        doc = confirm_product_group(
            doc,
            store_code,
            jan=body.jan or "",
            asin=body.asin or "",
            sku=body.sku or "",
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    doc = stamp_updated(doc)
    save_route_json(web_id, doc)
    purchase_sync: Dict[str, Any] = {}
    try:
        purchase_sync = sync_route_product_photos_to_purchase(
            folder,
            doc,
            sku=body.sku or "",
            jan=body.jan or "",
            asin=body.asin or "",
        )
    except Exception as exc:  # noqa: BLE001
        _log.warning("店舗撮影終了→購入一覧への中古画像同期に失敗: %s", exc)
        purchase_sync = {"ok": False, "reason": str(exc)}
    return JSONResponse(
        {"ok": True, "route": doc, "purchase_sync": purchase_sync}
    )


@app.post("/api/route/{web_id}/products/scan-request")
def request_product_scan(web_id: str) -> JSONResponse:
    folder = _require_folder(web_id)
    item = enqueue_scan(web_id, folder)
    return JSONResponse({"ok": True, "request": item})


# TWSバッテリー検品 API（SQLite: C:\HIRIO\tws-battery-check\data\inspections.db）
if TWS_BATTERY_DIR.is_dir():
    import sys

    tws_path = str(TWS_BATTERY_DIR)
    if tws_path not in sys.path:
        sys.path.insert(0, tws_path)
    try:
        from tws_api import router as tws_battery_router  # type: ignore

        app.include_router(tws_battery_router)
    except Exception as exc:
        print(f"[route_web] tws-battery API not loaded: {exc}")


# TWSバッテリー検品 PWA（既存 Tailscale https の /tws/ で配信）
if TWS_BATTERY_DIR.is_dir():
    app.mount(
        "/tws",
        StaticFiles(directory=str(TWS_BATTERY_DIR), html=True),
        name="tws_battery_check",
    )


def create_app() -> FastAPI:
    return app


def _bind_route_socket():
    """IPv4 と IPv6 の両方で 8792 を待つ。

    houseserver という名前は IPv6 が先に返ることがある。
    uvicorn にホスト名だけ渡すと、Windows では IPv6 だけになり IPv4 が届かない。
    """
    import socket

    sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("::", ROUTE_WEB_PORT))
    except OSError:
        sock.close()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", ROUTE_WEB_PORT))
    sock.set_inheritable(True)
    return sock


def main() -> None:
    from uvicorn import Config, Server

    sock = _bind_route_socket()
    config = Config(
        "route_web.app:app",
        host="::",
        port=ROUTE_WEB_PORT,
        reload=False,
    )
    config.load_app()
    server = Server(config=config)
    server.run(sockets=[sock])


if __name__ == "__main__":
    main()
