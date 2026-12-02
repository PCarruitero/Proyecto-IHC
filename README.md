# GestuCam — Control de escritorio mediante gestos

Prototipo académico de Interacción Humano-Computador. Utiliza la cámara del equipo para reconocer gestos de una mano y ejecutar acciones locales.

## Funcionalidades

| Gesto | Acción |
|---|---|
| ✌️ Signo de paz (`Victory`) | Inicia una cuenta regresiva de 3 segundos y toma una fotografía. |
| 👍 Pulgar arriba (`Thumb_Up`) | Abre la calculadora del sistema. |
| ☝️ Índice levantado (`Pointing_Up`) | Abre el bloc de notas o editor de texto. |
| ✋ Palma abierta (`Open_Palm`) | Abre la carpeta `captures` del proyecto. |
| ✊ Puño cerrado (`Closed_Fist`) | Cancela una fotografía que está en cuenta regresiva. |

El reconocimiento debe activarse expresamente desde el botón **Activar control gestual**. La aplicación muestra la cámara aunque el control gestual esté pausado. Las acciones por gesto requieren mantener la posición aproximadamente 0.75 segundos y volver a una posición neutral entre acciones para evitar ejecuciones repetidas.

## Requisitos

- Windows 10/11 de 64 bits (también se incluye instalación para Linux/macOS).
- Python de 64 bits. Se recomienda Python 3.11, 3.12 o 3.13.
- Cámara web integrada o USB.
- Conexión a Internet durante la instalación para instalar paquetes y descargar el modelo de MediaPipe.

## Instalación en Windows

1. Descomprime la carpeta `GestuCam` en una ubicación fácil de encontrar.
2. Instala Python desde <https://www.python.org/downloads/> si todavía no lo tienes. Durante la instalación marca **Add Python to PATH**.
3. Haz doble clic en `instalar.bat` y espera a que termine. Este archivo crea un entorno virtual, instala las dependencias y descarga el modelo de reconocimiento.
4. Haz doble clic en `ejecutar.bat` para abrir GestuCam.

No cierres la ventana de instalación hasta que indique que terminó correctamente.

## Uso

1. Pulsa **Iniciar cámara** y concede permiso de cámara a Python si Windows lo solicita.
2. Coloca una mano frente a la cámara, con buena iluminación y el fondo relativamente despejado.
3. Pulsa **Activar control gestual**.
4. Mantén uno de los gestos de la tabla durante un instante.
5. Para tomar una foto, muestra el signo de paz. Para cancelarla durante la cuenta regresiva, muestra el puño.
6. Pulsa **Pausar control gestual** para que la cámara siga mostrando video pero no se ejecuten acciones.
7. Pulsa **Detener** para apagar la cámara.

Las fotos se guardan dentro de `GestuCam/captures`.

## Instalación manual (opcional)

En una terminal abierta dentro de la carpeta del proyecto:

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\activate
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Después:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python download_model.py
python app.py
```

## Solución de problemas

- **La vista de cámara aparece con bandas, ruido o colores extraños:** cierra GestuCam y ejecuta `diagnosticar_camara.bat`. El diagnóstico prueba los índices 0, 1 y 2 con Media Foundation, DirectShow y formatos nativos, MJPG y YUY2. Abre `diagnostico_camara_resultados/RESUMEN_contact_sheet.jpg` para comparar las capturas. En GestuCam puedes seleccionar el índice de cámara y el método que produjo la imagen correcta.
- **No se abre la cámara:** cierra Zoom, Meet, Teams y la aplicación Cámara de Windows. Comprueba los permisos de cámara de Windows y prueba los índices 0, 1, 2 y 3 desde el selector de GestuCam.
- **Aparecen mensajes `Custom gesture classifier`, `XNNPACK`, `Feedback manager` o `NORM_RECT`:** son mensajes informativos o advertencias del reconocedor de MediaPipe; por sí solos no indican que OpenCV haya abierto la cámara ni explican las bandas de la vista previa. Comprueba primero que el video se vea correctamente.
- **No reconoce bien los gestos:** aumenta la iluminación, aleja un poco la mano, muestra la palma a la cámara y mantén el gesto estable.
- **La imagen está distorsionada en todos los métodos:** abre la aplicación **Cámara** de Windows. Si también se ve mal ahí, revisa el controlador de la cámara en el Administrador de dispositivos o prueba la cámara en otro equipo. Si la aplicación Cámara de Windows se ve bien y GestuCam no, envía una captura indicando qué método de captura probaste.
- **No descarga el modelo:** verifica la conexión a Internet y vuelve a ejecutar `python download_model.py`.
- **No encuentra Python:** instala Python de 64 bits y marca `Add Python to PATH`.
- **La calculadora o el bloc de notas no se abre en Linux:** instala una calculadora y un editor de texto de escritorio compatibles.

## Notas técnicas

- Interfaz de escritorio creada con Tkinter.
- Captura de video con OpenCV, selección de índice de cámara, backend y alternativas de formato para distintos controladores.
- Diagnóstico independiente `diagnosticar_camara.bat`, que prueba índices y formatos sin iniciar MediaPipe.
- Reconocimiento de gestos con MediaPipe Tasks Gesture Recognizer.
- Visualización de cámara con Pillow.
- El procesamiento de imagen y el reconocimiento se realizan localmente; este prototipo no transmite el video a un servidor.
- El modelo `gesture_recognizer.task` se descarga desde Google MediaPipe durante la instalación.

## Alcance del prototipo

Este es un prototipo para demostración académica, no un sistema de control por gestos certificado. La precisión depende de la cámara, iluminación, posición de la mano y condiciones del entorno. Las acciones disponibles son intencionalmente limitadas para que el comportamiento sea fácil de entender y probar.
