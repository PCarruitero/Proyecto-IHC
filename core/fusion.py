"""Intérprete multimodal: combina gestos y voz en decisiones.

Es lógica pura (sin Tkinter, cámara ni micrófono), así que se puede probar sola.
Combina las dos entradas de tres formas:
  1. Contexto:      el mismo gesto hace cosas distintas en YouTube, navegador o escritorio.
  2. Modos de voz:  decir "modo volumen" cambia lo que significan los gestos durante unos segundos.
  3. Confirmación:  las acciones marcadas con "confirmar" piden 👍 (sí) o ✊ (no).
"""
from __future__ import annotations

import time
import unicodedata
from dataclasses import dataclass
from typing import Callable, Optional


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar frases de voz de forma tolerante."""
    texto = unicodedata.normalize("NFD", texto.lower().strip())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


@dataclass
class Decision:
    kind: str                      # "accion" | "modo" | "pendiente" | "cancelado" | "ninguno"
    action: Optional[str] = None
    message: str = ""
    repeat: Optional[float] = None  # segundos entre repeticiones si el gesto se mantiene


class Interpreter:
    def __init__(self, config: dict, clock: Callable[[], float] = time.monotonic) -> None:
        self.config = config
        self.clock = clock
        self.mode: Optional[str] = None
        self.mode_until = 0.0
        self.pending: Optional[str] = None
        self.pending_until = 0.0
        self._voice = {
            ctx: {normalizar(phrase): target for phrase, target in phrases.items()}
            for ctx, phrases in config.get("voz", {}).items()
        }

    # --- estado visible para la interfaz ------------------------------------
    def active_mode(self) -> Optional[str]:
        self._expire()
        return self.mode

    def pending_action(self) -> Optional[str]:
        self._expire()
        return self.pending

    def vocabulary(self) -> list[str]:
        """Todas las frases de voz, tal como están escritas en el config (para la gramática de Vosk)."""
        phrases = {p for group in self.config.get("voz", {}).values() for p in group}
        return sorted(phrases)

    # --- gestos -------------------------------------------------------------
    def resolve_gesture(self, gesture: str, context: str) -> Decision:
        self._expire()

        if self.pending:
            if gesture == "Thumb_Up":
                action, self.pending = self.pending, None
                return self._action_decision(action, skip_confirm=True)
            if gesture == "Closed_Fist":
                self.pending = None
                return Decision("cancelado", message="Acción cancelada.")
            return Decision("ninguno", message="Esperando confirmación: 👍 sí / ✊ no.")

        action = None
        if self.mode:
            action = self.config["modos"][self.mode]["gestos"].get(gesture)
            if action:  # usar el modo lo mantiene vivo
                self.mode_until = self.clock() + self.config["modos"][self.mode]["duracion"]
        if action is None:
            action = self.config.get("gestos", {}).get(context, {}).get(gesture)
        if action is None:
            return Decision("ninguno", message=f"Sin acción para este gesto en «{context}».")
        return self._action_decision(action)

    # --- voz ----------------------------------------------------------------
    def resolve_voice(self, phrase: str, context: str) -> Decision:
        self._expire()
        key = normalizar(phrase)
        target = self._voice.get(context, {}).get(key) or self._voice.get("global", {}).get(key)
        if target is None:
            return Decision("ninguno", message=f"Comando de voz no reconocido: «{phrase}».")

        if target.startswith("modo:"):
            name = target.split(":", 1)[1]
            if name == "ninguno":
                self.mode = None
                return Decision("modo", message="Modo desactivado.")
            self.mode = name
            self.mode_until = self.clock() + self.config["modos"][name]["duracion"]
            return Decision("modo", message=f"Modo «{name}» activo: usa gestos durante "
                                            f"{self.config['modos'][name]['duracion']} s.")
        return self._action_decision(target)

    # --- internos -----------------------------------------------------------
    def _action_decision(self, action: str, skip_confirm: bool = False) -> Decision:
        definition = self.config["acciones"].get(action, {})
        if definition.get("confirmar") and not skip_confirm:
            self.pending = action
            self.pending_until = self.clock() + self.config.get("confirmacion", {}).get("duracion", 4)
            return Decision("pendiente", action, f"¿Confirmas «{action}»? 👍 sí / ✊ no")
        return Decision("accion", action, repeat=definition.get("repetir"))

    def _expire(self) -> None:
        now = self.clock()
        if self.mode and now > self.mode_until:
            self.mode = None
        if self.pending and now > self.pending_until:
            self.pending = None
