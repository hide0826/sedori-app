# -*- coding: utf-8 -*-
"""ネット仕入のメルカリ証憑を、ログイン済みのChromeで撮影して行へ保存する。"""
from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QPushButton

from services.flea_market_evidence_ocr import (
    is_delivery_label_name,
    parse_transaction_ocr_text,
)
from services.flea_market_evidence_service import (
    EVIDENCE_FOLDER_COL,
    EVIDENCE_IMAGE_COLS,
    EVIDENCE_URL_COLS,
    record_fields_from_save,
    save_evidence_bundle,
    save_slot_images,
    upload_saved_images_to_gcs,
)
from services.mercari_evidence_capture import (
    is_mercari_shops_url,
    normalize_mercari_item_url,
)

logger = logging.getLogger(__name__)

_EXTENSION_DIR = Path(__file__).resolve().parents[2] / "mercari_capture_extension"
# 撮影後の GCS は完了ダイアログを待たせない（裏で上げる）。1枚あたりの上限秒。
_GCS_UPLOAD_TIMEOUT_SEC = 45
# OCR はフル解像度だと極端に遅い／メモリを食うので縮小して読む
_OCR_MAX_EDGE_PX = 1600


def _chrome_executable() -> Optional[str]:
    local = os.environ.get("LOCALAPPDATA", "")
    program = os.environ.get("PROGRAMFILES", "")
    program_x86 = os.environ.get("PROGRAMFILES(X86)", "")
    for base in (program, program_x86, local):
        if not base:
            continue
        path = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
        if path.is_file():
            return str(path)
    return None


