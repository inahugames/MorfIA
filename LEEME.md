# MorfIA

Detecta platos con una cámara, estima sus calorías con IA, las guarda en `registro_comidas.xlsx`
y responde **comandos de voz**.

## Instalación (Windows)

```
py -m pip install -r requirements.txt
```

También hace falta **ffmpeg** (`winget install ffmpeg`).

## Arrancar

```
py proyecto.py
```

- **Con la cámara IP:** cargá `CAMARA_IP`, `CAMARA_USUARIO` y `CAMARA_PASSWORD`. La voz sale por el parlante de la cámara.
- **Con la cámara de la computadora:** no cargues esas variables. MorfIA busca sola la primera webcam y habla por
  los parlantes de la PC. `py listar_camaras.py` muestra cuáles hay; para elegir una: `$env:MORFIA_CAMARA="1"`.
- Siempre hace falta `GEMINI_API_KEY`.

Teclas: **E** analiza ahora, **V** muestra u oculta el recuadro de voz, **Q** sale.

## Comandos de voz

Empezá con **"MorfIA"** (si decís solo "MorfIA", responde "¿Sí?" y espera). Ejemplos:

| Decí | Hace |
|---|---|
| MorfIA, cuántas calorías comí hoy | Total del día (muestra el inicio) |
| MorfIA, qué comí ayer / el lunes | Abre el historial de ese día |
| MorfIA, resumen de la semana | Abre el historial de la semana |
| MorfIA, cuál fue la última comida | Dice el último registro |
| MorfIA, borrá la última comida | La borra del Excel (pide "sí" o "no") |
| MorfIA, la última tenía 500 calorías | Corrige las calorías |
| MorfIA, agregá una manzana de 80 calorías | Carga una comida (sin calorías, las estima la IA) |
| MorfIA, mi meta es 2000 calorías | Cambia la meta diaria |
| MorfIA, cuánto me falta | Calorías que quedan |
| MorfIA, analizá el plato | Analiza la cámara ahora |
| MorfIA, pausá / reanudá la detección | Detección automática |
| MorfIA, repetí | Repite la última respuesta |
| MorfIA, ayuda | Abre la lista de comandos |
| MorfIA, tu nombre es Jarvis | Cambia la palabra para hablarle (MorfIA sigue funcionando) |
| MorfIA, usá la voz de Valentina | Cambia la voz (20 voces de 10 países; también "voz de hombre de México") |
| MorfIA, qué voces hay | Dice los países disponibles |

El **recuadro de voz** (arriba a la derecha del video) muestra el estado del micrófono, el volumen que llega
(la rayita amarilla es el umbral de voz), lo que entendió ("Oí: …") y el comando que ejecutó.

Variables opcionales: `MORFIA_MICROFONO=camara` (usar el micrófono de la cámara IP),
`MORFIA_INDICE_MICROFONO` (ver `py listar_microfonos.py`), `MORFIA_SIN_PALABRA=1` (no hace falta decir el nombre),
`MORFIA_AURICULAR=1` (con auricular: escucha también mientras MorfIA habla),
`MORFIA_UMBRAL=300` (fija a mano el volumen a partir del cual se considera voz; por defecto se ajusta solo).

## Para el trabajo de investigación

- `py probar_interprete.py`: prueba automática del intérprete de comandos.
- `py resumen_metricas.py`: tiempos y resultados a partir de `metricas.csv`, que se completa solo al usar MorfIA.

## Archivos nuevos de la voz

| Archivo | Contenido |
|---|---|
| `voz.py` | Micrófono (PC o cámara), palabra de activación y reconocimiento |
| `interprete.py` | De texto a comando (reglas) |
| `comandos.py` | Qué hace cada comando |
| `habla.py` | Generar y reproducir la voz (antes estaba en proyecto.py) |
| `ia_texto.py` | Consultas de texto a la IA para los comandos |
| `pantalla_voz.py` | Recuadro de voz sobre el video |
| `ayuda_voz.py` | Ventana con la lista de comandos |
| `metricas.py` | Registro de tiempos y resultados para el trabajo |

La versión anterior, sin voz, quedó en la carpeta `_respaldo_antes_de_voz`.
