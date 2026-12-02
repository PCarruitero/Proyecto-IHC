"""Descarga el modelo oficial de MediaPipe usado por GestuCam."""
from pathlib import Path
from urllib.request import urlopen

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "gesture_recognizer.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/gesture_recognizer/"
    "gesture_recognizer/float16/1/gesture_recognizer.task"
)


def main() -> None:
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1_000_000:
        print(f"El modelo ya está instalado: {MODEL_PATH}")
        return
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MODEL_PATH.with_suffix(".task.part")
    print("Descargando el modelo oficial de MediaPipe...")
    try:
        with urlopen(MODEL_URL, timeout=60) as response, temporary.open("wb") as output:
            total = int(response.headers.get("Content-Length", "0"))
            received = 0
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                received += len(chunk)
                if total:
                    print(f"\r{received * 100 // total}%", end="", flush=True)
        if temporary.stat().st_size < 1_000_000:
            raise RuntimeError("El modelo descargado está incompleto.")
        temporary.replace(MODEL_PATH)
        print(f"\nModelo instalado correctamente en: {MODEL_PATH}")
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        raise SystemExit(
            "No se pudo descargar el modelo. Comprueba tu conexión a Internet y vuelve a ejecutar este archivo.\n"
            f"Detalle: {exc}"
        )


if __name__ == "__main__":
    main()
