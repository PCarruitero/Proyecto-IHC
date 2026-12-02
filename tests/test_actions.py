import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.actions import ActionRegistry
from inputs.voice import VoiceListener

RAIZ = Path(__file__).resolve().parents[1]

class FalsoPuente:
    def __init__(self, conectado): self.conectado, self.enviados = conectado, []
    def send(self, cmd):
        if self.conectado: self.enviados.append(cmd)
        return self.conectado

def registro(puente):
    logs = []
    r = ActionRegistry(RAIZ / "config.json", RAIZ, notify=lambda t, ok: logs.append((t, ok)))
    r.bridge = puente
    return r, logs

def test_usa_extension_si_esta_conectada():
    puente = FalsoPuente(True)
    r, _ = registro(puente)
    assert r.run("yt_velocidad_mas") and puente.enviados == ["speed_up"]

def test_sin_extension_y_sin_atajo_avisa():
    r, logs = registro(FalsoPuente(False))
    assert not r.run("yt_velocidad_normal")
    assert "extensión" in logs[-1][0] and logs[-1][1] is False

def test_voz_sin_modelo_avisa_en_vez_de_fallar(tmp_path):
    errores = []
    voz = VoiceListener(tmp_path, ["hola"], on_phrase=print, on_error=errores.append)
    assert voz.start() is False and errores
