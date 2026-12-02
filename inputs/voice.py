"""Reconocimiento de voz local con Vosk (sin internet, solo comandos cerrados).

Usa una gramática con las frases del config.json: Vosk solo puede devolver esas frases
(o "[unk]"), lo que lo hace mucho más rápido y preciso que dictado libre.
"""
from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from typing import Callable, Optional

SAMPLE_RATE = 16000


def find_model(models_dir: Path) -> Optional[Path]:
    for candidate in sorted(models_dir.glob("vosk-model*")):
        if (candidate / "am").exists():
            return candidate
    return None


class VoiceListener:
    def __init__(self, models_dir: Path, phrases: list[str],
                 on_phrase: Callable[[str], None], on_error: Callable[[str], None]) -> None:
        self.models_dir, self.phrases = models_dir, phrases
        self.on_phrase, self.on_error = on_phrase, on_error
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._model = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        if self.running:
            return True
        try:
            import sounddevice  # noqa: F401
            import vosk
        except ImportError as exc:
            self.on_error(f"Falta instalar la voz: {exc.name}. Ejecuta: pip install vosk sounddevice")
            return False
        except OSError as exc:  # p. ej. sounddevice sin la biblioteca de audio del sistema
            self.on_error(f"No se pudo iniciar el audio: {exc}")
            return False
        model_path = find_model(self.models_dir)
        if model_path is None:
            self.on_error("Falta el modelo de voz. Ejecuta: python download_voice_model.py")
            return False
        if self._model is None:  # cargar el modelo tarda unos segundos; se hace una sola vez
            vosk.SetLogLevel(-1)
            self._model = vosk.Model(str(model_path))
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        import sounddevice as sd
        import vosk

        grammar = json.dumps(self.phrases + ["[unk]"], ensure_ascii=False)
        recognizer = vosk.KaldiRecognizer(self._model, SAMPLE_RATE, grammar)
        audio: "queue.Queue[bytes]" = queue.Queue()
        try:
            with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=4000, dtype="int16",
                                   channels=1, callback=lambda data, *_: audio.put(bytes(data))):
                while not self._stop.is_set():
                    try:
                        chunk = audio.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    if recognizer.AcceptWaveform(chunk):
                        text = json.loads(recognizer.Result()).get("text", "").strip()
                        if text and "[unk]" not in text:
                            self.on_phrase(text)
        except Exception as exc:  # micrófono ocupado, sin permiso, etc.
            self.on_error(f"Error de micrófono: {exc}")
