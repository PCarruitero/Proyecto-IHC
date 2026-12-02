"""Servidor WebSocket local al que se conecta la extensión de Chrome/Edge.

Solo escucha en 127.0.0.1 y solo acepta conexiones cuyo origen sea una extensión
del navegador (una página web cualquiera no puede registrarse como cliente).
"""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Optional

HOST = "127.0.0.1"
PORT = 8765


class BrowserBridge:
    def __init__(self, host: str = HOST, port: int = PORT) -> None:
        self.host, self.port = host, port
        self._clients: set = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._ready = threading.Event()
        self._stop_event: Optional[asyncio.Event] = None
        self.error: Optional[str] = None

    @property
    def connected(self) -> bool:
        return bool(self._clients)

    def start(self) -> bool:
        try:
            import websockets  # noqa: F401
        except ImportError:
            self.error = "Falta el paquete 'websockets' (pip install websockets)."
            return False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3)
        return self.error is None

    def stop(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._stop_event.set)

    def send(self, command: str) -> bool:
        """Envía un comando a la extensión. Devuelve False si no hay ninguna conectada."""
        if not self.connected or self._loop is None:
            return False
        payload = json.dumps({"type": "command", "cmd": command})
        asyncio.run_coroutine_threadsafe(self._broadcast(payload), self._loop)
        return True

    # --- interno --------------------------------------------------------------
    async def _broadcast(self, payload: str) -> None:
        for client in list(self._clients):
            try:
                await client.send(payload)
            except Exception:
                self._clients.discard(client)

    @staticmethod
    def _origin(websocket) -> str:
        request = getattr(websocket, "request", None)
        headers = getattr(request, "headers", None) or getattr(websocket, "request_headers", {})
        return headers.get("Origin", "") or ""

    async def _handler(self, websocket) -> None:
        origin = self._origin(websocket)
        if not origin.startswith(("chrome-extension://", "moz-extension://")):
            await websocket.close(code=1008, reason="Origen no permitido")
            return
        self._clients.add(websocket)
        try:
            async for _ in websocket:  # mensajes "hello"/"ping" de la extensión; se ignoran
                pass
        finally:
            self._clients.discard(websocket)

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as exc:
            self.error = self.error or f"Error del servidor: {exc}"
            self._ready.set()

    async def _main(self) -> None:
        import websockets

        self._loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        try:
            async with websockets.serve(self._handler, self.host, self.port):
                self._ready.set()
                await self._stop_event.wait()
        except OSError as exc:
            self.error = f"No se pudo abrir el puerto {self.port}: {exc}"
            self._ready.set()
