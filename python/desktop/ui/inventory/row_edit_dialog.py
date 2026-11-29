#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仕入1行編集ダイアログ。"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QGroupBox, QSplitter, QMessageBox, QFrame,
    QCheckBox, QSpinBox, QDateEdit, QFileDialog,
    QDialog, QDialogButtonBox, QSizePolicy, QInputDialog, QProgressDialog,
    QPlainTextEdit, QScrollArea, QFormLayout,
    QToolButton, QApplication, QAbstractItemView,
)
from PySide6.QtCore import Qt, QDate, QTime, QDateTime, Signal, QSettings, QThread, QTimer, QEvent
from PySide6.QtGui import QFont, QColor, QPalette, QStandardItemModel, QStandardItem, QDesktopServices, QKeySequence
from PySide6.QtCore import QUrl
import pandas as pd
from pathlib import Path
import re
import sys
import os
import tempfile
from contextlib import contextmanager
from typing import List, Dict, Any, Optional
from datetime import datetime
from html import escape

# ui/inventory/ から desktop/ を import パス先頭へ
_desktop_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _desktop_root in sys.path:
    sys.path.remove(_desktop_root)
sys.path.insert(0, _desktop_root)


from database.store_db import StoreDatabase
from database.inventory_db import InventoryDatabase
from database.inventory_route_snapshot_db import InventoryRouteSnapshotDatabase
from database.product_db import ProductDatabase
from database.product_purchase_db import ProductPurchaseDatabase
from database.route_visit_db import RouteVisitDatabase
from database.warranty_db import WarrantyDatabase
from ui.star_rating_widget import StarRatingWidget
try:
    from utils.route_utils import mark_route_flags_from_folder
    from utils.settings_helper import (
        get_pricetar_listing_url,
        is_pro_enabled,
        is_recording_mode,
        get_purchase_evidence_local_root,
        set_purchase_evidence_local_root,
    )
except ImportError:
    from desktop.utils.route_utils import mark_route_flags_from_folder  # type: ignore
    from desktop.utils.settings_helper import (  # type: ignore
        get_pricetar_listing_url,
        is_pro_enabled,
        is_recording_mode,
        get_purchase_evidence_local_root,
        set_purchase_evidence_local_root,
    )

try:
    from ui.utils.draggable_file_icon import DraggableFileIconWidget
except ImportError:
    from desktop.ui.utils.draggable_file_icon import DraggableFileIconWidget  # type: ignore

try:
    from ui.utils.browser_front_scheduler import schedule_bring_browser_to_front
except ImportError:
    from desktop.ui.utils.browser_front_scheduler import schedule_bring_browser_to_front  # type: ignore

from services.keepa_service import KeepaService
from services.ocr_service import OCRService
from services.purchase_cost_calc import (
    COL_PLATFORM_FEE,
    COL_SHIPPING,
    COL_TOTAL_COST,
    COL_LEGACY_AMAZON_FEE,
    augment_purchase_cost_record,
    backfill_total_cost_dataframe,
    cell_has_numeric_value,
    fee_storage_value,
    format_money_display,
    is_fee_amount_column,
    migrate_dataframe_fee_columns,
    read_fee_fields,
    recalculate_profit_fields,
    sync_total_cost_field,
    to_float as purchase_cost_to_float,
)

from .support import (
    CONDITION_OPTIONS,
    SALES_CHANNEL_OPTIONS,
    SHIPPING_METHOD_OPTIONS,
    _ConditionNoteAiGenerateThread,
    checked_detail_description,
    default_custom_template_label,
    list_custom_template_keys,
    _normalize_condition_note_newlines,
    _to_stored_newlines,
    _is_repricing_enabled_value,
)
from .flea_evidence_panel import FleaEvidencePanel
from services.flea_market_evidence_ocr import is_delivery_label_name
from services.flea_market_evidence_service import (
    EVIDENCE_HIDDEN_COLUMNS,
    record_fields_from_save,
    save_evidence_bundle,
)

_MISSING_CHECKBOX_STYLE = """
    QCheckBox {
        background-color: #3c3c3c;
        color: #ffffff;
        font-weight: bold;
        border: 1px solid #555555;
        border-radius: 3px;
        padding: 2px 8px;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
    }
"""
_CUSTOM_CHECKBOXES_PER_ROW = 3


