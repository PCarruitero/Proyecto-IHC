"""Diagnóstico independiente de cámara para GestuCam (no carga MediaPipe)."""
from __future__ import annotations

import platform
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "diagnostico_camara_resultados"
OUT.mkdir(exist_ok=True)


def get_backends():
    if platform.system() == "Windows":
        return [
            ("MSMF", cv2.CAP_MSMF),
            ("DSHOW", cv2.CAP_DSHOW),
            ("ANY", cv2.CAP_ANY),
        ]
    if platform.system() == "Darwin":
        return [("AVFOUNDATION", cv2.CAP_AVFOUNDATION), ("ANY", cv2.CAP_ANY)]
    return [("V4L2", cv2.CAP_V4L2), ("ANY", cv2.CAP_ANY)]


def valid_frame(frame) -> bool:
    return bool(
        isinstance(frame, np.ndarray)
        and frame.ndim == 3
        and frame.dtype == np.uint8
        and frame.shape[0] >= 120
        and frame.shape[1] >= 160
        and frame.shape[2] in (3, 4)
    )


def fourcc_text(value: float) -> str:
    try:
        code = int(value)
        return "".join(chr((code >> (8 * i)) & 0xFF) for i in range(4)).strip() or "desconocido"
    except Exception:
        return "desconocido"


def test_one(index: int, backend_name: str, backend: int, fmt_name: str, fmt_code: int | None):
    cap = None
    label = f"cam{index}_{backend_name}_{fmt_name}"
    try:
        cap = cv2.VideoCapture(index, backend)
        if cap is None or not cap.isOpened():
            print(f"[NO ABRE] {label}")
            return None

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_CONVERT_RGB, 1)
        if fmt_code is not None:
            cap.set(cv2.CAP_PROP_FOURCC, fmt_code)

        # Descarta los primeros fotogramas para permitir que el driver se estabilice.
        last = None
        valid_count = 0
        for _ in range(30):
            ok, frame = cap.read()
            if ok and valid_frame(frame):
                last = frame
                valid_count += 1
                if valid_count >= 8:
                    break
            else:
                valid_count = 0
                last = None
            time.sleep(0.03)

        if last is None or valid_count < 8:
            print(f"[SIN VIDEO ESTABLE] {label} · lecturas válidas: {valid_count}")
            return None

        h, w = last.shape[:2]
        mean = float(np.mean(last))
        std = float(np.std(last))
        filename = OUT / f"{label}.jpg"
        if not cv2.imwrite(str(filename), last):
            print(f"[NO GUARDA] {label}")
            return None

        actual_fourcc = fourcc_text(cap.get(cv2.CAP_PROP_FOURCC))
        fps = cap.get(cv2.CAP_PROP_FPS)
        try:
            actual_backend = cap.getBackendName()
        except Exception:
            actual_backend = backend_name

        print(
            f"[OK] {label} | backend={actual_backend} | tamaño={w}x{h} "
            f"| formato={actual_fourcc} | fps={fps:.1f} | media={mean:.1f} "
            f"| desviación={std:.1f} | archivo={filename.name}"
        )
        return (filename, label)
    except Exception as exc:
        print(f"[EXCEPCIÓN] {label}: {type(exc).__name__}: {exc}")
        return None
    finally:
        if cap is not None:
            cap.release()


def make_contact_sheet(results):
    if not results:
        return None
    tiles = []
    for filename, label in results:
        image = cv2.imread(str(filename))
        if image is None:
            continue
        image = cv2.resize(image, (320, 240))
        cv2.rectangle(image, (0, 0), (320, 30), (10, 20, 35), -1)
        cv2.putText(image, label, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(image)
    if not tiles:
        return None
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    canvas = np.zeros((rows * 240, cols * 320, 3), dtype=np.uint8)
    for i, tile in enumerate(tiles):
        y = (i // cols) * 240
        x = (i % cols) * 320
        canvas[y:y + 240, x:x + 320] = tile
    path = OUT / "RESUMEN_contact_sheet.jpg"
    cv2.imwrite(str(path), canvas)
    return path


def main():
    print("=" * 72)
    print("DIAGNÓSTICO DE CÁMARA GESTUCAM (sin MediaPipe)")
    print("=" * 72)
    print("Cierra GestuCam, Zoom, Meet, Teams y la aplicación Cámara antes de seguir.")
    print("Se probarán índices 0, 1 y 2 con los controladores disponibles.")
    print("Las capturas se guardarán en:", OUT)
    print("\nNo cierres esta ventana hasta que termine.\n")

    backends = get_backends()
    formats = [
        ("NATIVE", None),
        ("MJPG", cv2.VideoWriter_fourcc(*"MJPG")),
        ("YUY2", cv2.VideoWriter_fourcc(*"YUY2")),
    ]
    results = []
    for index in range(3):
        for backend_name, backend in backends:
            for fmt_name, fmt_code in formats:
                result = test_one(index, backend_name, backend, fmt_name, fmt_code)
                if result:
                    results.append(result)

    print("\n" + "=" * 72)
    if results:
        summary = make_contact_sheet(results)
        print(f"Pruebas que devolvieron imagen: {len(results)}")
        if summary:
            print("Resumen visual:", summary)
        print("Revisa las miniaturas: algunas pueden estar distorsionadas aunque OpenCV las acepte.")
    else:
        print("Ninguna combinación devolvió vídeo estable.")
        print("Comprueba permisos de Windows, cámara ocupada y conexión del dispositivo.")
    print("Carpeta de resultados:", OUT)
    print("=" * 72)
    input("Presiona ENTER para cerrar...")


if __name__ == "__main__":
    main()
