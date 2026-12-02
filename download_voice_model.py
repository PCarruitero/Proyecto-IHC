"""Descarga el modelo de voz en español de Vosk (≈40 MB) a models/."""
import sys
import zipfile
from pathlib import Path
from urllib.request import urlopen

URL = "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip"
MODELS = Path(__file__).resolve().parent / "models"


def main() -> None:
    MODELS.mkdir(exist_ok=True)
    target = MODELS / "vosk-model-small-es-0.42"
    if (target / "am").exists():
        print("El modelo de voz ya está instalado.")
        return
    zip_path = MODELS / "voz.zip.part"
    print("Descargando modelo de voz (~40 MB)...")
    with urlopen(URL, timeout=60) as response, zip_path.open("wb") as file:
        total = int(response.headers.get("Content-Length", "0"))
        done = 0
        while chunk := response.read(1024 * 256):
            file.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done * 100 // total}%", end="", flush=True)
    print("\nDescomprimiendo...")
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(MODELS)
    zip_path.unlink(missing_ok=True)
    print("Listo.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nNo se pudo descargar: {exc}")
        sys.exit(1)