class InventoryRowEditDialog(QDialog):
    """仕入データ1行を編集するダイアログ（コンディション説明は複数行表示・保存時は1行）"""
    
    def __init__(
        self,
        column_headers: List[str],
        row_data: Dict[str, Any],
        condition_template_db,
        get_condition_key_func,
        parent=None,
        row_label: Any = None,
    ):
        super().__init__(parent)
        self.column_headers = column_headers
        self.row_data = dict(row_data) if row_data else {}
        self.condition_template_db = condition_template_db
        self.get_condition_key = get_condition_key_func
        self.row_label = row_label
        self._widgets = {}
        self._ai_generate_thread: Optional[_ConditionNoteAiGenerateThread] = None
        self.other_details_edit: Optional[QLineEdit] = None
        self.call_condition_note_btn: Optional[QPushButton] = None
        self.evidence_panel: Optional[FleaEvidencePanel] = None
        self._evidence_extra_fields: Dict[str, Any] = {}
        self.setWindowTitle("行の編集")
        self.setMinimumWidth(520)
        self.setMinimumHeight(400)
        self._build_ui()
        self._apply_custom_missing_checkbox_labels()
        self._load_row_data()
        self._apply_default_receive_prefecture()
        self._sync_missing_custom_checkboxes_enabled()
        self._attach_evidence_panel()
    
    def _sync_missing_custom_checkboxes_enabled(self) -> None:
        """取説欠品・内箱欠品のどちらかがONのときはカスタムを選べない（テンプレ重複の不具合防止）。"""
        fixed_on = self.missing_manual_checkbox.isChecked() or self.missing_inner_box_checkbox.isChecked()
        for cb in (self.missing_custom_checkboxes or {}).values():
            if fixed_on:
                cb.setChecked(False)
            cb.setEnabled(not fixed_on)
            cb.setToolTip(
                "取説欠品・内箱欠品のチェックを外すと、こちらを選べます。"
                if fixed_on
                else ""
            )

    def _rebuild_custom_missing_checkboxes(self) -> None:
        """詳細説明タブのカスタム件数に合わせてチェックボックスを作り直す。"""
        host = getattr(self, "_custom_checkbox_host", None)
        host_layout = getattr(self, "_custom_checkbox_host_layout", None)
        if host is None or host_layout is None:
            return

        while host_layout.count():
            item = host_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            nested = item.layout()
            if nested is not None:
                while nested.count():
                    child = nested.takeAt(0)
                    cw = child.widget()
                    if cw is not None:
                        cw.deleteLater()

        self.missing_custom_checkboxes = {}
        try:
            md = self.condition_template_db.load_missing_keywords()
        except Exception:
            md = {}
        labels = md.get("custom_labels") or {}
        keys = list_custom_template_keys(md, ensure_defaults=True)

        row_layout = None
        for i, key in enumerate(keys):
            if i % _CUSTOM_CHECKBOXES_PER_ROW == 0:
                row_layout = QHBoxLayout()
                row_layout.setContentsMargins(0, 0, 0, 0)
                host_layout.addLayout(row_layout)
            cb = QCheckBox(str(labels.get(key) or default_custom_template_label(key)))
            cb.setStyleSheet(_MISSING_CHECKBOX_STYLE)
            self.missing_custom_checkboxes[key] = cb
            row_layout.addWidget(cb)
        if row_layout is not None:
            row_layout.addStretch()
        # 互換: 旧コードが custom1〜3 属性を参照しても壊れないようにする
        self.missing_custom1_checkbox = self.missing_custom_checkboxes.get("custom1")
        self.missing_custom2_checkbox = self.missing_custom_checkboxes.get("custom2")
        self.missing_custom3_checkbox = self.missing_custom_checkboxes.get("custom3")
        self._sync_missing_custom_checkboxes_enabled()
    
    def _form_column_headers(self) -> List[str]:
        """
        行の編集フォーム用の表示順。
        出品URLは必須入力なので、仕入れ日の直前（フォーム先頭付近）へ移す。
        テーブル本体の列順（column_headers）は変えない。
        """
        headers = list(self.column_headers or [])
        if "出品URL" not in headers or "仕入れ日" not in headers:
            return headers
        headers = [h for h in headers if h != "出品URL"]
        headers.insert(headers.index("仕入れ日"), "出品URL")
        return headers

    def _build_ui(self):
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll_area = scroll
        scroll_content = QWidget()
        content_layout = QVBoxLayout(scroll_content)
        content_layout.setContentsMargins(8, 8, 8, 8)
        self._evidence_host = QWidget()
        self._evidence_host.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        evidence_host_layout = QVBoxLayout(self._evidence_host)
        evidence_host_layout.setContentsMargins(0, 0, 0, 0)
        evidence_host_layout.setSpacing(0)
        content_layout.addWidget(self._evidence_host)
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        self._form_layout = form
        self.missing_manual_checkbox = QCheckBox("取説欠品")
        self.missing_inner_box_checkbox = QCheckBox("内箱欠品")
        self.missing_custom_checkboxes: Dict[str, QCheckBox] = {}
        self.missing_custom1_checkbox = None
        self.missing_custom2_checkbox = None
        self.missing_custom3_checkbox = None
        self.repricing_enabled_checkbox = QCheckBox("価格改定を有効（ON）")
        for cb in (self.missing_manual_checkbox, self.missing_inner_box_checkbox):
            cb.setStyleSheet(_MISSING_CHECKBOX_STYLE)
        self.missing_manual_checkbox.toggled.connect(self._sync_missing_custom_checkboxes_enabled)
        self.missing_inner_box_checkbox.toggled.connect(self._sync_missing_custom_checkboxes_enabled)
        
        for col in self._form_column_headers():
            if col in EVIDENCE_HIDDEN_COLUMNS:
                continue
            if col == "その他詳細":
                continue
            if col == "コンディション説明":
                # コンディション説明の上に欠品・詳細（カスタム）チェックを配置
                missing_opts = QWidget()
                missing_opts_layout = QVBoxLayout(missing_opts)
                missing_opts_layout.setContentsMargins(0, 0, 0, 0)
                row1 = QHBoxLayout()
                row1.addWidget(self.missing_manual_checkbox)
                row1.addWidget(self.missing_inner_box_checkbox)
                row1.addStretch()
                missing_opts_layout.addLayout(row1)
                self._custom_checkbox_host = QWidget()
                self._custom_checkbox_host_layout = QVBoxLayout(self._custom_checkbox_host)
                self._custom_checkbox_host_layout.setContentsMargins(0, 0, 0, 0)
                self._custom_checkbox_host_layout.setSpacing(4)
                missing_opts_layout.addWidget(self._custom_checkbox_host)
                self._rebuild_custom_missing_checkboxes()
                form.addRow("欠品・詳細（選択）:", missing_opts)

                self.other_details_edit = QLineEdit()
                self.other_details_edit.setPlaceholderText("例）シール使用済み、ブルーリュウソウル欠品 等")
                self._widgets["その他詳細"] = self.other_details_edit
                form.addRow("その他詳細:", self.other_details_edit)

                # 編集時は複数行で全体を見やすく（保存・出品時は1行に正規化）
                w = QPlainTextEdit()
                w.setPlaceholderText(
                    "編集中は折り返して全体を表示します。"
                    "保存・Amazon出品時は1行にまとめます（改行は反映されません）。"
                )
                w.setMinimumHeight(110)
                w.setTabChangesFocus(True)
                w.setLineWrapMode(QPlainTextEdit.WidgetWidth)
                self._widgets[col] = w
                form.addRow(QLabel(col + ":"), w)
            elif col == "コメント":
                w = QPlainTextEdit()
                w.setMinimumHeight(60)
                self._widgets[col] = w
                form.addRow(QLabel(col + ":"), w)
            elif col == "コンディション":
                # 間違えたときの修正用。選択肢から選ぶ（手入力も可）
                w = QComboBox()
                w.setEditable(True)
                w.addItems(CONDITION_OPTIONS)
                w.setToolTip("間違えたときに変更できます。一覧から選ぶか、手入力もできます。")
                self._widgets[col] = w
                form.addRow(QLabel(col + ":"), w)
            elif col == "発送方法":
                w = QComboBox()
                w.addItems(SHIPPING_METHOD_OPTIONS)
                self._widgets[col] = w
                form.addRow(QLabel(col + ":"), w)
            elif col == "販売チャネル":
                w = QComboBox()
                w.addItems(SALES_CHANNEL_OPTIONS)
                self._widgets[col] = w
                form.addRow(QLabel(col + ":"), w)
            elif col == "価格改定":
                self._widgets[col] = self.repricing_enabled_checkbox
                form.addRow(QLabel(col + ":"), self.repricing_enabled_checkbox)
            else:
                w = QLineEdit()
                self._widgets[col] = w
                form.addRow(QLabel(col + ":"), w)
        
        btn_row = QWidget()
        btn_layout = QHBoxLayout(btn_row)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        self.call_condition_note_btn = QPushButton("コンディション説明呼び出し")
        self.call_condition_note_btn.setToolTip(
            "「その他詳細」に入力があるときは、欠品・詳細のチェック内容と組み合わせて AI が説明文を生成します。\n"
            "その他詳細が空で欠品・詳細にチェックがあるときは、詳細説明の文だけを入れます。\n"
            "どちらも無いときは、良い・非常に良いなどのテンプレートを入れます。"
        )
        self.call_condition_note_btn.clicked.connect(self._on_call_condition_note)
        clear_condition_note_btn = QPushButton("クリア")
        clear_condition_note_btn.setToolTip("コンディション説明欄のテキストを空にします。")
        clear_condition_note_btn.clicked.connect(self._on_clear_condition_note)
        btn_layout.addWidget(self.call_condition_note_btn)
        btn_layout.addWidget(clear_condition_note_btn)
        btn_layout.addStretch()
        form.addRow("", btn_row)
        content_layout.addWidget(form_widget)
        
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)
        
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)
    
    def _apply_custom_missing_checkbox_labels(self) -> None:
        """詳細説明タブで保存したカスタム名称をチェックボックス表示に反映"""
        self._rebuild_custom_missing_checkboxes()

    def _load_row_data(self):
        for col in self.column_headers:
            w = self._widgets.get(col)
            if not w:
                continue
            val = self.row_data.get(col, "")
            if val is None or (isinstance(val, float) and pd.isna(val)):
                val = ""
            val = str(val).strip() if val != "" else ""
            if col == "コンディション説明":
                # 保存値は1行。表示は複数行ウィジェットで折り返して見やすくする
                val = _normalize_condition_note_newlines(val)
            if isinstance(w, QPlainTextEdit):
                w.setPlainText(val)
            elif isinstance(w, QComboBox):
                if col == "発送方法" and not val:
                    val = "FBA"
                elif col == "販売チャネル" and not val:
                    val = "Amazon"
                if val:
                    idx = w.findText(val)
                    if idx < 0:
                        w.addItem(val)
                        idx = w.findText(val)
                    w.setCurrentIndex(max(0, idx))
                elif w.count() > 0:
                    w.setCurrentIndex(0)
            elif isinstance(w, QCheckBox):
                w.setChecked(_is_repricing_enabled_value(val))
            else:
                w.setText(val)
    
    def _on_clear_condition_note(self) -> None:
        note_w = self._widgets.get("コンディション説明")
        if note_w and isinstance(note_w, (QPlainTextEdit, QLineEdit)):
            note_w.clear()

    def _set_condition_note_text(self, text: str) -> None:
        note_w = self._widgets.get("コンディション説明")
        flat = _normalize_condition_note_newlines(text)
        if isinstance(note_w, QLineEdit):
            note_w.setText(flat)
        elif isinstance(note_w, QPlainTextEdit):
            note_w.setPlainText(flat)

    def _checked_detail_description(self) -> Optional[str]:
        """欠品・詳細がONなら詳細説明の文だけ。未チェックなら None。"""
        try:
            missing_data = self.condition_template_db.load_missing_keywords()
            keywords = missing_data.get("keywords", {}) or {}
        except Exception:
            keywords = {}
        custom_flags = {
            key: bool(cb.isChecked())
            for key, cb in (self.missing_custom_checkboxes or {}).items()
        }
        return checked_detail_description(
            keywords,
            manual=bool(self.missing_manual_checkbox.isChecked()),
            inner_box=bool(self.missing_inner_box_checkbox.isChecked()),
            custom_flags=custom_flags,
        )

    def _on_call_condition_note(self):
        note_w = self._widgets.get("コンディション説明")
        other_details = ""
        if self.other_details_edit is not None:
            other_details = self.other_details_edit.text().strip()

        # その他詳細あり → 欠品チェック有無に関わらず AI で組み合わせ生成
        if other_details:
            self._start_ai_condition_note_generation(other_details)
            return

        # その他詳細なし＋欠品チェックあり → 詳細説明の文だけ
        detail = self._checked_detail_description()
        if detail is not None:
            if not detail:
                QMessageBox.information(
                    self,
                    "呼び出し",
                    "チェックした項目の文が、詳細説明に登録されていません。",
                )
                return
            self._set_condition_note_text(detail)
            return

        # どちらも無し → コンディションテンプレート
        condition_text = self._condition_text()
        if not note_w:
            return
        if not condition_text:
            QMessageBox.information(self, "呼び出し", "先に「コンディション」を選択してください。")
            return
        condition_key = self.get_condition_key(condition_text)
        text = self.condition_template_db.get_condition_description_text(condition_key)
        if not text:
            QMessageBox.information(self, "呼び出し", f"コンディション「{condition_text}」に対応する説明が登録されていません。\nコンディション説明タブで登録してください。")
            return
        self._set_condition_note_text(text)

    def _collect_missing_selection_items(self) -> List[Dict[str, str]]:
        """欠品・詳細チェックと詳細説明タブの文面を収集する。"""
        items: List[Dict[str, str]] = []
        try:
            missing_data = self.condition_template_db.load_missing_keywords()
            kw = missing_data.get("keywords", {}) or {}
        except Exception:
            kw = {}

        manual_checked = bool(self.missing_manual_checkbox.isChecked())
        inner_box_checked = bool(self.missing_inner_box_checkbox.isChecked())
        if manual_checked and inner_box_checked:
            missing_key = "取説・内箱欠品"
            label = "取説・内箱欠品"
        elif manual_checked:
            missing_key = "取説欠品"
            label = "取説欠品"
        elif inner_box_checked:
            missing_key = "内箱欠品"
            label = "内箱欠品"
        else:
            missing_key = ""
            label = ""

        if missing_key:
            items.append({
                "label": label,
                "text": str(kw.get(missing_key, "") or "").strip(),
            })

        for ck, cb in (self.missing_custom_checkboxes or {}).items():
            if cb is not None and cb.isChecked():
                items.append({
                    "label": cb.text().strip(),
                    "text": str(kw.get(ck, "") or "").strip(),
                })
        return items

    def _condition_text(self) -> str:
        """フォーム上のコンディション文言（コンボ／テキスト両対応）。"""
        return self._widget_text("コンディション")

    def _start_ai_condition_note_generation(self, other_details: str) -> None:
        condition_text = self._condition_text()
        if not condition_text:
            QMessageBox.information(self, "呼び出し", "先に「コンディション」を選択してください。")
            return

        if self._ai_generate_thread is not None and self._ai_generate_thread.isRunning():
            QMessageBox.information(self, "呼び出し", "生成処理が実行中です。しばらくお待ちください。")
            return

        condition_key = self.get_condition_key(condition_text)
        template_text = self.condition_template_db.get_condition_description_text(condition_key)
        if not template_text:
            QMessageBox.information(
                self,
                "呼び出し",
                f"コンディション「{condition_text}」に対応する説明が登録されていません。\n"
                "コンディション説明タブで登録してください。",
            )
            return

        product_w = self._widgets.get("商品名")
        product_name = ""
        if isinstance(product_w, QLineEdit):
            product_name = product_w.text().strip()

        missing_items = self._collect_missing_selection_items()
        if self.call_condition_note_btn is not None:
            self.call_condition_note_btn.setEnabled(False)
            self.call_condition_note_btn.setText("AI生成中...")

        self._ai_generate_thread = _ConditionNoteAiGenerateThread(
            condition_label=condition_text,
            condition_template=template_text,
            missing_items=missing_items,
            other_details=other_details,
            product_name=product_name,
            parent=self,
        )
        self._ai_generate_thread.finished_ok.connect(self._on_ai_generate_finished)
        self._ai_generate_thread.finished_error.connect(self._on_ai_generate_error)
        self._ai_generate_thread.finished.connect(self._on_ai_generate_thread_finished)
        self._ai_generate_thread.start()

    def _on_ai_generate_finished(self, text: str) -> None:
        self._set_condition_note_text(text)

    def _on_ai_generate_error(self, message: str) -> None:
        QMessageBox.warning(self, "呼び出し", message)

    def _on_ai_generate_thread_finished(self) -> None:
        if self.call_condition_note_btn is not None:
            self.call_condition_note_btn.setEnabled(True)
            self.call_condition_note_btn.setText("コンディション説明呼び出し")
        self._ai_generate_thread = None
    
    def get_result(self) -> Dict[str, Any]:
        result = {}
        for col in self.column_headers:
            w = self._widgets.get(col)
            if not w:
                continue
            if isinstance(w, QPlainTextEdit):
                val = w.toPlainText().strip()
            elif isinstance(w, QComboBox):
                val = w.currentText().strip()
            elif isinstance(w, QCheckBox):
                val = "ON" if w.isChecked() else "OFF"
            else:
                val = w.text().strip()
            if col == "コンディション説明":
                # 保存時も1行に正規化（Amazon反映用）
                val = _to_stored_newlines(val) if val else ""
            elif col == "発送方法":
                val = val or "FBA"
            elif col == "販売チャネル":
                val = val or "Amazon"
            result[col] = val
        from services.flea_market_evidence_service import EVIDENCE_HIDDEN_COLUMNS
        for col in EVIDENCE_HIDDEN_COLUMNS:
            if col not in result:
                result[col] = str(self.row_data.get(col) or "")
        result.update(self._evidence_extra_fields)
        return result

    def _is_online_purchase(self) -> bool:
        parent = self.parent()
        return getattr(parent, "purchase_mode", "") == "online"

    def _apply_default_receive_prefecture(self) -> None:
        """ネット仕入で受取都道府県が空なら、既定（いまは東京都）を入れる。"""
        if not self._is_online_purchase():
            return
        if self._widget_text("受取都道府県"):
            return
        try:
            from utils.settings_helper import get_default_receive_prefecture
        except ImportError:
            from desktop.utils.settings_helper import get_default_receive_prefecture  # type: ignore
        self._set_widget_text("受取都道府県", get_default_receive_prefecture(), only_if_empty=True)

    def _widget_text(self, col: str) -> str:
        w = self._widgets.get(col)
        if isinstance(w, QLineEdit):
            return w.text().strip()
        if isinstance(w, QPlainTextEdit):
            return w.toPlainText().strip()
        if isinstance(w, QComboBox):
            return w.currentText().strip()
        return str(self.row_data.get(col) or "").strip()

    def _set_widget_text(self, col: str, value: str, only_if_empty: bool = False) -> None:
        if not value:
            return
        if only_if_empty and self._widget_text(col):
            return
        w = self._widgets.get(col)
        if isinstance(w, QLineEdit):
            w.setText(value)
        elif isinstance(w, QPlainTextEdit):
            w.setPlainText(value)
        elif isinstance(w, QComboBox):
            idx = w.findText(value)
            if idx < 0:
                w.addItem(value)
                idx = w.findText(value)
            w.setCurrentIndex(max(0, idx))

    def _attach_evidence_panel(self) -> None:
        """スクショ貼付パネルをスクロール先頭に出す（判定漏れで消えないように常時表示）。"""
        current_dt = self._widget_text("仕入れ日") or str(self.row_data.get("仕入れ日") or "")
        panel = FleaEvidencePanel(current_dt, self)
        panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        panel.setMinimumHeight(280)
        panel.load_existing_row(self.row_data)
        panel.ocr_finished.connect(self._apply_ocr_fields_to_widgets)
        panel.info_capture_clicked.connect(self._on_info_capture_clicked)
        host = getattr(self, "_evidence_host", None)
        host_layout = host.layout() if host is not None else None
        if host_layout is not None:
            host_layout.addWidget(panel)
        elif getattr(self, "_form_layout", None) is not None:
            self._form_layout.insertRow(0, panel)
        else:
            layout = self.layout()
            if layout is not None:
                layout.insertWidget(0, panel)
        self.evidence_panel = panel
        self._fill_web_evidence_if_empty()
        self.setMinimumWidth(980)
        self.setMinimumHeight(760)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        scroll = getattr(self, "_scroll_area", None)
        if scroll is not None:
            QTimer.singleShot(0, lambda: scroll.verticalScrollBar().setValue(0))

    def _fill_web_evidence_if_empty(self) -> None:
        """Web証憑・古物メタを、空のスロット／欄だけ埋める。"""
        try:
            from services.hit_standby import apply_web_evidence_to_inventory_row
        except ImportError:
            try:
                from desktop.services.hit_standby import (  # type: ignore
                    apply_web_evidence_to_inventory_row,
                )
            except ImportError:
                return

        snapshot = dict(self.row_data)
        for col in (
            "出品URL",
            "仕入れ日",
            "ASIN",
            "商品名",
            "コメント",
            "取引ID",
            "ユーザー名",
            "証憑画像1",
            "証憑画像2",
            "証憑画像3",
            "証憑フォルダ",
        ):
            text = self._widget_text(col) if col not in (
                "証憑画像1",
                "証憑画像2",
                "証憑画像3",
                "証憑フォルダ",
            ) else str(snapshot.get(col) or "")
            if text:
                snapshot[col] = text
        # パネル上の既存画像パスも優先（上書き防止）
        panel = self.evidence_panel
        if panel is not None:
            for i, path in enumerate(panel.slot_source_paths()):
                col = f"証憑画像{i + 1}"
                if path:
                    snapshot[col] = path

        applied = apply_web_evidence_to_inventory_row(
            snapshot,
            only_if_empty=True,
            copy_to_local_root=True,
            # 行編集を開くたびに取引画面OCRすると固まるので起動時はしない
            enrich_ocr=False,
        )
        if not applied:
            return

        for col, value in applied.items():
            if col.startswith("証憑"):
                self.row_data[col] = value
            else:
                self._set_widget_text(str(col), str(value), only_if_empty=True)
                self.row_data[col] = value

        if panel is not None:
            panel.load_existing_row(self.row_data)

    def _on_info_capture_clicked(self) -> None:
        """行の編集から情報撮影（この行だけ）。既存画像は上書きしない。"""
        inv = self.parent()
        if inv is None or not hasattr(inv, "capture_mercari_listing_evidence"):
            QMessageBox.warning(self, "情報撮影", "仕入画面から開けないため撮影できません。")
            return
        if getattr(inv, "purchase_mode", "store") != "online":
            QMessageBox.information(self, "情報撮影", "ネット仕入モードでのみ使えます。")
            return
        if self.row_label is None:
            QMessageBox.warning(self, "情報撮影", "行の識別子が無いため撮影できません。")
            return

        # フォーム上の最新値（出品URLなど）を優先
        snapshot = dict(self.row_data)
        for col in (
            "出品URL",
            "仕入れ日",
            "ASIN",
            "商品名",
            "仕入チャネル",
            "仕入先",
            "取引ID",
            "ユーザー名",
        ):
            text = self._widget_text(col)
            if text:
                snapshot[col] = text

        panel = self.evidence_panel
        existing_images = panel.slot_source_paths() if panel is not None else None
        job, skipped = inv.build_mercari_capture_job_from_row(
            row_label=self.row_label,
            row=snapshot,
            existing_images=existing_images,
        )
        if job is None:
            if skipped:
                QMessageBox.information(
                    self,
                    "情報撮影",
                    "証憑画像がすでにそろっているため、撮影しません。\n"
                    "撮り直したい枠は「削除」してから、もう一度押してください。",
                )
            else:
                QMessageBox.information(
                    self,
                    "情報撮影",
                    "メルカリの出品URLがありません。\n"
                    "出品URLに https://jp.mercari.com/item/m... を入れてください。",
                )
            return

        busy_btn = panel.info_capture_btn if panel is not None else None

        def _after_done(saved_items: List[Dict[str, Any]]) -> None:
            if not saved_items:
                return
            item = saved_items[0]
            fields = item.get("fields") or {}
            # 行データとフォームへ反映
            for col, value in fields.items():
                if not col or col.startswith("_"):
                    continue
                self.row_data[col] = value or ""
                if col in ("取引ID", "ユーザー名", "出品URL", "受取都道府県"):
                    self._set_widget_text(col, str(value or ""), only_if_empty=True)
            self._apply_default_receive_prefecture()
            if panel is not None:
                panel.load_existing_row(self.row_data)

        inv.capture_mercari_listing_evidence(
            jobs=[job],
            skipped_complete=0,
            busy_button=busy_btn,
            on_done=_after_done,
            confirm_message=(
                "この行をChromeで撮影して証憑に保存します。\n"
                "すでに入っている画像は上書きしません。\n"
                "いま開いている、ログイン済みのChromeで撮ります。"
            ),
        )

    def eventFilter(self, watched, event):
        if self.evidence_panel is not None and event is not None:
            try:
                if event.type() == QEvent.KeyPress and event.matches(QKeySequence.Paste):
                    w = watched if isinstance(watched, QWidget) else None
                    if w is not None and (w is self or self.isAncestorOf(w)):
                        clip = QApplication.clipboard()
                        img = clip.image() if clip else None
                        if img is not None and not img.isNull():
                            self.evidence_panel.paste_clipboard_to_next()
                            return True
            except Exception:
                pass
        return super().eventFilter(watched, event)

    def _remove_evidence_event_filter(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def _apply_ocr_fields_to_widgets(self, parsed, only_if_empty: bool = False) -> None:
        if parsed is None:
            return
        self._set_widget_text(
            "取引ID", getattr(parsed, "item_id", "") or "", only_if_empty=only_if_empty
        )
        self._set_widget_text(
            "出品URL", getattr(parsed, "listing_url", "") or "", only_if_empty=only_if_empty
        )
        seller = getattr(parsed, "seller_name", "") or ""
        if is_delivery_label_name(seller):
            seller = ""
        current_seller = self._widget_text("ユーザー名")
        # 配送表示だけ入っているときは、読み取った出品者名で入れ直してよい
        seller_only_if_empty = only_if_empty and not is_delivery_label_name(current_seller)
        self._set_widget_text("ユーザー名", seller, only_if_empty=seller_only_if_empty)

    def accept(self):
        if self.evidence_panel is not None:
            if not self._commit_evidence_panel():
                return
        self._remove_evidence_event_filter()
        super().accept()

    def reject(self):
        if self.evidence_panel is not None:
            self.evidence_panel.cleanup_temps()
        self._remove_evidence_event_filter()
        super().reject()

    def _evidence_slots_unchanged(self, panel) -> bool:
        """証憑スロットが開いた時点から変わっていなければ True。"""
        if panel is None:
            return True
        current = panel.slot_source_paths()
        for i in range(3):
            cur = str((current[i] if i < len(current) else "") or "").strip()
            orig = str(self.row_data.get(f"証憑画像{i + 1}") or "").strip()
            slot = panel.slots[i] if i < len(panel.slots) else None
            has_img = bool(
                slot is not None
                and getattr(slot, "image", None) is not None
                and not slot.image.isNull()
            )
            # 貼り付け直後など、画像はあるがパス未確定 → 変更あり
            if has_img and not cur:
                return False
            if not cur and not orig:
                continue
            try:
                if not cur or not orig:
                    return False
                if Path(cur).resolve() != Path(orig).resolve():
                    return False
            except Exception:
                if cur != orig:
                    return False
        return True

    def _commit_evidence_panel(self) -> bool:
        panel = self.evidence_panel
        if panel is None:
            return True
        if not panel.has_any_image():
            return True

        # 証憑が変わっていなければ OCR／GCS をせずすぐ閉じる（行テキスト編集が速い）
        if self._evidence_slots_unchanged(panel):
            return True

        parsed = panel.ocr_result()
        # 取引ID・ユーザー名が空のときだけ自動OCR（毎回OCRすると数秒〜数十秒かかる）
        need_ocr = (
            not parsed.has_core_fields()
            and not self._widget_text("取引ID")
            and not self._widget_text("ユーザー名")
        )
        if need_ocr:
            # ここでOCR完了通知を出すと、手入力したユーザー名が上書きされる
            blocked = False
            try:
                panel.ocr_finished.disconnect(self._apply_ocr_fields_to_widgets)
                blocked = True
            except (TypeError, RuntimeError):
                blocked = False
            try:
                parsed = panel.run_ocr()
            finally:
                if blocked:
                    panel.ocr_finished.connect(self._apply_ocr_fields_to_widgets)
        self._apply_ocr_fields_to_widgets(parsed, only_if_empty=True)
        if panel.should_apply_datetime() and parsed.purchase_datetime:
            self._set_widget_text("仕入れ日", parsed.purchase_datetime)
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
        if not root:
            root = QFileDialog.getExistingDirectory(self, "仕入証憑の保存先フォルダを選択")
            if not root:
                QMessageBox.warning(
                    self,
                    "証憑",
                    "スクショを保存するには、保存先フォルダを選んでください。",
                )
                return False
            set_purchase_evidence_local_root(root)
        asin = self._widget_text("ASIN")
        store = self._widget_text("仕入先") or str(self.row_data.get("仕入先") or "")
        dt = self._widget_text("仕入れ日")
        temps = panel.export_slot_temp_paths()
        try:
            markets = StoreDatabase().list_flea_markets(active_only=False)
        except Exception:
            markets = []
        # 既存のクラウドURLがあれば再アップロードしない（OKを速くする）
        existing_urls = [
            str(self.row_data.get(f"証憑URL{i}") or "").strip() for i in (1, 2, 3)
        ]
        need_gcs = not any(existing_urls)
        try:
            result = save_evidence_bundle(
                root=root,
                purchase_datetime=dt,
                store_value=store,
                asin=asin,
                slot_sources=temps,
                flea_markets=markets,
                upload_to_gcs=need_gcs,
            )
        except Exception as exc:
            QMessageBox.warning(self, "証憑", f"ローカル保存に失敗しました:\n{exc}")
            return False
        finally:
            panel.cleanup_temps()
        fields = record_fields_from_save(result)
        if not need_gcs:
            for i, url in enumerate(existing_urls):
                if url:
                    fields[f"証憑URL{i + 1}"] = url
        self._evidence_extra_fields = fields
        if result.gcs_error:
            QMessageBox.warning(
                self,
                "GCS",
                "画像はパソコンに保存しましたが、クラウド（GCS）へのアップロードに失敗しました。\n"
                f"{result.gcs_error}",
            )
        return True

