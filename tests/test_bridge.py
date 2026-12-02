import asyncio, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import websockets
from integrations.browser_ws import BrowserBridge

def test_extension_recibe_comando_y_web_comun_es_rechazada():
    bridge = BrowserBridge(port=8791)
    assert bridge.start()

    async def cliente(origin):
        try:
            async with websockets.connect("ws://127.0.0.1:8791", origin=origin) as ws:
                await ws.send(json.dumps({"type": "hello"}))
                await asyncio.sleep(0.3)
                if origin.startswith("chrome-extension"):
                    assert bridge.connected
                    assert bridge.send("speed_up")
                    return json.loads(await asyncio.wait_for(ws.recv(), 2))
                await asyncio.wait_for(ws.recv(), 1)
        except websockets.ConnectionClosed:
            return "cerrada"

    msg = asyncio.run(cliente("chrome-extension://abc"))
    assert msg == {"type": "command", "cmd": "speed_up"}
    assert asyncio.run(cliente("https://sitio-malicioso.com")) == "cerrada"
    time.sleep(0.3)
    assert not bridge.connected
    bridge.stop()
