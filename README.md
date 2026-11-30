# MorfIA

**Tu compañero fitness.** MorfIA mira tu plato con una cámara, reconoce la comida con inteligencia artificial,
estima sus calorías y lleva el registro por vos. Todo sin tocar la computadora: detecta el plato sola, te
responde en voz alta y entiende comandos de voz.

## Qué hace

- **Detecta el plato sola.** Cuando aparece algo nuevo frente a la cámara y se queda quieto unos segundos,
  lo analiza. Si alguien solo pasa por delante, no hace nada.
- **Reconoce la comida y estima las calorías** con Gemini. Si Gemini no responde a tiempo, usa Claude.
- **Te habla.** Dice qué plato vio y cuántas calorías tiene, por el parlante de la cámara o de la PC,
  con voces neuronales en español de 10 países.
- **Entiende comandos de voz:** "MorfIA, cuántas calorías comí hoy", "borrá la última comida",
  "mi meta es 2000 calorías"...
- **Guarda todo en un Excel** (`registro_comidas.xlsx`) que se puede abrir y filtrar.
- **Muestra tu progreso:** anillo de la meta diaria, los últimos 7 días, y un historial con gráfico por
  día, semana, mes o todo, comparado con el período anterior.
- **No registra dos veces el mismo plato** (por ejemplo, cuando volvés a la mesa con el plato a medio comer).

## Requisitos

