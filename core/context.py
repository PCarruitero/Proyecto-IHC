"""Detecta en qué contexto está el usuario (escritorio, YouTube, etc.)."""
from __future__ import annotations

import platform


def active_window_title() -> str:
    """Título de la ventana en primer plano. Solo Windows; en otros sistemas devuelve ''."""
    if platform.system() != "Windows":
        return ""
    try:
        import ctypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value
    except Exception:
        return ""


class ContextDetector:
    def __init__(self, config: dict) -> None:
        self.default = config.get("contexto_por_defecto", "escritorio")
        self.contexts = config.get("contextos", {})

    def detect(self, title: str | None = None) -> str:
        title = (active_window_title() if title is None else title).lower()
        for name, rule in self.contexts.items():
            fragments = rule.get("titulo_contiene", [])
            if isinstance(fragments, str):
                fragments = [fragments]
            if any(f.lower() in title for f in fragments if f):
                return name
        return self.default
