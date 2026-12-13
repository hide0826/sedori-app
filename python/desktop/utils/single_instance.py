#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HIRIO デスクトップの単一起動ガード。

2つ目の起動は、先に起動しているウィンドウへ「前面へ」を送り、自分は終了する。
スタンバイキューの取込が片方だけに吸われたり、空の方の終了で session が消えるのを防ぐ。

ゾンビ対策:
  既存プロセスが名前付きパイプだけ掴んで画面が無い／応答しない場合は、
  ACK が来ないのでロックを奪って自分が第一インスタンスになる。
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QWidget


DEFAULT_KEY = "HIRIO_desktop_single_instance"
_RAISE_MSG = b"raise\n"
_ALIVE_MSG = b"alive\n"


class SingleInstanceGuard:
    """QLocalServer による単一インスタンス制御。"""

    def __init__(self, key: str = DEFAULT_KEY) -> None:
        self.key = (key or DEFAULT_KEY).strip() or DEFAULT_KEY
        self._server: Optional[QLocalServer] = None
        self._main_window: Optional[QWidget] = None
        self._on_raise: Optional[Callable[[], None]] = None

    def ensure_primary(self) -> bool:
        """
        自分が第一インスタンスなら True。
        すでに健全な起動中なら既存へ raise を送って False。
        応答なし（ゾンビ）ならロックを奪って True。
        """
        if self._try_raise_existing():
            return False

        # 落ちたプロセスの名前付きパイプが残っている場合に備える
        QLocalServer.removeServer(self.key)
        server = QLocalServer()
        if not server.listen(self.key):
            # 取れなければもう一度だけ raise を試し、だめなら二重起動扱い
            if self._try_raise_existing():
                return False
            return False
        server.newConnection.connect(self._on_new_connection)
        self._server = server
        return True

    def _try_raise_existing(self) -> bool:
        """
        既存インスタンスへ raise を送り、alive ACK が返れば True。
        繋がらない／ACKなしなら False（ロック奪取可）。
        """
        sock = QLocalSocket()
        sock.connectToServer(self.key)
        if not sock.waitForConnected(400):
            sock.abort()
            return False
        try:
            sock.write(_RAISE_MSG)
            sock.flush()
            sock.waitForBytesWritten(400)
            # 画面付きの健全な第一インスタンスだけが alive を返す
            if sock.waitForReadyRead(900):
                data = bytes(sock.readAll()).replace(b"\r", b"")
                if _ALIVE_MSG.strip() in data:
                    return True
        finally:
            sock.disconnectFromServer()
            if sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                sock.waitForDisconnected(200)
        return False

    def bind_main_window(
        self,
        window: QWidget,
        *,
        on_raise: Optional[Callable[[], None]] = None,
    ) -> None:
        self._main_window = window
        self._on_raise = on_raise

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            client.readyRead.connect(lambda c=client: self._handle_client(c))
            # すぐ来る短いメッセージ用
            if client.bytesAvailable():
                self._handle_client(client)

    def _handle_client(self, client: QLocalSocket) -> None:
        try:
            data = bytes(client.readAll())
        except Exception:
            data = b""
        is_raise = _RAISE_MSG.strip() in data.replace(b"\r", b"")
        # ウィンドウが bind 済みのときだけ alive（起動途中のパイプ掴みは ACK しない）
        if is_raise and self._main_window is not None:
            try:
                client.write(_ALIVE_MSG)
                client.flush()
                client.waitForBytesWritten(400)
            except Exception:
                pass
            self.raise_main_window()
        try:
            client.disconnectFromServer()
        except Exception:
            pass

    def raise_main_window(self) -> None:
        if self._on_raise is not None:
            try:
                self._on_raise()
            except Exception:
                pass
        window = self._main_window
        if window is None:
            return
        try:
            from PySide6.QtCore import Qt

            # 最小化／非表示のゾンビ窓を確実に戻す
            state = window.windowState()
            window.setWindowState(state & ~Qt.WindowState.WindowMinimized)
            window.setVisible(True)
            window.showNormal()
            window.show()
            window.raise_()
            window.activateWindow()
        except Exception:
            try:
                window.show()
                window.raise_()
                window.activateWindow()
            except Exception:
                pass
