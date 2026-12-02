// GestuCam Bridge: se conecta a ws://127.0.0.1:8765 y ejecuta los comandos recibidos.
const WS_URL = "ws://127.0.0.1:8765";
let ws = null;
let keepAlive = null;

function connect() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;
  ws = new WebSocket(WS_URL);
  ws.onopen = () => {
    ws.send(JSON.stringify({ type: "hello", agent: "gestucam-extension" }));
    // Un mensaje cada 20 s evita que Chrome suspenda el service worker.
    keepAlive = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: "ping" })), 20000);
  };
  ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      if (msg.type === "command") runCommand(msg.cmd);
    } catch (_) { /* mensaje inválido: se ignora */ }
  };
  ws.onclose = () => { clearInterval(keepAlive); ws = null; };
  ws.onerror = () => { try { ws.close(); } catch (_) {} };
}

// Si GestuCam se abre después que el navegador, reintenta cada 30 s.
chrome.alarms.create("reconnect", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(connect);
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
connect();

async function activeTab() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  return tab;
}

async function runCommand(cmd) {
  const tab = await activeTab();
  if (!tab) return;
  switch (cmd) {
    case "next_tab":
    case "prev_tab": {
      const tabs = await chrome.tabs.query({ currentWindow: true });
      const i = tabs.findIndex((t) => t.id === tab.id);
      const next = tabs[(i + (cmd === "next_tab" ? 1 : tabs.length - 1)) % tabs.length];
      return chrome.tabs.update(next.id, { active: true });
    }
    case "back": return chrome.tabs.goBack(tab.id).catch(() => {});
    case "forward": return chrome.tabs.goForward(tab.id).catch(() => {});
    case "close_tab": return chrome.tabs.remove(tab.id);
    default:
      // Comandos de video: solo en YouTube (host_permissions limita el resto).
      if (tab.url && tab.url.startsWith("https://www.youtube.com/")) {
        return chrome.scripting.executeScript({ target: { tabId: tab.id }, func: youtubeCommand, args: [cmd] });
      }
  }
}

// Se serializa y se ejecuta dentro de la página: debe ser autocontenida.
function youtubeCommand(cmd) {
  const video = document.querySelector("video");
  if (!video) return;
  const steps = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
  switch (cmd) {
    case "pause_toggle": video.paused ? video.play() : video.pause(); break;
    case "speed_up": {
      const next = steps.find((s) => s > video.playbackRate + 0.001);
      video.playbackRate = next ?? 2; break;
    }
    case "speed_down": {
      const lower = steps.filter((s) => s < video.playbackRate - 0.001);
      video.playbackRate = lower.length ? lower[lower.length - 1] : 0.25; break;
    }
    case "speed_reset": video.playbackRate = 1; break;
    case "seek_fwd": video.currentTime += 10; break;
    case "seek_back": video.currentTime -= 10; break;
    case "mute": video.muted = !video.muted; break;
    case "fullscreen": document.querySelector(".ytp-fullscreen-button")?.click(); break;
    case "next": {
      // Mejor esfuerzo: YouTube cambia su HTML con frecuencia.
      const button = document.querySelector(".ytp-next-button");
      if (button && button.offsetParent !== null) button.click();
      else document.querySelector("ytd-compact-video-renderer a#thumbnail, yt-lockup-view-model a")?.click();
      break;
    }
  }
}
