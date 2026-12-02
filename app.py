"""GestuCam - Prototipo de escritorio para controlar acciones mediante gestos.

Requiere: OpenCV, MediaPipe Tasks y Pillow.
La cámara y el reconocimiento se procesan localmente.
"""

from __future__ import annotations

import os
import platform
import queue
import shutil
import subprocess
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np
from PIL import Image, ImageTk

from core.actions import ActionRegistry
from core.context import ContextDetector
from core.fusion import Decision, Interpreter
from inputs.voice import VoiceListener
from integrations.browser_ws import BrowserBridge


APP_DIR = Path(__file__).resolve().parent
MODEL_PATH = APP_DIR / "models" / "gesture_recognizer.task"
CAPTURES_DIR = APP_DIR / "captures"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
    "gesture_recognizer/float16/1/gesture_recognizer.task"
)

# Colores de la interfaz
BG = "#0b1220"
PANEL = "#111e31"
PANEL_2 = "#17263b"
ACCENT = "#38bdf8"
TEXT = "#f1f5f9"
MUTED = "#9fb0c5"
GREEN = "#22c55e"
RED = "#ef4444"

# Conexiones de los 21 puntos de la mano de MediaPipe.
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]

GESTURE_INFO = {
    "Victory": ("✌️", "Signo de paz", "Tomar fotografía"),
    "Thumb_Up": ("👍", "Pulgar arriba", "Abrir calculadora"),
    "Pointing_Up": ("☝️", "Índice levantado", "Abrir bloc de notas"),
    "Open_Palm": ("✋", "Palma abierta", "Abrir carpeta de fotos"),
    "Closed_Fist": ("✊", "Puño cerrado", "Cancelar fotografía pendiente"),
    "Thumb_Down": ("👎", "Pulgar abajo", "Según el contexto"),
}

HOLD_SECONDS = 0.75
NEUTRAL_SECONDS = 0.45
GESTURE_COOLDOWN = 1.5
PHOTO_COUNTDOWN_SECONDS = 3
MIN_GESTURE_SCORE = 0.62