- **Windows 10 u 11** (usa las fuentes, los íconos y el audio de Windows).
- **Python 3.11 o más nuevo.**
- **ffmpeg** para el audio: `winget install ffmpeg`.
- **Una API key de Gemini** (gratis en [Google AI Studio](https://aistudio.google.com/apikey)).
- **Una cámara:** una cámara IP con RTSP (probado con Uniview, que además tiene parlante) o la webcam
  de la computadora.
- **Un micrófono** para los comandos de voz: el de la PC o el de la cámara IP.
- **Opcional:** [Claude Code](https://claude.com/claude-code) con sesión iniciada, como respaldo cuando
  Gemini está saturado. Usa tu suscripción de Claude, no hace falta API key.

## Instalación

```bash
py -m pip install -r requirements.txt
```

## Configuración

MorfIA lee los datos sensibles de **variables de entorno**, así no quedan escritos en el código.
Para guardarlas de forma permanente, en PowerShell:

```powershell
[Environment]::SetEnvironmentVariable("GEMINI_API_KEY", "tu-api-key", "User")
```

Después de cargarlas, cerrá y abrí PowerShell para que se tomen.

### Obligatorias

| Variable | Para qué |
|---|---|
| `GEMINI_API_KEY` | Reconocer las comidas e interpretar comandos |

### Cámara IP

Si están cargadas, MorfIA usa la cámara IP y habla por su parlante. Si no, busca sola la primera webcam
y habla por los parlantes de la PC.

| Variable | Para qué |
|---|---|
| `CAMARA_IP` | IP de la cámara, por ejemplo `192.168.0.150` |
| `CAMARA_USUARIO` | Usuario de la cámara |
| `CAMARA_PASSWORD` | Contraseña de la cámara |

### Opcionales

| Variable | Para qué |
|---|---|
| `MORFIA_CAMARA` | Elegir qué cámara usar: `ip`, o el número de una webcam (`py listar_camaras.py` muestra cuáles hay) |
| `MORFIA_DETECCION=auto` | Con la webcam, la detección automática empieza en pausa (la webcam suele mirarte a vos, no a la mesa). Con esto arranca activa |
| `MORFIA_MICROFONO=camara` | Escuchar por el micrófono de la cámara IP en vez del de la PC |
| `MORFIA_URL_AUDIO_CAMARA` | Dirección del audio de la cámara, si no es la misma que la del video |
| `MORFIA_INDICE_MICROFONO` | Qué micrófono de la PC usar (`py listar_microfonos.py` muestra cuáles hay) |
| `MORFIA_SIN_PALABRA=1` | No hace falta decir el nombre antes de cada comando (cómodo con auricular; con micrófono abierto puede activarse con una conversación) |
| `MORFIA_AURICULAR=1` | Con auricular: el micrófono escucha también mientras MorfIA habla, así se la puede interrumpir |
| `MORFIA_UMBRAL` | Fijar a mano el volumen a partir del cual se considera voz (por defecto se ajusta solo) |

## Uso

```bash
py proyecto.py
```

La ventana tiene dos secciones:

- **Inicio:** el video en vivo, las calorías de hoy con el anillo de la meta, los últimos 7 días,
  las comidas del día y lo que está haciendo MorfIA.
- **Historial:** todas las comidas, filtradas por día, semana, mes o todo, ordenadas como quieras,
  con un gráfico y la comparación con el período anterior.

Con el botón de engranaje se cambian la **meta diaria** y la **voz** (con ▶ se escucha una muestra).

### Teclas

| Tecla | Hace |
|---|---|
| **E** | Analiza el plato ahora |
| **V** | Muestra u oculta el recuadro de voz |
| **Q** | Sale del programa |

## Comandos de voz

Empezá con **"MorfIA"** (o con el nombre que le hayas puesto). Si decís solo "MorfIA", responde
"¿Sí? Te escucho" y espera el comando.

| Decí | Hace |
|---|---|
| MorfIA, cuántas calorías comí hoy | Total del día |
| MorfIA, qué comí ayer / el lunes | Abre el historial de ese día |
| MorfIA, resumen de la semana | Abre el historial de la semana |
| MorfIA, cuál fue la última comida | Dice el último registro |
| MorfIA, borrá la última comida | La borra del Excel (pide confirmación) |
| MorfIA, la última tenía 500 calorías | Corrige las calorías |
| MorfIA, agregá una manzana de 80 calorías | Carga una comida (si no decís las calorías, las estima la IA) |
| MorfIA, mi meta es 2000 calorías | Cambia la meta diaria |
| MorfIA, cuánto me falta | Calorías que quedan para la meta |
| MorfIA, analizá el plato | Analiza la cámara ahora |
| MorfIA, pausá / reanudá la detección | Detección automática de platos |
| MorfIA, repetí | Repite la última respuesta |
| MorfIA, ayuda | Muestra la lista de comandos |
| MorfIA, tu nombre es Jarvis | Cambia el nombre para hablarle ("MorfIA" sigue funcionando; pide confirmación) |
| MorfIA, usá la voz de Valentina | Cambia la voz (también "voz de hombre de México") |
| MorfIA, qué voces hay | Dice los países disponibles |

**Confirmaciones:** cuando MorfIA pregunta "¿...? Decí sí o no", alcanza con un **"sí"** o un **"no"**
solos, sin el nombre. Tenés 8 segundos desde que termina de preguntar. Si no te entiende, vuelve a
preguntar una vez.

El **recuadro de voz** (sobre el video) muestra el estado del micrófono, el volumen que llega, lo que
entendió y el comando que ejecutó. Mientras MorfIA habla, el micrófono espera, para no confundir su
propia voz con un comando.

## Ajustes finos

Al principio de `proyecto.py` hay valores que se pueden adaptar a cada cámara:

| Valor | Qué controla |
|---|---|
| `UMBRAL_ESCENA_NUEVA` | Cuánto tiene que cambiar la imagen para que se analice. Con el plato frente a la cámara, mirá cuánto marca "Escena nueva" debajo del video y poné un valor algo menor |
| `SEGUNDOS_QUIETO` | Cuánto tiempo quieto tiene que estar el plato antes de analizarlo |
| `MINUTOS_MISMO_PLATO` | Dentro de este tiempo, MorfIA revisa si es el mismo plato de antes |
| `MODELO_GEMINI` / `SEGUNDOS_ESPERA_GEMINI` | Qué modelo de Gemini usar y cuánto esperarlo antes de pasar a Claude |

## Problemas comunes

- **"No se pudo leer la cámara, reconectando...":** la cámara no responde en la red. Revisá que esté
  prendida y que su IP no haya cambiado (conviene fijarla en el router).
- **El parlante de la cámara está bloqueado:** a veces la cámara deja de responder al cerrar una sesión
  de audio y bloquea el parlante hasta reiniciarla. Desenchufala unos segundos.
- **No detecta el plato:** mirá la etiqueta abajo a la izquierda del video, que dice qué está esperando.
  Si "Escena nueva" no llega al umbral, bajá `UMBRAL_ESCENA_NUEVA`.
- **Gemini dice que está saturado:** no hace falta hacer nada, a los 5 segundos pasa a Claude.
- **Una comida quedó "pendiente":** el Excel estaba abierto. Se guarda sola con la próxima comida
  o al cerrar MorfIA; si no, la consola muestra cuáles quedaron sin guardar.
- **No entiende los comandos:** fijate en el recuadro de voz qué oyó ("Oí: …"). Si la rayita de volumen
  no pasa la amarilla, acercate al micrófono o ajustá `MORFIA_UMBRAL`.

## Estructura del proyecto

| Archivo | Contenido |
|---|---|
| `proyecto.py` | Programa principal: cámara, detección de platos, IA y ventana |
| `registro.py` | Lectura y escritura del Excel |
| `historial.py` | Sección Historial |
| `grafico.py` | Gráficos: barras del historial, últimos 7 días y anillo de la meta |
| `ajustes.py` / `configuracion.py` | Ventana de ajustes y lo que se guarda en `configuracion.json` |
| `parlante.py` | Audio por el parlante de la cámara (una sola sesión abierta) |
| `habla.py` | Generar la voz y reproducirla |
| `voz.py` | Micrófono, palabra de activación y reconocimiento de voz |
| `interprete.py` | De texto a comando (reglas) |
| `comandos.py` | Qué hace cada comando de voz |
| `ia_texto.py` | Consultas de texto a la IA para los comandos |
| `pantalla_voz.py` / `ayuda_voz.py` | Recuadro de voz y ventana de ayuda |
| `tema.py` / `iconos.py` / `logo.py` | Colores, íconos y logo |
| `metricas.py` | Registro de tiempos y resultados en `metricas.csv` |

## Pruebas

- `py probar_interprete.py`: prueba automática del intérprete de comandos (no necesita cámara,
  micrófono ni internet).
- `py resumen_metricas.py`: tiempos y resultados a partir de `metricas.csv`, que se completa solo al
  usar MorfIA.

## Privacidad

Estos archivos se generan al usar MorfIA, son personales y **no se suben al repositorio** (están en
`.gitignore`):

- `registro_comidas.xlsx`: tu historial de comidas.
- `configuracion.json`: tu meta, voz y nombre elegido.
- `metricas.csv`: todo lo que oyó el micrófono, palabra por palabra.
- `frame_claude.jpg`: la última foto de la cámara que se mandó a Claude.

Las imágenes del plato se mandan a Gemini (o a Claude) para analizarlas, y el audio de los comandos a
Google para transcribirlo.
