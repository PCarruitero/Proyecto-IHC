# GestuCam — Fases 2 y 3

## Instalación (una sola vez)
```
.venv\Scripts\activate
python -m pip install -r requirements.txt
python download_voice_model.py
```

## Extensión del navegador (Chrome o Edge)
1. Abre `chrome://extensions` (o `edge://extensions`) y activa **Modo de desarrollador**.
2. **Cargar descomprimida** → elige la carpeta `extension/`.
3. Abre GestuCam. En el panel derecho debe aparecer «Extensión del navegador: conectada ✔».
   Si abres el navegador antes que GestuCam, tarda hasta 30 s en conectarse.
Sin la extensión todo sigue funcionando con atajos de teclado, salvo «velocidad normal» y «cerrar pestaña».

## Voz
Pulsa **Activar voz** (la primera vez carga el modelo unos segundos). Frases por contexto en `config.json` → `"voz"`.

## Gestos por contexto
| Gesto | Escritorio | YouTube | Navegador (otras webs) |
|---|---|---|---|
| ☝️ Índice arriba | Bloc de notas | Más velocidad (repite) | Scroll arriba (continuo) |
| 👎 Pulgar abajo | — | Menos velocidad (repite) | Scroll abajo (continuo) |
| ✋ Palma | Abrir capturas | Pausa / reproducir | Atrás |
| ✌️ Victoria | Foto | Siguiente video | Adelante |
| 👍 Pulgar arriba | Calculadora | +10 s | Pestaña siguiente |
| ✊ Puño | Cancelar foto | −10 s | Pestaña anterior |
| 🤟 Te quiero | — | Velocidad normal | — |

## Combinaciones voz + gesto
- **Modos:** di «modo volumen» o «modo desplazar»; durante unos segundos los gestos cambian de significado
  (☝️ sube, 👎 baja, ✋ silencio). Di «salir del modo» para terminar.
- **Confirmación:** «cerrar pestaña» pide confirmación: 👍 sí, ✊ no (o espera 4 s para cancelar).

## Pruebas
`python -m pip install -r requirements-dev.txt` y `python -m pytest tests`
