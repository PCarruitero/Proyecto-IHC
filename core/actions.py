"""Registro de acciones: traduce un nombre de acción (del config.json) en algo que se ejecuta.

Seguridad: el config.json solo puede NOMBRAR aplicaciones de APPS_PERMITIDAS; nunca
se ejecuta un comando escrito libremente en el JSON, ni texto que venga de voz o gestos.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional

# Lista blanca. Cada app tiene alternativas por sistema; se usa la primera que exista.
APPS_PERMITIDAS: dict[str, dict[str, list[list[str]]]] = {
    "calculadora": {
        "Windows": [["calc.exe"]],
        "Darwin": [["open", "-a", "Calculator"]],
        "Linux": [["gnome-calculator"], ["kcalc"], ["galculator"], ["xcalc"]],
    },
    "bloc_notas": {
        "Windows": [["notepad.exe"]],
        "Darwin": [["open", "-a", "TextEdit"]],
        "Linux": [["gedit"], ["mousepad"], ["xed"], ["kate"], ["leafpad"]],
    },
}

# Teclas que ninguna acción puede enviar (evita atajos del sistema).
TECLAS_BLOQUEADAS = {"win", "winleft", "winright", "alt", "ctrl", "command", "option", "delete", "del"}


class ActionRegistry:
    def __init__(
        self,
        config_path: Path,
        base_dir: Path,
        notify: Callable[[str, bool], None] = lambda text, ok: None,
    ) -> None:
        with open(config_path, encoding="utf-8") as file:
            self.config = json.load(file)
        self.base_dir = base_dir
        self.notify = notify
        self.internal: dict[str, Callable[[], None]] = {}
        self.bridge = None  # BrowserBridge, se asigna desde app.py

    # --- Registro y búsqueda -------------------------------------------------
    def register(self, name: str, function: Callable[[], None]) -> None:
        """Acciones que viven dentro de la app (foto, cancelar...)."""
        self.internal[name] = function

    def resolve(self, gesture: str, context: str) -> Optional[str]:
        return self.config.get("gestos", {}).get(context, {}).get(gesture)

    # --- Ejecución -----------------------------------------------------------
    def run(self, name: str) -> bool:
        action = self.config.get("acciones", {}).get(name)
        if action is None:
            self.notify(f"Acción desconocida: {name}", False)
            return False
        try:
            kind = action.get("tipo")
            if kind == "interno":
                self.internal[name]()
            elif kind == "app":
                self._run_app(action["app"])
            elif kind == "carpeta":
                self._open_folder(action["ruta"])
            elif kind == "tecla":
                self._press_keys(action["teclas"])
            elif kind == "scroll":
                self._scroll(int(action["cantidad"]))
            elif kind == "navegador":
                self._browser(name, action)
            else:
                raise ValueError(f"Tipo de acción no soportado: {kind}")
            return True
        except Exception as exc:
            self.notify(f"Error en «{name}»: {exc}", False)
            return False

    def _run_app(self, app: str) -> None:
        options = APPS_PERMITIDAS.get(app, {}).get(platform.system(), [])
        if not options:
            raise PermissionError(f"La aplicación «{app}» no está en la lista blanca.")
        for command in options:
            if shutil.which(command[0]):
                subprocess.Popen(command)
                self.notify(f"Aplicación abierta: {app}", True)
                return
        raise RuntimeError(f"No se encontró una aplicación instalada para «{app}».")

    def _open_folder(self, relative: str) -> None:
        path = (self.base_dir / relative).resolve()
        if self.base_dir.resolve() not in path.parents and path != self.base_dir.resolve():
            raise PermissionError("Solo se permiten carpetas dentro del proyecto.")
        path.mkdir(parents=True, exist_ok=True)
        system = platform.system()
        if system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        self.notify(f"Carpeta abierta: {relative}", True)

    def _press_keys(self, keys: list[str]) -> None:
        if any(key.lower() in TECLAS_BLOQUEADAS for key in keys):
            raise PermissionError("Combinación de teclas no permitida.")
        import pyautogui  # se importa aquí para no exigirlo si no se usan teclas

        pyautogui.hotkey(*keys)
        self.notify("Teclas enviadas: " + "+".join(keys), True)

    def _scroll(self, amount: int) -> None:
        import pyautogui

        pyautogui.scroll(amount)  # actúa sobre la ventana bajo el cursor

    def _browser(self, name: str, action: dict) -> None:
        """Usa la extensión si está conectada; si no, cae a atajos de teclado (si el config los define)."""
        if self.bridge is not None and self.bridge.send(action["cmd"]):
            self.notify(f"Navegador: {action['cmd']}", True)
        elif action.get("teclas"):
            self._press_keys(action["teclas"])
        else:
            raise RuntimeError("«" + name + "» requiere la extensión del navegador conectada.")