class _MercariCaptureThread(QThread):
    login_needed = Signal()
    status = Signal(str)
    done = Signal(object)
    failed = Signal(str)
    need_extension = Signal(str)

    def __init__(self, jobs: List[Dict[str, Any]], evidence_root: str):
        super().__init__()
        self.jobs = jobs
        self.evidence_root = evidence_root
        self._lock = threading.Lock()
        self._control = "wait"
        self._hello = threading.Event()
        self._incoming: List[Dict[str, Any]] = []
        self._token = secrets.token_urlsafe(16)
        self._server: Optional[ThreadingHTTPServer] = None

    def resume_after_login(self) -> None:
        with self._lock:
            self._control = "continue"

    def abort_login(self) -> None:
        with self._lock:
            self._control = "abort"

    def _take_control(self) -> str:
        with self._lock:
            action = self._control
            if action != "wait":
                self._control = "wait"
            return action

    def run(self) -> None:
        chrome = _chrome_executable()
        if not chrome:
            self.failed.emit("Google Chrome が見つかりません。")
            return
        handler = self._make_handler()
        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", 8765), handler)
        except OSError as exc:
            self.failed.emit(f"撮影の待受を開始できませんでした。\n{exc}")
            return
        server_thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        server_thread.start()
        url = "http://127.0.0.1:8765/go"
        try:
            subprocess.Popen([chrome, url])
        except OSError as exc:
            self._shutdown()
            self.failed.emit(f"いまのChromeを開けませんでした。\n{exc}")
            return
        if not self._hello.wait(8):
            self._shutdown()
            self.need_extension.emit(str(_EXTENSION_DIR))
            return
        results = self._collect_results()
        self._shutdown()
        self.done.emit(results)

    def _shutdown(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            try:
                server.shutdown()
            except Exception:
                pass

    def _collect_results(self) -> List[Dict[str, Any]]:
        by_id = {str(index): job for index, job in enumerate(self.jobs)}
        pending = set(by_id)
        results: List[Dict[str, Any]] = []
        # Chrome側の待ち＋転送時間。保存・OCRはループ内で別途進める。
        deadline = time.time() + max(180, 120 * len(self.jobs))
        while pending and time.time() < deadline:
            item = None
            with self._lock:
                if self._incoming:
                    item = self._incoming.pop(0)
            if item is None:
                time.sleep(0.2)
                continue
            status = str(item.get("status") or "")
            if status == "finished":
                break
            if status == "login":
                self.login_needed.emit()
                continue
            job_id = str(item.get("id") or "")
            job = by_id.get(job_id)
            if job is None:
                message = str(item.get("message") or "").strip()
                if status in ("error", "stopped") and message:
                    results.append({
                        "title": "",
                        "error": message,
                        "stopped": status == "stopped",
                    })
                    break
                continue
            pending.discard(job_id)
            title = str(job.get("title") or "")
            self.status.emit(f"情報撮影: {title[:24]}")
            if status == "stopped":
                results.append({**job, "stopped": True, "error": item.get("message") or "中止しました。"})
                break
            if status != "ok":
                results.append({**job, "error": item.get("message") or "撮影に失敗しました。"})
                continue
            self.status.emit("撮影画像を受け取っています…")
            paths = self._write_images(item.get("images") or [])
            skip_tx = bool(
                job.get("skip_transaction") or is_mercari_shops_url(job.get("url"))
            )
            need = 2 if skip_tx else 3
            filled = sum(1 for p in paths if str(p or "").strip())
            if filled < need:
                results.append({
                    **job,
                    "error": f"証憑が{need}枚そろいませんでした（取得{filled}枚）。",
                })
                continue
            self.status.emit("撮影画像を保存しています…")
            fields = self._save_job(
                job,
                paths,
                seller_name_hint=str(item.get("seller_name") or "").strip(),
            )
            results.append({**job, "fields": fields})
            for path in paths:
                if not str(path or "").strip():
                    continue
                try:
                    Path(path).unlink(missing_ok=True)
                except OSError:
                    pass
        if pending and not any(item.get("stopped") for item in results):
            results.append({
                "title": "",
                "error": (
                    "Chromeから撮影結果が届きませんでした。\n"
                    "chrome://extensions で「HIRIO メルカリ撮影」の再読み込みを押してから、もう一度試してください。"
                ),
            })
        return results

    def _write_images(self, images: List[str]) -> List[str]:
        """スロット位置を保つ（空文字は空スロット。SHOPの取引枠など）。"""
        paths: List[str] = []
        for raw in list(images or [])[:3]:
            text = str(raw or "").strip()
            if not text:
                paths.append("")
                continue
            if "," in text and text.startswith("data:"):
                header, text = text.split(",", 1)
                suffix = ".jpg" if "jpeg" in header.lower() or "jpg" in header.lower() else ".png"
            else:
                suffix = ".png"
            try:
                blob = base64.b64decode(text)
            except Exception:
                paths.append("")
                continue
            if not blob:
                paths.append("")
                continue
            if blob.startswith(b"\xff\xd8\xff"):
                suffix = ".jpg"
            elif blob.startswith(b"\x89PNG"):
                suffix = ".png"
            handle, name = tempfile.mkstemp(prefix="hirio_mercari_", suffix=suffix)
            os.close(handle)
            Path(name).write_bytes(blob)
            paths.append(name)
        while len(paths) < 3:
            paths.append("")
        return paths

    def _make_handler(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:
                return

            def _json(self, code: int, payload: Dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> Dict[str, Any]:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    return {}
                return data if isinstance(data, dict) else {}

            def _token_ok(self, token: str) -> bool:
                return token == owner._token

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path == "/go":
                    jobs = [
                        {
                            "id": str(index),
                            "url": job["url"],
                            "skip_transaction": bool(
                                job.get("skip_transaction")
                                or is_mercari_shops_url(job.get("url"))
                            ),
                        }
                        for index, job in enumerate(owner.jobs)
                    ]
                    payload = json.dumps({
                        "baseUrl": "http://127.0.0.1:8765",
                        "token": owner._token,
                        "jobs": jobs,
                    }).replace("<", "\\u003c")
                    html = (
                        "<!doctype html><meta charset='utf-8'><title>HIRIO 情報撮影</title>"
                        "<p id='status'>HIRIOの拡張機能を待っています。</p>"
                        f"<script id='hirio-jobs' type='application/json'>{payload}</script>"
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(html)))
                    self.end_headers()
                    self.wfile.write(html)
                    return
                if parsed.path == "/control":
                    token = parse_qs(parsed.query).get("token", [""])[0]
                    if not self._token_ok(token):
                        self._json(403, {"action": "abort"})
                        return
                    self._json(200, {"action": owner._take_control()})
                    return
                self._json(404, {})

            def do_POST(self) -> None:
                data = self._read_json()
                if not self._token_ok(str(data.get("token") or "")):
                    self._json(403, {"ok": False})
                    return
                path = urlparse(self.path).path
                if path == "/hello":
                    owner._hello.set()
                    self._json(200, {"ok": True})
                    return
                if path == "/result":
                    with owner._lock:
                        owner._incoming.append(data)
                    self._json(200, {"ok": True})
                    return
                self._json(404, {})

        return Handler

    def _save_job(
        self,
        job: Dict[str, Any],
        paths: List[str],
        *,
        seller_name_hint: str = "",
    ) -> Dict[str, str]:
        existing_images = list(job.get("existing_images") or ["", "", ""])
        existing_urls = list(job.get("existing_urls") or ["", "", ""])
        while len(existing_images) < 3:
            existing_images.append("")
        while len(existing_urls) < 3:
            existing_urls.append("")
        # 既に入っているスロットは上書きしない（None = 既存ファイルを維持）
        # SHOPは取引スロットを空のまま残す
        slot_sources: List[Optional[str]] = []
        for i in range(3):
            if _evidence_slot_filled(existing_images[i]):
                slot_sources.append(None)
            else:
                cand = paths[i] if i < len(paths) else None
                text = str(cand or "").strip()
                slot_sources.append(text if text else None)
        try:
            existing_folder = str(job.get("existing_folder") or "").strip()
            # 完了ダイアログを GCS 待ちで止めない。先にローカル保存だけ行う。
            if existing_folder and Path(existing_folder).is_dir():
                local_paths = save_slot_images(Path(existing_folder), slot_sources)
                from services.flea_market_evidence_service import EvidenceSaveResult

                result = EvidenceSaveResult(
                    folder_path=str(Path(existing_folder).resolve()),
                    folder_name=Path(existing_folder).name,
                    local_paths=local_paths,
                    gcs_urls=["", "", ""],
                    gcs_error="",
                )
            else:
                result = save_evidence_bundle(
                    root=self.evidence_root,
                    purchase_datetime=job.get("purchase_datetime"),
                    store_value=job.get("store_value") or "メルカリ",
                    asin=job.get("asin"),
                    slot_sources=slot_sources,
                    flea_markets=None,
                    upload_to_gcs=False,
                )
            # GCS は裏で短時間だけ試し、終わらなければ行のOK時などに任せる
            gcs_urls, gcs_error = _upload_gcs_with_timeout(
                result.folder_name,
                result.local_paths,
            )
            result.gcs_urls = gcs_urls
            result.gcs_error = gcs_error
            fields = record_fields_from_save(result)
            # 行に既にある画像／URLは必ず残す（保存結果で空になっても戻す）
            if existing_folder:
                fields[EVIDENCE_FOLDER_COL] = existing_folder
            for i, col in enumerate(EVIDENCE_IMAGE_COLS):
                if _evidence_slot_filled(existing_images[i]):
                    fields[col] = existing_images[i]
                    if existing_urls[i]:
                        fields[EVIDENCE_URL_COLS[i]] = existing_urls[i]
        except Exception as exc:
            return {"_error": str(exc)}

        # 拡張が DOM から取った出品者名（スクショに映っていなくても可）
        hint = str(seller_name_hint or "").strip()
        if hint and not is_delivery_label_name(hint):
            current_seller = str(job.get("seller_name") or "").strip()
            if not current_seller or is_delivery_label_name(current_seller):
                fields["ユーザー名"] = hint

        # 取引画面を新規に撮ったときだけ OCR（既存スロットは触らない）
        try:
            if (
                not job.get("skip_transaction")
                and not _evidence_slot_filled(existing_images[2])
                and len(paths) >= 3
                and paths[2]
            ):
                self.status.emit("取引画面を読み取っています…")
                text = _ocr_transaction_text_fast(paths[2])
                parsed = parse_transaction_ocr_text(text)
                if parsed.item_id and not str(job.get("transaction_id") or "").strip():
                    fields["取引ID"] = parsed.item_id
                # DOM で取れていなければ OCR を使う
                if parsed.seller_name and not str(fields.get("ユーザー名") or "").strip():
                    current_seller = str(job.get("seller_name") or "").strip()
                    if not current_seller or is_delivery_label_name(current_seller):
                        fields["ユーザー名"] = parsed.seller_name
        except Exception:
            pass
        # 必要枚数がそろったら購入台帳へ証憑OKを同期（未登録のみ）
        merged_images = [
            str(fields.get(col) or existing_images[i] or "").strip()
            for i, col in enumerate(EVIDENCE_IMAGE_COLS)
        ]
        if _evidence_complete(
            merged_images,
            url=job.get("url"),
            skip_transaction=bool(job.get("skip_transaction")),
        ):
            _sync_purchase_evidence_ok(job, fields)
        return fields


def _evidence_required_slots(url: Any = None, *, skip_transaction: bool = False) -> int:
    """必要スロット数。SHOP／skip_transaction なら2、それ以外は3。"""
    if skip_transaction or is_mercari_shops_url(url):
        return 2
    return 3


def _evidence_complete(
    images: Any,
    *,
    url: Any = None,
    skip_transaction: bool = False,
) -> bool:
    """必要枚数がそろっているか（SHOPは先頭2枚）。"""
    paths = list(images or [])
    need = _evidence_required_slots(url, skip_transaction=skip_transaction)
    for i in range(need):
        if i >= len(paths) or not _evidence_slot_filled(paths[i]):
            return False
    return True


def _sync_purchase_evidence_ok(job: Dict[str, Any], fields: Dict[str, str]) -> None:
    """情報撮影成功後、購入台帳の未登録レコードへ証憑OKを付ける。"""
    try:
        shared_candidates = [Path(r"C:\HIRIO\shared"), Path(r"D:\HIRIO\shared")]
        for shared in shared_candidates:
            if shared.is_dir() and (shared / "hit_snapshot.py").is_file():
                import sys

                if str(shared) not in sys.path:
                    sys.path.insert(0, str(shared))
                break
        from hit_snapshot import (
            mark_purchase_evidence_ok,
            mark_purchase_evidence_ok_by_listing_url,
        )

        paths = [str(fields.get(col) or "").strip() for col in EVIDENCE_IMAGE_COLS]
        cleaned = [p for p in paths if p]
        token = str(job.get("purchase_token") or "").strip()
        if not token:
            idx = str(job.get("index") or "")
            if idx.startswith("purchase:"):
                token = idx.split(":", 1)[-1].strip()
        if token:
            mark_purchase_evidence_ok(
                token,
                ok=True,
                image_paths=cleaned,
                source="screenshot",
                via="info_capture",
            )
            return
        mark_purchase_evidence_ok_by_listing_url(
            str(job.get("url") or ""),
            image_paths=cleaned,
            source="screenshot",
            via="info_capture",
        )
    except Exception:
        logger.exception("購入台帳への証憑OK同期に失敗")


def _evidence_slot_filled(path: Any) -> bool:
    """証憑スロットに実ファイルがあるか（ある場合は上書きしない）。"""
    text = str(path or "").strip()
    if not text or text.lower() == "nan":
        return False
    try:
        return Path(text).is_file()
    except OSError:
        return False


def _upload_gcs_with_timeout(
    folder_name: str,
    local_paths: List[str],
    *,
    timeout_sec: float = _GCS_UPLOAD_TIMEOUT_SEC,
) -> tuple:
    """
    GCS アップロードを時間制限付きで行う。
    遅い／ハングしても完了ダイアログを何分も待たせない。
    タイムアウト後も裏のアップロードは続行してよい（daemon）。
    """
    if not any(local_paths):
        return ["", "", ""], ""

    holder: Dict[str, Any] = {
        "urls": ["", "", ""],
        "error": "",
        "done": False,
    }

    def _run() -> None:
        try:
            urls, err = upload_saved_images_to_gcs(
                folder_name, local_paths, upload_fn=None
            )
            holder["urls"] = urls
            holder["error"] = err or ""
        except Exception as exc:
            holder["error"] = str(exc)
            logger.warning("Evidence GCS upload failed: %s", exc)
        finally:
            holder["done"] = True

    worker = threading.Thread(target=_run, name="hirio-evidence-gcs", daemon=True)
    worker.start()
    worker.join(timeout=timeout_sec)
    if not holder["done"]:
        logger.warning(
            "Evidence GCS upload timed out after %ss (folder=%s); continuing in background",
            timeout_sec,
            folder_name,
        )
        return (
            ["", "", ""],
            f"GCSアップロードが{int(timeout_sec)}秒以内に終わりませんでした（裏で継続）",
        )
    return holder["urls"], holder["error"]


def _ocr_transaction_text_fast(image_path: str, *, timeout_sec: float = 60.0) -> str:
    """
    取引画面 OCR。フル解像度のままだと数分かかることがあるため縮小して読む。
    タイムアウトしたら空文字（DOMの出品者名などは別途入る）。
    """
    ocr_path = image_path
    tmp_path: Optional[str] = None
    holder: Dict[str, Any] = {"text": "", "done": False}
    try:
        try:
            from PIL import Image
        except ImportError:
            Image = None  # type: ignore
        if Image is not None:
            with Image.open(image_path) as img:
                width, height = img.size
                longest = max(width, height)
                if longest > _OCR_MAX_EDGE_PX:
                    scale = _OCR_MAX_EDGE_PX / float(longest)
                    try:
                        resample = Image.Resampling.LANCZOS  # type: ignore[attr-defined]
                    except AttributeError:
                        resample = Image.LANCZOS
                    resized = img.resize(
                        (max(1, int(width * scale)), max(1, int(height * scale))),
                        resample,
                    )
                    handle, tmp_path = tempfile.mkstemp(
                        prefix="hirio_ocr_",
                        suffix=".jpg",
                    )
                    os.close(handle)
                    rgb = resized.convert("RGB") if resized.mode != "RGB" else resized
                    rgb.save(tmp_path, format="JPEG", quality=85, optimize=True)
                    ocr_path = tmp_path

        def _run() -> None:
            try:
                from services.ocr_service import OCRService

                # 縮小済みなので前処理オフ（フル解像度前処理が固まりやすい）
                holder["text"] = str(
                    OCRService()
                    .extract_text(ocr_path, use_preprocessing=False)
                    .get("text")
                    or ""
                )
            except Exception as exc:
                logger.warning("Transaction OCR failed: %s", exc)
            finally:
                holder["done"] = True

        worker = threading.Thread(target=_run, name="hirio-evidence-ocr", daemon=True)
        worker.start()
        worker.join(timeout=timeout_sec)
        if not holder["done"]:
            logger.warning("Transaction OCR timed out after %ss", timeout_sec)
            return ""
        return str(holder["text"] or "")
    finally:
        # OCRスレッドがまだ読んでいるときは消さない（タイムアウト時）
        if tmp_path and holder.get("done"):
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except OSError:
                pass


class InventoryMercariCaptureMixin:
    def capture_mercari_listing_evidence(
        self,
        *,
        jobs: Optional[List[Dict[str, Any]]] = None,
        skipped_complete: int = 0,
        busy_button: Optional[QPushButton] = None,
        on_done: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
        on_fail: Optional[Callable[[], None]] = None,
        confirm_message: Optional[str] = None,
        quiet: bool = False,
        all_rows: bool = False,
        ask_confirm: bool = True,
    ) -> None:
        """出品URLがあるメルカリ行を撮影し、証憑列へ保存する。

        jobs を渡すと一覧選択ではなく、そのジョブだけを撮る（行の編集用）。
        all_rows=True のときは表の選択に関係なく、フィルタ後の全行を対象にする。
        ask_confirm=False のときは確認ダイアログを出さない（購入一覧キュー用）。
        """
        def _give_up() -> None:
            if on_fail is None:
                return
            try:
                on_fail()
            except Exception:
                pass

        if getattr(self, "purchase_mode", "store") != "online":
            _give_up()
            return
        if getattr(self, "_mercari_capture_thread", None) is not None and self._mercari_capture_thread.isRunning():
            QMessageBox.information(self, "情報撮影", "いま撮影中です。")
            _give_up()
            return
        if jobs is None:
            data = getattr(self, "filtered_data", None)
            if data is None or len(data) == 0:
                QMessageBox.information(self, "情報撮影", "仕入データがありません。")
                _give_up()
                return
            jobs, skipped_complete = self._mercari_capture_jobs(all_rows=all_rows)
        if not jobs:
            if skipped_complete > 0:
                QMessageBox.information(
                    self,
                    "情報撮影",
                    f"証憑画像がすでに揃っているため、撮影する行がありません。\n"
                    f"（スキップ: {skipped_complete} 件）\n"
                    "空いている枠だけ撮り直したいときは、その枠の画像を削除してから実行してください。",
                )
            else:
                QMessageBox.information(
                    self,
                    "情報撮影",
                    "メルカリの出品URLがある行がありません。\n"
                    "出品URLに https://jp.mercari.com/item/m... を入れてください。\n"
                    "ヤフオクは、まだ撮影できません。",
                )
            _give_up()
            return
        root = self._mercari_evidence_root()
        if not root:
            _give_up()
            return
        if ask_confirm:
            if confirm_message:
                prompt = confirm_message
            else:
                skip_note = (
                    f"\nすでに画像がある枠は上書きしません（証憑そろい済み {skipped_complete} 件はスキップ）。"
                    if skipped_complete
                    else "\nすでに画像がある枠は上書きしません。"
                )
                prompt = (
                    f"メルカリ {len(jobs)} 件を撮影して、各行の証憑に保存します。{skip_note}\n"
                    "いま開いている、ログイン済みのChromeで撮ります。\n"
                    "最初の1回だけ、Chromeに拡張機能を入れる案内が出ます。"
                )
            answer = QMessageBox.question(self, "情報撮影", prompt)
            if answer != QMessageBox.Yes:
                _give_up()
                return
        thread = _MercariCaptureThread(jobs, root)
        thread.login_needed.connect(self._on_mercari_login_needed)
        thread.status.connect(self._on_mercari_capture_status)
        thread.done.connect(self._on_mercari_capture_done)
        thread.failed.connect(self._on_mercari_capture_failed)
        thread.need_extension.connect(self._on_mercari_need_extension)
        self._mercari_capture_thread = thread
        self._info_capture_on_done = on_done
        self._info_capture_on_fail = on_fail
        self._info_capture_quiet = bool(quiet)
        self._info_capture_busy_btn = busy_button
        if busy_button is not None:
            busy_button.setEnabled(False)
        thread.start()

    def build_mercari_capture_job_from_row(
        self,
        *,
        row_label: Any,
        row: Dict[str, Any],
        existing_images: Optional[List[str]] = None,
    ) -> tuple[Optional[Dict[str, Any]], bool]:
        """
        1行分の撮影ジョブを作る。
        戻り値: (job or None, skipped_because_complete)
        """
        url = normalize_mercari_item_url(row.get("出品URL"))
        if not url:
            return None, False
        images = list(existing_images or [])
        while len(images) < 3:
            images.append("")
        images = images[:3]
        if not any(images):
            images = [str(row.get(col) or "").strip() for col in EVIDENCE_IMAGE_COLS]
        urls = [str(row.get(col) or "").strip() for col in EVIDENCE_URL_COLS]
        skip_tx = is_mercari_shops_url(url)
        if _evidence_complete(images, url=url, skip_transaction=skip_tx):
            return None, True
        return {
            "index": row_label,
            "url": url,
            "title": str(row.get("商品名") or ""),
            "asin": str(row.get("ASIN") or ""),
            "purchase_datetime": str(row.get("仕入れ日") or ""),
            "store_value": str(row.get("仕入チャネル") or row.get("仕入先") or "メルカリ"),
            "transaction_id": str(row.get("取引ID") or ""),
            "seller_name": str(row.get("ユーザー名") or ""),
            "existing_images": images,
            "existing_urls": urls,
            "existing_folder": str(row.get(EVIDENCE_FOLDER_COL) or "").strip(),
            "skip_transaction": skip_tx,
        }, False

    def _mercari_capture_jobs(self, *, all_rows: bool = False) -> tuple[List[Dict[str, Any]], int]:
        """
        撮影ジョブ一覧と、証憑そろい済みでスキップした件数を返す。
        SHOPは2枚、個人は3枚。すでに画像があるスロットはジョブに残し、保存時に上書きしない。

        all_rows=False のとき: 行選択があれば選択行のみ。無ければ全行。
        all_rows=True のとき: 選択に関係なくフィルタ後の全行。
        """
        data = self.filtered_data
        table = getattr(self, "data_table", None)
        positions: List[int] = []
        if not all_rows and table is not None and table.selectionModel() is not None:
            positions = sorted({index.row() for index in table.selectionModel().selectedRows()})
        if not positions:
            positions = list(range(len(data)))
        jobs: List[Dict[str, Any]] = []
        skipped_complete = 0
        for pos in positions:
            if pos < 0 or pos >= len(data):
                continue
            row = data.iloc[pos]
            url = normalize_mercari_item_url(row.get("出品URL"))
            if not url:
                continue
            existing_images = [
                str(row.get(col) or "").strip() for col in EVIDENCE_IMAGE_COLS
            ]
            existing_urls = [
                str(row.get(col) or "").strip() for col in EVIDENCE_URL_COLS
            ]
            skip_tx = is_mercari_shops_url(url)
            if _evidence_complete(existing_images, url=url, skip_transaction=skip_tx):
                skipped_complete += 1
                continue
            label = data.index[pos]
            jobs.append({
                "index": label,
                "url": url,
                "title": str(row.get("商品名") or ""),
                "asin": str(row.get("ASIN") or ""),
                "purchase_datetime": str(row.get("仕入れ日") or ""),
                "store_value": str(row.get("仕入チャネル") or row.get("仕入先") or "メルカリ"),
                "transaction_id": str(row.get("取引ID") or ""),
                "seller_name": str(row.get("ユーザー名") or ""),
                "existing_images": existing_images,
                "existing_urls": existing_urls,
                "existing_folder": str(row.get(EVIDENCE_FOLDER_COL) or "").strip(),
                "skip_transaction": skip_tx,
            })
        return jobs, skipped_complete

    def _mercari_evidence_root(self) -> str:
        try:
            from utils.settings_helper import (
                get_purchase_evidence_local_root,
                set_purchase_evidence_local_root,
            )
        except ImportError:
            from desktop.utils.settings_helper import (  # type: ignore
                get_purchase_evidence_local_root,
                set_purchase_evidence_local_root,
            )
        root = get_purchase_evidence_local_root()
        if root:
            return root
        picked = QFileDialog.getExistingDirectory(self, "仕入証憑の保存先フォルダを選択")
        if not picked:
            QMessageBox.warning(self, "情報撮影", "保存先フォルダを選んでください。")
            return ""
        set_purchase_evidence_local_root(picked)
        return picked

    def _on_mercari_capture_status(self, text: str) -> None:
        try:
            self._update_workflow_status(text, emphasize=True)
            QApplication.processEvents()
        except Exception:
            pass

    def _on_mercari_login_needed(self) -> None:
        thread = getattr(self, "_mercari_capture_thread", None)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("情報撮影")
        box.setText(
            "メルカリのログインが切れています。\n"
            "いま開いているChromeでログインしてから「続ける」を押してください。"
        )
        continue_btn = box.addButton("続ける", QMessageBox.AcceptRole)
        box.addButton("中止", QMessageBox.RejectRole)
        box.exec()
        if thread is None:
            return
        if box.clickedButton() is continue_btn:
            thread.resume_after_login()
        else:
            thread.abort_login()

    def _finish_mercari_capture_ui(self) -> None:
        button = getattr(self, "_info_capture_busy_btn", None)
        if button is not None:
            button.setEnabled(True)
        self._info_capture_busy_btn = None

    def _notify_mercari_capture_failed(self) -> None:
        callback = getattr(self, "_info_capture_on_fail", None)
        self._info_capture_on_fail = None
        if callback is None:
            return
        try:
            callback()
        except Exception:
            pass

    def _on_mercari_need_extension(self, folder: str) -> None:
        self._finish_mercari_capture_ui()
        self._info_capture_on_done = None
        self._notify_mercari_capture_failed()
        QMessageBox.information(
            self,
            "情報撮影",
            "いまのChromeで撮るには、拡張機能を一度入れます。\n\n"
            "1. Chromeで chrome://extensions を開く\n"
            "2. 右上の「デベロッパーモード」をオン\n"
            "3. 「パッケージ化されていない拡張機能を読み込む」\n"
            "4. 次のフォルダを選ぶ\n"
            f"{folder}\n"
            "5. もう一度、画像の取り込みを実行してください",
        )

    def _on_mercari_capture_failed(self, message: str) -> None:
        self._finish_mercari_capture_ui()
        self._info_capture_on_done = None
        self._notify_mercari_capture_failed()
        QMessageBox.warning(self, "情報撮影", message or "撮影に失敗しました。")

    def _on_mercari_capture_done(self, results: object) -> None:
        self._finish_mercari_capture_ui()
        rows = list(results or [])
        saved = 0
        errors: List[str] = []
        stopped = False
        saved_items: List[Dict[str, Any]] = []
        for item in rows:
            if item.get("stopped"):
                stopped = True
                if item.get("error"):
                    errors.append(str(item.get("error")))
                continue
            fields = item.get("fields") or {}
            if fields.get("_error"):
                errors.append(f"{item.get('title') or item.get('url')}: {fields.get('_error')}")
                continue
            if item.get("error"):
                errors.append(f"{item.get('title') or item.get('url')}: {item.get('error')}")
                continue
            label = item.get("index")
            # 購入一覧キュー（purchase:token）は台帳証憑OKは _save_job 側で同期済み。
            # ネット仕入に同じURLがあれば証憑列も埋める。
            if isinstance(label, str) and label.startswith("purchase:"):
                self._write_mercari_fields_by_listing_url(item.get("url"), fields)
            else:
                self._write_mercari_fields(label, fields)
            saved_items.append(item)
            saved += 1
        callback = getattr(self, "_info_capture_on_done", None)
        # 行の編集から撮ったときは、巨大な一覧テーブル再描画でダイアログが白く固まるのを避ける
        if saved and callback is None:
            try:
                self.update_table()
            except Exception:
                pass
        if saved:
            lines = [f"撮影しました（保存 {saved} 件）"]
        else:
            lines = ["撮影できませんでした"]
        if stopped:
            lines.append("ログインが完了しなかったため、残りは撮っていません。")
        if errors:
            lines.append("失敗:")
            lines.extend(errors[:8])
        quiet = bool(getattr(self, "_info_capture_quiet", False))
        self._info_capture_quiet = False
        self._info_capture_on_fail = None
        if not quiet:
            QMessageBox.information(self, "情報撮影", "\n".join(lines))
        self._info_capture_on_done = None
        if callback is not None:
            try:
                callback(rows if quiet else saved_items)
            except Exception:
                pass

    def _write_mercari_fields_by_listing_url(self, listing_url: Any, fields: Dict[str, str]) -> None:
        """出品URLが一致するネット仕入行へ証憑を書く（購入一覧キュー用）。"""
        needle = normalize_mercari_item_url(listing_url)
        if not needle:
            return
        for frame_name in ("filtered_data", "inventory_data"):
            frame = getattr(self, frame_name, None)
            if frame is None or "出品URL" not in getattr(frame, "columns", []):
                continue
            for label in list(frame.index):
                row_url = normalize_mercari_item_url(frame.at[label, "出品URL"])
                if row_url and row_url == needle:
                    self._write_mercari_fields(label, fields)

    def _write_mercari_fields(self, label: Any, fields: Dict[str, str]) -> None:
        if label is None:
            return
        if isinstance(label, str) and label.startswith("purchase:"):
            return
        protect_cols = set(EVIDENCE_IMAGE_COLS) | set(EVIDENCE_URL_COLS) | {EVIDENCE_FOLDER_COL}
        for frame_name in ("filtered_data", "inventory_data"):
            frame = getattr(self, frame_name, None)
            if frame is None or label not in getattr(frame, "index", []):
                continue
            for col, value in fields.items():
                if not col or col.startswith("_"):
                    continue
                if col not in frame.columns:
                    frame[col] = ""
                # 証憑画像・URL・フォルダは、すでに実ファイルがある場合は上書きしない
                if col in protect_cols:
                    current = frame.at[label, col] if col in frame.columns else ""
                    if col in EVIDENCE_IMAGE_COLS and _evidence_slot_filled(current):
                        continue
                    if col in EVIDENCE_URL_COLS and str(current or "").strip():
                        continue
                    if col == EVIDENCE_FOLDER_COL and str(current or "").strip():
                        # フォルダは既存を優先（空スロット追加時も同じフォルダを使う）
                        if Path(str(current).strip()).is_dir():
                            continue
                frame.at[label, col] = value or ""