def download_model(destination: Path) -> None:
    """Descarga el modelo oficial solo cuando todavía no está en el proyecto."""
    from urllib.request import urlopen

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    try:
        with urlopen(MODEL_URL, timeout=45) as response, temporary.open("wb") as file:
            total = int(response.headers.get("Content-Length", "0"))
            downloaded = 0
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                file.write(chunk)
                downloaded += len(chunk)
                if total:
                    percent = downloaded * 100 // total
                    print(f"\rDescargando modelo: {percent}%", end="", flush=True)
        if not temporary.exists() or temporary.stat().st_size < 1_000_000:
            raise RuntimeError("El archivo descargado parece incompleto.")
        temporary.replace(destination)
        print("\nModelo descargado correctamente.")
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def open_path(path: Path) -> None:
    """Abre una carpeta o archivo con la aplicación predeterminada del sistema."""
    system = platform.system()
    if system == "Windows":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class GestuCamApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("GestuCam | Control por gestos")
        self.root.geometry("1180x760")
        self.root.minsize(980, 680)
        self.root.configure(bg=BG)

        CAPTURES_DIR.mkdir(parents=True, exist_ok=True)

        self.camera: Optional[cv2.VideoCapture] = None
        self.camera_backend_name = ""
        self.camera_index_var = tk.StringVar(value="0")
        self.recognizer = None
        self.camera_running = False
        self.gesture_control_enabled = False
        self.latest_frame: Optional[np.ndarray] = None
        self.photo_reference = None
        self.frame_timestamp = 0

        self.current_gesture = "None"
        self.candidate_gesture = "None"
        self.candidate_since = 0.0
        self.neutral_since: Optional[float] = None
        self.gesture_armed = True
        self.last_action_time = 0.0

        self.pending_capture = False
        self.capture_due_at = 0.0
        self.countdown_after_id = None
        self.last_action_text = "Esperando una acción"

        # Acciones configurables (config.json) y detección de contexto
        self.actions = ActionRegistry(
            APP_DIR / "config.json", APP_DIR,
            notify=lambda text, ok: self._set_action(text, GREEN if ok else RED),
        )
        self.context = ContextDetector(self.actions.config)
        self.actions.register("tomar_foto", self.schedule_photo)
        self.actions.register("cancelar_foto", self._cancel_or_notice)

        # Fase 2 y 3: fusión, puente con el navegador y voz
        self.interpreter = Interpreter(self.actions.config)
        self.bridge = BrowserBridge()
        self.bridge_ok = self.bridge.start()
        self.actions.bridge = self.bridge
        self.repeat_gesture: Optional[str] = None
        self.repeat_interval: Optional[float] = None
        self.voice_queue: "queue.Queue[tuple[str, str]]" = queue.Queue()
        self.voice = VoiceListener(
            APP_DIR / "models", self.interpreter.vocabulary(),
            on_phrase=lambda text: self.voice_queue.put(("frase", text)),
            on_error=lambda text: self.voice_queue.put(("error", text)),
        )

        self._configure_styles()
        self._build_interface()
        self._refresh_clock()
        self._poll_voice()
        self._refresh_bridge_status()
        self.root.protocol("WM_DELETE_WINDOW", self.close_app)

    def _configure_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Status.Horizontal.TProgressbar",
            troughcolor=PANEL_2,
            background=ACCENT,
            bordercolor=PANEL_2,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
        )

    def _build_interface(self) -> None:
        # Encabezado
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=24, pady=(18, 12))

        brand = tk.Frame(header, bg=BG)
        brand.pack(side="left")
        tk.Label(
            brand, text="GESTUCAM", bg=BG, fg=ACCENT,
            font=("Segoe UI", 23, "bold")
        ).pack(anchor="w")
        tk.Label(
            brand, text="INTERACCIÓN HUMANO-COMPUTADOR · CONTROL POR GESTOS",
            bg=BG, fg=MUTED, font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", pady=(1, 0))

        self.camera_badge = tk.Label(
            header, text="●  CÁMARA DESCONECTADA", bg=PANEL_2, fg=MUTED,
            font=("Segoe UI", 9, "bold"), padx=14, pady=9
        )
        self.camera_badge.pack(side="right", pady=5)

        # Zona principal
        content = tk.Frame(self.root, bg=BG)
        content.pack(fill="both", expand=True, padx=24, pady=8)
        content.grid_columnconfigure(0, weight=7)
        content.grid_columnconfigure(1, weight=4)
        content.grid_rowconfigure(0, weight=1)

        # Panel de cámara
        camera_panel = tk.Frame(content, bg=PANEL, highlightthickness=1, highlightbackground="#24364e")
        camera_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        camera_panel.grid_rowconfigure(1, weight=1)
        camera_panel.grid_columnconfigure(0, weight=1)

        camera_top = tk.Frame(camera_panel, bg=PANEL)
        camera_top.grid(row=0, column=0, sticky="ew", padx=16, pady=13)
        tk.Label(
            camera_top, text="VISTA DE CÁMARA", bg=PANEL, fg=TEXT,
            font=("Segoe UI", 11, "bold")
        ).pack(side="left")
        tk.Label(
            camera_top, text="Procesamiento local", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(side="right")

        self.video_label = tk.Label(
            camera_panel, text="\n\nCámara inactiva\n\nPresiona 'Iniciar cámara' para comenzar",
            bg="#070d17", fg=MUTED, font=("Segoe UI", 13), justify="center"
        )
        self.video_label.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 12))

        camera_controls = tk.Frame(camera_panel, bg=PANEL)
        camera_controls.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 8))
        self.start_button = self._button(camera_controls, "▶  Iniciar cámara", self.start_camera, ACCENT, BG)
        self.start_button.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.stop_button = self._button(camera_controls, "■  Detener", self.stop_camera, "#334155", TEXT)
        self.stop_button.pack(side="left", fill="x", expand=True, padx=6)
        self.capture_button = self._button(camera_controls, "📷  Foto", self.capture_photo, "#1d4ed8", TEXT)
        self.capture_button.pack(side="left", fill="x", expand=True, padx=(6, 0))

        camera_mode_row = tk.Frame(camera_panel, bg=PANEL)
        camera_mode_row.grid(row=3, column=0, sticky="ew", padx=15, pady=(0, 12))
        tk.Label(
            camera_mode_row, text="Cámara:", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(side="left", padx=(0, 6))
        self.camera_index_combo = ttk.Combobox(
            camera_mode_row, textvariable=self.camera_index_var,
            values=["0", "1", "2", "3"], state="readonly", width=4
        )
        self.camera_index_combo.pack(side="left", padx=(0, 14))
        tk.Label(
            camera_mode_row, text="Método:", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9)
        ).pack(side="left", padx=(0, 6))
        self.camera_mode_var = tk.StringVar(value="Automático")
        self.camera_mode_combo = ttk.Combobox(
            camera_mode_row,
            textvariable=self.camera_mode_var,
            values=[
                "Automático", "Media Foundation", "DirectShow",
                "Media Foundation · 640×480", "DirectShow · 640×480",
                "Media Foundation · MJPG", "DirectShow · MJPG",
                "Media Foundation · YUY2", "DirectShow · YUY2",
            ],
            state="readonly",
            width=27,
        )
        self.camera_mode_combo.pack(side="left", fill="x", expand=True)

        # Panel lateral
        side = tk.Frame(content, bg=BG)
        side.grid(row=0, column=1, sticky="nsew")
        side.grid_columnconfigure(0, weight=1)

        detected_panel = tk.Frame(side, bg=PANEL, highlightthickness=1, highlightbackground="#24364e")
        detected_panel.pack(fill="x", pady=(0, 10))
        tk.Label(
            detected_panel, text="GESTO DETECTADO", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", padx=15, pady=(13, 3))
        self.gesture_icon = tk.Label(
            detected_panel, text="✋", bg=PANEL, fg=TEXT, font=("Segoe UI Emoji", 38)
        )
        self.gesture_icon.pack(pady=(0, 0))
        self.gesture_name = tk.Label(
            detected_panel, text="Sin detectar", bg=PANEL, fg=TEXT,
            font=("Segoe UI", 14, "bold")
        )
        self.gesture_name.pack(pady=(0, 3))
        self.gesture_score = tk.Label(
            detected_panel, text="Confianza: --", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9)
        )
        self.gesture_score.pack(pady=(0, 12))

        action_panel = tk.Frame(side, bg=PANEL, highlightthickness=1, highlightbackground="#24364e")
        action_panel.pack(fill="x", pady=(0, 10))
        tk.Label(
            action_panel, text="ESTADO DE LA ACCIÓN", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", padx=15, pady=(12, 5))
        self.action_status = tk.Label(
            action_panel, text="Esperando una acción", bg=PANEL, fg=ACCENT,
            font=("Segoe UI", 11, "bold"), wraplength=300, justify="left"
        )
        self.action_status.pack(anchor="w", padx=15, pady=(0, 13))

        # Activación de gestos
        control_panel = tk.Frame(side, bg=PANEL, highlightthickness=1, highlightbackground="#24364e")
        control_panel.pack(fill="x", pady=(0, 10))
        tk.Label(
            control_panel, text="CONTROL GESTUAL", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", padx=15, pady=(12, 6))
        self.gesture_toggle_button = self._button(
            control_panel, "Activar control gestual", self.toggle_gesture_control,
            GREEN, "#062b18"
        )
        self.gesture_toggle_button.pack(fill="x", padx=13, pady=(0, 8))
        self.gesture_toggle_button.configure(state="disabled")
        self.control_hint = tk.Label(
            control_panel, text="Primero inicia la cámara.", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 8), wraplength=300, justify="left"
        )
        self.control_hint.pack(anchor="w", padx=15, pady=(0, 8))

        self.voice_button = self._button(
            control_panel, "🎙  Activar voz", self.toggle_voice, "#7c3aed", TEXT
        )
        self.voice_button.pack(fill="x", padx=13, pady=(0, 6))
        self.voice_hint = tk.Label(
            control_panel, text="La voz funciona sin cámara. Ej.: «modo volumen», «siguiente video».",
            bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=300, justify="left"
        )
        self.voice_hint.pack(anchor="w", padx=15, pady=(0, 4))
        self.bridge_label = tk.Label(
            control_panel, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 8),
            wraplength=300, justify="left"
        )
        self.bridge_label.pack(anchor="w", padx=15, pady=(0, 12))

        # Lista de gestos
        guide_panel = tk.Frame(side, bg=PANEL, highlightthickness=1, highlightbackground="#24364e")
        guide_panel.pack(fill="both", expand=True)
        tk.Label(
            guide_panel, text="GESTOS DISPONIBLES", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9, "bold")
        ).pack(anchor="w", padx=15, pady=(12, 7))

        guide_items = [
            ("✌️", "Signo de paz", "Tomar foto en 3 segundos"),
            ("👍", "Pulgar arriba", "Abrir calculadora"),
            ("☝️", "Índice levantado", "Abrir bloc de notas"),
            ("✋", "Palma abierta", "Abrir carpeta de fotos"),
            ("✊", "Puño cerrado", "Cancelar foto pendiente"),
        ]
        for icon, title, action in guide_items:
            row = tk.Frame(guide_panel, bg=PANEL)
            row.pack(fill="x", padx=13, pady=3)
            tk.Label(row, text=icon, bg=PANEL, fg=TEXT, font=("Segoe UI Emoji", 17), width=3).pack(side="left")
            labels = tk.Frame(row, bg=PANEL)
            labels.pack(side="left", fill="x", expand=True)
            tk.Label(labels, text=title, bg=PANEL, fg=TEXT, font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Label(labels, text=action, bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")

        # Pie
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill="x", padx=24, pady=(2, 15))
        self.footer_status = tk.Label(
            footer, text="Listo. Inicia la cámara para comenzar.", bg=BG, fg=MUTED,
            font=("Segoe UI", 9), anchor="w"
        )
        self.footer_status.pack(side="left")
        tk.Label(
            footer, text="GestuCam · Prototipo académico IHC", bg=BG, fg="#64748b",
            font=("Segoe UI", 8)
        ).pack(side="right")

    @staticmethod
    def _button(parent, text, command, background, foreground):
        return tk.Button(
            parent, text=text, command=command, bg=background, fg=foreground,
            activebackground=background, activeforeground=foreground,
            relief="flat", bd=0, padx=12, pady=10,
            font=("Segoe UI", 9, "bold"), cursor="hand2", disabledforeground="#64748b"
        )

    def _set_status(self, text: str, color: str = MUTED) -> None:
        self.footer_status.configure(text=text, fg=color)

    def _set_action(self, text: str, color: str = ACCENT) -> None:
        self.last_action_text = text
        self.action_status.configure(text=text, fg=color)

    def _refresh_clock(self) -> None:
        if self.root.winfo_exists():
            self.root.after(1000, self._refresh_clock)

    def start_camera(self) -> None:
        if self.camera_running:
            return

        self._set_status("Probando la cámara seleccionada...", ACCENT)
        self.root.update_idletasks()

        try:
            # Abrimos primero la cámara. Así, si falla, no se confunde el
            # diagnóstico con los mensajes informativos de MediaPipe.
            camera_index = int(self.camera_index_var.get())
            self.camera, self.camera_backend_name = self._open_camera_robustly(
                camera_index, self.camera_mode_var.get()
            )
            if self.camera is None:
                raise RuntimeError("No se pudo abrir la cámara seleccionada.")

            if not MODEL_PATH.exists():
                self._set_status("Descargando el modelo de reconocimiento (solo la primera vez)...", ACCENT)
                self.root.update_idletasks()
                download_model(MODEL_PATH)

            if self.recognizer is None:
                base_options = mp.tasks.BaseOptions(model_asset_path=str(MODEL_PATH))
                options = mp.tasks.vision.GestureRecognizerOptions(
                    base_options=base_options,
                    running_mode=mp.tasks.vision.RunningMode.VIDEO,
                    num_hands=1,
                    min_hand_detection_confidence=0.55,
                    min_hand_presence_confidence=0.55,
                    min_tracking_confidence=0.55,
                )
                self.recognizer = mp.tasks.vision.GestureRecognizer.create_from_options(options)

            self.camera_running = True
            self.frame_timestamp = 0
            self.camera_badge.configure(text=f"●  CÁMARA {camera_index} ACTIVA", bg="#123524", fg="#86efac")
            self.gesture_toggle_button.configure(state="normal")
            self.start_button.configure(state="disabled")
            self.camera_mode_combo.configure(state="disabled")
            self.camera_index_combo.configure(state="disabled")
            self._set_status(
                f"Cámara {camera_index} activa. Backend: {self.camera_backend_name}.", GREEN
            )
            self._camera_tick()
        except Exception as exc:
            if self.camera is not None:
                self.camera.release()
                self.camera = None
            self.camera_running = False
            self.start_button.configure(state="normal")
            self.camera_mode_combo.configure(state="readonly")
            self.camera_index_combo.configure(state="readonly")
            self._set_status("No se pudo iniciar la cámara.", RED)
            messagebox.showerror("Error al iniciar GestuCam", str(exc))

    @staticmethod
    def _valid_camera_frame(frame: Optional[np.ndarray]) -> bool:
        """Comprueba que OpenCV haya devuelto un fotograma utilizable."""
        return bool(
            isinstance(frame, np.ndarray)
            and frame.ndim == 3
            and frame.shape[0] >= 120
            and frame.shape[1] >= 160
            and frame.shape[2] in (3, 4)
            and frame.dtype == np.uint8
            and frame.size > 0
        )

    def _open_camera_robustly(
        self, camera_index: int = 0, selected_mode: str = "Automático"
    ) -> tuple[Optional[cv2.VideoCapture], str]:
        """Abre la cámara usando un backend/formato seleccionable.

        El formato nativo se prueba primero. No se fuerza MJPEG porque algunos
        controladores generan artefactos con ese modo. El usuario puede cambiar
        el método en la interfaz si la imagen aparece con bandas o ruido.
        """
        yuy2 = cv2.VideoWriter_fourcc(*"YUY2")
        mjpg = cv2.VideoWriter_fourcc(*"MJPG")
        windows_attempts = [
            ("Media Foundation", cv2.CAP_MSMF, None, None),
            ("DirectShow", cv2.CAP_DSHOW, None, None),
            ("Media Foundation · 640×480", cv2.CAP_MSMF, None, (640, 480)),
            ("DirectShow · 640×480", cv2.CAP_DSHOW, None, (640, 480)),
            ("Media Foundation · MJPG", cv2.CAP_MSMF, mjpg, (640, 480)),
            ("DirectShow · MJPG", cv2.CAP_DSHOW, mjpg, (640, 480)),
            ("Media Foundation · YUY2", cv2.CAP_MSMF, yuy2, (640, 480)),
            ("DirectShow · YUY2", cv2.CAP_DSHOW, yuy2, (640, 480)),
            ("Automático", cv2.CAP_ANY, None, None),
        ]

        if platform.system() == "Windows":
            if selected_mode == "Automático":
                attempts = windows_attempts
            else:
                attempts = [item for item in windows_attempts if item[0] == selected_mode]
        else:
            attempts = [("Automático", cv2.CAP_ANY, None, None)]

        if not attempts:
            raise RuntimeError(f"Método de cámara no reconocido: {selected_mode}")

        errors: list[str] = []
        for backend_name, backend, fourcc, resolution in attempts:
            candidate = None
            try:
                candidate = cv2.VideoCapture(camera_index, backend)
                if candidate is None or not candidate.isOpened():
                    errors.append(f"{backend_name}: no se pudo abrir")
                    if candidate is not None:
                        candidate.release()
                    continue

                # OpenCV entrega BGR de forma predeterminada. Solo se cambia
                # el FOURCC/resolución en los modos alternativos seleccionados.
                if fourcc is not None:
                    candidate.set(cv2.CAP_PROP_FOURCC, fourcc)
                if resolution is not None:
                    candidate.set(cv2.CAP_PROP_FRAME_WIDTH, resolution[0])
                    candidate.set(cv2.CAP_PROP_FRAME_HEIGHT, resolution[1])
                try:
                    candidate.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    candidate.set(cv2.CAP_PROP_CONVERT_RGB, 1)
                except Exception:
                    pass

                # Algunos controladores entregan los primeros fotogramas
                # incompletos mientras negocian resolución/formato. Se deja
                # estabilizar la cámara y se exigen varias lecturas válidas.
                valid_frames = 0
                last_frame = None
                for _ in range(24):
                    ok, frame = candidate.read()
                    if ok and self._valid_camera_frame(frame):
                        valid_frames += 1
                        last_frame = frame
                        if valid_frames >= 5:
                            break
                    else:
                        valid_frames = 0
                        last_frame = None

                if valid_frames < 5 or last_frame is None:
                    errors.append(f"{backend_name}: no entregó 5 fotogramas estables")
                    candidate.release()
                    continue

                return candidate, backend_name

            except Exception as exc:
                errors.append(f"{backend_name}: {exc}")
                if candidate is not None:
                    candidate.release()

        detail = "\n".join(errors) if errors else "No se detectaron backends disponibles."
        self._set_status("No se pudo inicializar el método de cámara seleccionado.", RED)
        raise RuntimeError(
            "No se pudo obtener una imagen con el método seleccionado.\n\n" + detail
        )

    def stop_camera(self) -> None:
        if self.countdown_after_id is not None:
            self.root.after_cancel(self.countdown_after_id)
            self.countdown_after_id = None
        self.pending_capture = False
        self.camera_running = False
        self.gesture_control_enabled = False

        if self.camera is not None:
            self.camera.release()
            self.camera = None
        self.gesture_toggle_button.configure(state="disabled", text="Activar control gestual", bg=GREEN, fg="#062b18")
        self.start_button.configure(state="normal")
        self.camera_mode_combo.configure(state="readonly")
        self.camera_index_combo.configure(state="readonly")
        self.camera_backend_name = ""
        self.camera_badge.configure(text="●  CÁMARA DESCONECTADA", bg=PANEL_2, fg=MUTED)
        self.control_hint.configure(text="Primero inicia la cámara.")
        self.video_label.configure(
            image="", text="\n\nCámara inactiva\n\nPresiona 'Iniciar cámara' para comenzar",
            bg="#070d17", fg=MUTED
        )
        self.video_label.image = None
        self.photo_reference = None
        self.latest_frame = None
        self._show_gesture("None", 0.0)
        self._set_action("Esperando una acción", ACCENT)
        self._set_status("Cámara detenida.", MUTED)

    def toggle_gesture_control(self) -> None:
        if not self.camera_running:
            return
        self.gesture_control_enabled = not self.gesture_control_enabled
        self._reset_gesture_state()
        if self.gesture_control_enabled:
            self.gesture_toggle_button.configure(
                text="Pausar control gestual", bg="#f59e0b", fg="#321b00"
            )
            self.control_hint.configure(text="Control activo. Mantén un gesto estable durante un momento.")
            self._set_status("Control gestual activado.", GREEN)
            self._set_action("Reconocimiento de gestos activado", GREEN)
        else:
            self.gesture_toggle_button.configure(
                text="Activar control gestual", bg=GREEN, fg="#062b18"
            )
            self.control_hint.configure(text="La cámara sigue activa, pero los gestos no ejecutarán acciones.")
            self._set_status("Control gestual pausado. La cámara sigue encendida.", MUTED)
            self._set_action("Control gestual pausado", MUTED)

    def _reset_gesture_state(self) -> None:
        self.current_gesture = "None"
        self.candidate_gesture = "None"
        self.candidate_since = 0.0
        self.neutral_since = None
        self.gesture_armed = True

    def _camera_tick(self) -> None:
        if not self.camera_running or self.camera is None:
            return
        try:
            ok, frame = self.camera.read()
            if not ok or not self._valid_camera_frame(frame):
                self._set_status(
                    f"El backend {self.camera_backend_name} dejó de entregar imágenes válidas.", RED
                )
                self.root.after(100, self._camera_tick)
                return

            if frame.shape[2] == 4:
                frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
            frame = np.ascontiguousarray(frame)
            frame = cv2.flip(frame, 1)
            self.latest_frame = frame.copy()
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb_frame = np.ascontiguousarray(rgb_frame)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
            now_ms = int(time.monotonic() * 1000)
            self.frame_timestamp = max(now_ms, self.frame_timestamp + 1)
            result = self.recognizer.recognize_for_video(mp_image, self.frame_timestamp)

            gesture, score = self._read_gesture(result)
            self._show_gesture(gesture, score)
            self._draw_landmarks(frame, result)

            if self.gesture_control_enabled:
                self._process_gesture(gesture, score)

            if self.pending_capture:
                remaining = max(0, int(self.capture_due_at - time.time() + 0.999))
                cv2.putText(
                    frame, f"FOTO EN {remaining}", (18, 42), cv2.FONT_HERSHEY_SIMPLEX,
                    0.9, (56, 189, 248), 2, cv2.LINE_AA
                )

            mode = self.interpreter.active_mode()
            if mode:
                cv2.putText(frame, f"MODO {mode.upper()}", (18, 82), cv2.FONT_HERSHEY_SIMPLEX,
                            0.8, (74, 222, 128), 2, cv2.LINE_AA)
            if self.interpreter.pending_action():
                cv2.putText(frame, "CONFIRMAR: pulgar arriba = si / puno = no", (18, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 200, 255), 2, cv2.LINE_AA)

            self._render_frame(frame)
        except Exception as exc:
            self._set_status(f"Error durante el reconocimiento: {exc}", RED)
            self.stop_camera()
            messagebox.showerror("Error de cámara", str(exc))
            return

        self.root.after(15, self._camera_tick)

    @staticmethod
    def _read_gesture(result) -> tuple[str, float]:
        if not result.gestures or not result.gestures[0]:
            return "None", 0.0
        category = result.gestures[0][0]
        gesture = category.category_name or "None"
        score = float(category.score)
        if score < MIN_GESTURE_SCORE:
            return "None", score
        return gesture, score

    def _draw_landmarks(self, frame: np.ndarray, result) -> None:
        if not result.hand_landmarks:
            return
        height, width = frame.shape[:2]
        for hand in result.hand_landmarks:
            points = [
                (int(point.x * width), int(point.y * height))
                for point in hand
            ]
            for start, end in HAND_CONNECTIONS:
                cv2.line(frame, points[start], points[end], (56, 189, 248), 2, cv2.LINE_AA)
            for point in points:
                cv2.circle(frame, point, 4, (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(frame, point, 2, (14, 165, 233), -1, cv2.LINE_AA)

    def _show_gesture(self, gesture: str, score: float) -> None:
        if gesture in GESTURE_INFO:
            icon, name, _ = GESTURE_INFO[gesture]
            self.gesture_icon.configure(text=icon)
            self.gesture_name.configure(text=name)
            self.gesture_score.configure(text=f"Confianza: {score * 100:.0f}%")
        else:
            self.gesture_icon.configure(text="✋")
            self.gesture_name.configure(text="Sin detectar")
            self.gesture_score.configure(text="Confianza: --" if score <= 0 else f"Confianza baja: {score * 100:.0f}%")

    def _process_gesture(self, gesture: str, score: float) -> None:
        now = time.monotonic()

        # El puño puede cancelar la cuenta regresiva aunque otra acción haya sido ejecutada.
        if self.pending_capture and gesture == "Closed_Fist":
            if self.candidate_gesture != gesture:
                self.candidate_gesture = gesture
                self.candidate_since = now
            elif now - self.candidate_since >= 0.35:
                self.cancel_capture()
                # No volver a disparar la acción mientras el usuario mantenga el puño.
                self.gesture_armed = False
                self.candidate_gesture = "Closed_Fist"
                self.candidate_since = now
                self.neutral_since = None
            return

        if gesture == "None":
            if self.neutral_since is None:
                self.neutral_since = now
            elif now - self.neutral_since >= NEUTRAL_SECONDS:
                self.gesture_armed = True
                self.repeat_interval = None
                self.candidate_gesture = "None"
                self.candidate_since = 0.0
            return

        self.neutral_since = None
        if gesture != self.candidate_gesture:
            self.candidate_gesture = gesture
            self.candidate_since = now
            self.repeat_interval = None
            return

        # Gestos "continuos" (scroll, volumen, velocidad): se repiten mientras se mantienen.
        if (not self.gesture_armed and self.repeat_interval
                and gesture == self.repeat_gesture
                and now - self.last_action_time >= self.repeat_interval):
            self.last_action_time = now
            self._execute_gesture(gesture, repeating=True)
            return

        if not self.gesture_armed:
            return
        if now - self.candidate_since < HOLD_SECONDS:
            return
        if now - self.last_action_time < GESTURE_COOLDOWN:
            return

        self.gesture_armed = False
        self.last_action_time = now
        self._execute_gesture(gesture)

    def _execute_gesture(self, gesture: str, repeating: bool = False) -> None:
        context = self.context.detect()
        decision = self.interpreter.resolve_gesture(gesture, context)
        self.repeat_gesture = gesture
        self.repeat_interval = decision.repeat if decision.kind == "accion" else None
        if not repeating:
            self._set_status(f"Gesto en «{context}»", ACCENT)
        self._apply_decision(decision)

    def _apply_decision(self, decision: Decision) -> None:
        if decision.kind == "accion" and decision.action:
            self.actions.run(decision.action)
        elif decision.kind in ("modo", "pendiente"):
            self._set_action(decision.message, ACCENT)
        else:
            self._set_action(decision.message, MUTED)

    # --- Voz (Fase 3) -------------------------------------------------------
    def toggle_voice(self) -> None:
        if self.voice.running:
            self.voice.stop()
            self.voice_button.configure(text="🎙  Activar voz", bg="#7c3aed")
            self._set_action("Voz desactivada", MUTED)
            return
        self._set_action("Cargando modelo de voz… (la primera vez tarda unos segundos)", MUTED)
        self.root.update_idletasks()
        if self.voice.start():
            self.voice_button.configure(text="🎙  Escuchando… (clic para detener)", bg=RED)
            self._set_action("Voz activa. Di un comando.", GREEN)

    def _poll_voice(self) -> None:
        """Las frases llegan desde otro hilo; Tkinter solo se toca desde este hilo."""
        try:
            while True:
                kind, text = self.voice_queue.get_nowait()
                if kind == "error":
                    self.voice_button.configure(text="🎙  Activar voz", bg="#7c3aed")
                    self._set_action(text, RED)
                else:
                    context = self.context.detect()
                    self._set_status(f"🎙 «{text}» en «{context}»", ACCENT)
                    self._apply_decision(self.interpreter.resolve_voice(text, context))
        except queue.Empty:
            pass
        self.root.after(100, self._poll_voice)

    def _refresh_bridge_status(self) -> None:
        if not self.bridge_ok:
            text, color = f"Extensión: no disponible. {self.bridge.error or ''}", RED
        elif self.bridge.connected:
            text, color = "Extensión del navegador: conectada ✔", GREEN
        else:
            text, color = "Extensión del navegador: esperando conexión (se usan atajos de teclado).", MUTED
        self.bridge_label.configure(text=text, fg=color)
        self.root.after(2000, self._refresh_bridge_status)

    def _cancel_or_notice(self) -> None:
        if self.pending_capture:
            self.cancel_capture()
        else:
            self._set_action("No hay una fotografía pendiente que cancelar.", MUTED)

    def schedule_photo(self) -> None:
        if self.pending_capture:
            self._set_action("Ya hay una fotografía programada.", MUTED)
            return
        self.pending_capture = True
        self.capture_due_at = time.time() + PHOTO_COUNTDOWN_SECONDS
        self._set_action("Fotografía en 3 segundos. Haz un puño para cancelar.", ACCENT)
        self._set_status("Cuenta regresiva para tomar fotografía.", ACCENT)
        self._photo_countdown_tick()

    def _photo_countdown_tick(self) -> None:
        if not self.pending_capture:
            return
        remaining = self.capture_due_at - time.time()
        if remaining <= 0:
            self.pending_capture = False
            self.countdown_after_id = None
            self.capture_photo()
            return
        shown = max(1, int(remaining + 0.999))
        self._set_action(f"Fotografía en {shown}... (puño para cancelar)", ACCENT)
        self.countdown_after_id = self.root.after(100, self._photo_countdown_tick)

    def cancel_capture(self) -> None:
        if not self.pending_capture:
            return
        self.pending_capture = False
        if self.countdown_after_id is not None:
            self.root.after_cancel(self.countdown_after_id)
            self.countdown_after_id = None
        self._set_action("Fotografía cancelada.", GREEN)
        self._set_status("La cuenta regresiva fue cancelada mediante un gesto.", GREEN)

    def capture_photo(self) -> None:
        if self.latest_frame is None:
            self._set_action("Primero inicia la cámara.", RED)
            return
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        milliseconds = int(time.time() * 1000) % 1000
        filename = CAPTURES_DIR / f"gestucam_{timestamp}_{milliseconds:03d}.jpg"
        success = cv2.imwrite(str(filename), self.latest_frame)
        if success:
            self._set_action(f"Fotografía guardada: {filename.name}", GREEN)
            self._set_status(f"Foto guardada en {filename}", GREEN)
        else:
            self._set_action("No se pudo guardar la fotografía.", RED)

    def launch_calculator(self) -> None:
        try:
            system = platform.system()
            if system == "Windows":
                subprocess.Popen(["calc.exe"])
            elif system == "Darwin":
                subprocess.Popen(["open", "-a", "Calculator"])
            else:
                self._launch_first_available(["gnome-calculator", "kcalc", "galculator", "xcalc"])
            self._set_action("Calculadora abierta.", GREEN)
            self._set_status("Acción ejecutada: abrir calculadora.", GREEN)
        except Exception as exc:
            self._show_action_error("No se pudo abrir la calculadora", exc)

    def launch_text_editor(self) -> None:
        try:
            system = platform.system()
            if system == "Windows":
                subprocess.Popen(["notepad.exe"])
            elif system == "Darwin":
                subprocess.Popen(["open", "-a", "TextEdit"])
            else:
                self._launch_first_available(["gedit", "mousepad", "xed", "kate", "leafpad"])
            self._set_action("Bloc de notas abierto.", GREEN)
            self._set_status("Acción ejecutada: abrir bloc de notas.", GREEN)
        except Exception as exc:
            self._show_action_error("No se pudo abrir el editor de texto", exc)

    @staticmethod
    def _launch_first_available(candidates: list[str]) -> None:
        for command in candidates:
            executable = shutil.which(command)
            if executable:
                subprocess.Popen([executable])
                return
        raise RuntimeError(
            "No se encontró una calculadora o editor de texto compatible. Instala una aplicación de escritorio."
        )

    def open_captures_folder(self) -> None:
        try:
            CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
            open_path(CAPTURES_DIR)
            self._set_action("Carpeta de fotografías abierta.", GREEN)
            self._set_status("Acción ejecutada: abrir carpeta de fotografías.", GREEN)
        except Exception as exc:
            self._show_action_error("No se pudo abrir la carpeta de fotografías", exc)

    def _show_action_error(self, title: str, exc: Exception) -> None:
        self._set_action(f"Error: {exc}", RED)
        self._set_status(title, RED)

    def _render_frame(self, frame: np.ndarray) -> None:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        image.thumbnail((760, 520), Image.Resampling.LANCZOS)
        self.photo_reference = ImageTk.PhotoImage(image=image)
        self.video_label.configure(image=self.photo_reference, text="", bg="#070d17")
        self.video_label.image = self.photo_reference

    def close_app(self) -> None:
        self.voice.stop()
        self.bridge.stop()
        self.stop_camera()
        if self.recognizer is not None:
            try:
                self.recognizer.close()
            except Exception:
                pass
            self.recognizer = None
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    app = GestuCamApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
