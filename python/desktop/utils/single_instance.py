#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HIRIO デスクトップの単一起動ガード。

2つ目の起動は、先に起動しているウィンドウへ「前面へ」を送り、自分は終了する。
スタンバイキューの取込が片方だけに吸われたり、空の方の終了で session が消えるのを防ぐ。
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QWidget


DEFAULT_KEY = "HIRIO_desktop_single_instance"
_RAISE_MSG = b"raise\n"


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
        すでに起動中なら既存へ raise を送って False。
        """
        sock = QLocalSocket()
        sock.connectToServer(self.key)
        if sock.waitForConnected(400):
            try:
                sock.write(_RAISE_MSG)
                sock.flush()
                sock.waitForBytesWritten(400)
            finally:
                sock.disconnectFromServer()
                if sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
                    sock.waitForDisconnected(200)
            return False

        # 落ちたプロセスの名前付きパイプが残っている場合に備える
        QLocalServer.removeServer(self.key)
        server = QLocalServer()
        if not server.listen(self.key):
            # 取れなければ二重起動扱い（安全側）
            return False
        server.newConnection.connect(self._on_new_connection)
        self._server = server
        return True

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
        try:
            client.disconnectFromServer()
        except Exception:
            pass
        if _RAISE_MSG.strip() in data.replace(b"\r", b""):
            self.raise_main_window()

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
            window.show()
            window.raise_()
            window.activateWindow()
        except Exception:
            pass
