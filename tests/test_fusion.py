import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.fusion import Interpreter, normalizar

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text(encoding="utf-8"))

class Reloj:
    t = 0.0
    def __call__(self): return self.t

def nuevo():
    reloj = Reloj()
    return Interpreter(CONFIG, reloj), reloj

def test_contexto():
    i, _ = nuevo()
    assert i.resolve_gesture("Pointing_Up", "youtube").action == "yt_velocidad_mas"
    assert i.resolve_gesture("Pointing_Up", "escritorio").action == "abrir_bloc_notas"
    assert i.resolve_gesture("Thumb_Down", "escritorio").kind == "ninguno"

def test_repeticion_declarada():
    i, _ = nuevo()
    assert i.resolve_gesture("Pointing_Up", "navegador").repeat == 0.25

def test_modo_de_voz_y_expiracion():
    i, r = nuevo()
    assert i.resolve_voice("modo volumen", "escritorio").kind == "modo"
    assert i.resolve_gesture("Pointing_Up", "escritorio").action == "vol_mas"
    r.t = 11
    assert i.resolve_gesture("Pointing_Up", "escritorio").action == "abrir_bloc_notas"

def test_modo_se_renueva_al_usarlo():
    i, r = nuevo()
    i.resolve_voice("modo volumen", "escritorio")
    r.t = 8;  i.resolve_gesture("Pointing_Up", "escritorio")
    r.t = 15; assert i.active_mode() == "volumen"

def test_confirmacion_si_no_y_timeout():
    i, r = nuevo()
    assert i.resolve_voice("cerrar pestaña", "navegador").kind == "pendiente"
    assert i.resolve_gesture("Thumb_Up", "navegador").action == "cerrar_pestana"
    i.resolve_voice("cerrar pestaña", "navegador")
    assert i.resolve_gesture("Closed_Fist", "navegador").kind == "cancelado"
    i.resolve_voice("cerrar pestaña", "navegador"); r.t = 5
    assert i.pending_action() is None

def test_voz_sin_tildes_y_contexto():
    i, _ = nuevo()
    assert normalizar("Más Rápido") == "mas rapido"
    assert i.resolve_voice("mas rapido", "youtube").action == "yt_velocidad_mas"
    assert i.resolve_voice("mas rapido", "escritorio").kind == "ninguno"
    assert i.resolve_voice("abre calculadora", "youtube").action == "abrir_calculadora"

def test_config_coherente():
    for grupo in CONFIG["gestos"].values():
        assert set(grupo.values()) <= set(CONFIG["acciones"])
    for modo in CONFIG["modos"].values():
        assert set(modo["gestos"].values()) <= set(CONFIG["acciones"])
    for frases in CONFIG["voz"].values():
        for destino in frases.values():
            assert destino.startswith("modo:") or destino in CONFIG["acciones"]
