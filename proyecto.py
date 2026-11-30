from google import genai
from google.genai import types
from pydantic import BaseModel
import cv2
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TiempoAgotado
import json
import os
import shutil
import subprocess
import threading
import time
import tkinter as tk
from datetime import date, datetime, timedelta
import customtkinter as ctk
import queue
from PIL import Image, ImageDraw, ImageTk
from parlante import Parlante
import habla
import iconos
import tema
from grafico import MiniBarras, dibujar_anillo
from registro import ARCHIVO_EXCEL, registrar_comida, guardar_pendientes, leer_comidas, pendientes
from historial import DIAS, VistaHistorial, formato_kcal
import configuracion
import logo
from ajustes import VentanaAjustes
import metricas
import pantalla_voz
import voz
from ayuda_voz import VentanaAyudaVoz
from comandos import Ejecutor


# --- Datos de la cámara ---
# Se leen de variables de entorno para no dejar la IP ni la contraseña en el código:
# CAMARA_IP, CAMARA_USUARIO y CAMARA_PASSWORD (la API key de Gemini va en GEMINI_API_KEY).
# Si no están, se usa la cámara de la computadora (webcam) y la voz sale por los parlantes de la PC.
# Con MORFIA_CAMARA se puede elegir: "ip" para la cámara IP, o el número de una webcam
# (para ver cuáles hay: py listar_camaras.py).
def leer_variable(nombre):
    valor = os.environ.get(nombre)
    if not valor:
        raise SystemExit(f"Falta la variable de entorno {nombre}")
    return valor


ELECCION_CAMARA = os.environ.get("MORFIA_CAMARA", "").strip().lower()
USAR_CAMARA_IP = ELECCION_CAMARA == "ip" or (not ELECCION_CAMARA.isdigit() and bool(os.environ.get("CAMARA_IP")))
if USAR_CAMARA_IP:
    CAMARA_IP = leer_variable("CAMARA_IP")
    CAMARA_USUARIO = leer_variable("CAMARA_USUARIO")
    CAMARA_PASSWORD = leer_variable("CAMARA_PASSWORD")
WEBCAM_ELEGIDA = int(ELECCION_CAMARA) if ELECCION_CAMARA.isdigit() else None
WEBCAMS_A_PROBAR = 6


# --- Detección automática de platos ---
# El disparo ya no depende del teclado: cuando algo nuevo aparece frente a la cámara
# (por ejemplo, apoyás un plato) y la imagen se queda quieta unos segundos, se manda el frame a Gemini.
ANCHO_ANALISIS = 320        # se analiza el movimiento en una versión chica del frame, es mucho más rápido
UMBRAL_PIXEL = 25           # cuánto tiene que cambiar un píxel (0-255) para contarlo como "cambiado"
UMBRAL_MOVIMIENTO = 0.005   # % de píxeles que cambian entre frames seguidos para decir que hay movimiento
UMBRAL_ESCENA_NUEVA = 0.50  # % de píxeles distintos a la última escena analizada para decir que hay algo nuevo
SEGUNDOS_QUIETO = 2.0       # cuánto tiempo sin movimiento antes de analizar
MINUTOS_MISMO_PLATO = 90    # dentro de este tiempo, se le pregunta a Gemini si es el mismo plato de antes
# Aviso que suena apenas se detecta un plato, para que el usuario sepa que ya puede dejar de mostrarlo
TEXTO_AVISO = "Analizando, un momento..."
ARCHIVO_AVISO = "aviso_procesando.wav"  # si cambiás el texto, borrá este archivo para que se regenere

# --- Voz ---
# La voz se elige desde el programa (botón ⚙); las opciones están en ajustes.py, y cómo se genera
# y reproduce el audio, en habla.py. Los comandos de voz están en voz.py, interprete.py y comandos.py

# --- Modelos de IA ---
# Primero Gemini y, si no responde a tiempo o falla, Claude.
# Se usa el "lite" porque los otros modelos de Gemini estaban saturados casi siempre
MODELO_GEMINI = "gemini-3.5-flash-lite"
SEGUNDOS_ESPERA_GEMINI = 5  # cuánto se espera a Gemini antes de pasar a Claude
hilos_gemini = ThreadPoolExecutor(max_workers=2)  # las consultas a Gemini, para poder dejar de esperarlas
CLAUDE_CLI = shutil.which("claude")
ARCHIVO_FRAME_CLAUDE = "frame_claude.jpg"


class AnalisisComida(BaseModel):
    hay_comida: bool
    es_mismo_plato: bool
    plato: str
    calorias: int
    mensaje: str


texto_a_audio = habla.texto_a_audio

# Con la cámara IP, una sola sesión de audio con la cámara para todo el programa (ver parlante.py).
# Con la webcam, la voz sale por los parlantes de la computadora
parlante = Parlante(CAMARA_IP, CAMARA_USUARIO, CAMARA_PASSWORD) if USAR_CAMARA_IP else None
habla.parlante = parlante


def reproducir_en_camara(audio_path):
    habla.reproducir(audio_path)


def analizar_frame(frame, pregunta):
    ok, buffer = cv2.imencode(".jpg", frame)

    if not ok:
        raise RuntimeError("No se pudo codificar el frame")

    image_bytes = buffer.tobytes()

    # Google no acepta consultas con un límite de menos de 10 segundos, así que la consulta se manda
    # con ese mínimo y se deja de esperarla a los SEGUNDOS_ESPERA_GEMINI (si contesta tarde, se ignora)
    consulta = hilos_gemini.submit(analizar_con_gemini, MODELO_GEMINI, image_bytes, pregunta, 10)
    try:
        return consulta.result(timeout=SEGUNDOS_ESPERA_GEMINI)
    except TiempoAgotado:
        error_gemini = f"no respondió en {SEGUNDOS_ESPERA_GEMINI} s"
    except Exception as exc:
        error_gemini = str(exc)
    print(f"Falló {MODELO_GEMINI}: {error_gemini}")

    informar("Gemini no responde, analizando con Claude (puede tardar unos segundos más)...", "analizando")
    try:
        return analizar_con_claude(image_bytes, pregunta)
    except Exception as exc:
        print("Falló Claude:", exc)
        # Si fallaron los dos, se explica en pocas palabras por qué (el detalle queda en la consola)
        raise RuntimeError(explicar_error(error_gemini, str(exc))) from None


def explicar_error(error_gemini, error_claude):
    partes = []
    if "API key" in error_gemini or "API_KEY" in error_gemini or "401" in error_gemini or "403" in error_gemini:
        partes.append("la clave de Gemini no es válida (revisá GEMINI_API_KEY)")
    elif "429" in error_gemini or "RESOURCE_EXHAUSTED" in error_gemini:
        partes.append("Gemini llegó al límite de consultas, probá en un rato")
    elif "503" in error_gemini or "UNAVAILABLE" in error_gemini or "no respondió" in error_gemini:
        partes.append("Gemini está saturado o no respondió a tiempo")
    else:
        partes.append(f"Gemini falló ({error_gemini[:80]})")
    if "authenticate" in error_claude or "OAuth" in error_claude or "login" in error_claude.lower():
        partes.append("Claude no tiene la sesión iniciada (ejecutá claude en una terminal para iniciarla)")
    elif "No se encontró el comando" in error_claude:
        partes.append("Claude Code no está instalado")
    else:
        partes.append(f"Claude falló ({error_claude[:80]})")
    return "; ".join(partes)


def analizar_con_gemini(modelo, image_bytes, pregunta, timeout):
    response = client.models.generate_content(
        model=modelo,
        contents=[
            types.Part.from_bytes(
                data=image_bytes,
                mime_type="image/jpeg"
            ),
            pregunta
        ],
        # Pedimos la respuesta como JSON con campos fijos, así el programa puede decidir qué hacer
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AnalisisComida,
            http_options=types.HttpOptions(timeout=int(timeout * 1000)),
            # No usamos herramientas; desactivarlo evita un aviso de la librería en cada consulta
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)
        )
    )

    if response.parsed is None:
        raise RuntimeError("Gemini no devolvió un JSON válido")

    return response.parsed


def analizar_con_claude(image_bytes, pregunta):
    # Usa Claude Code en modo no interactivo con tu suscripción (no hace falta API key).
    # Claude lee la imagen desde un archivo con su herramienta Read.
    if CLAUDE_CLI is None:
        raise RuntimeError("No se encontró el comando 'claude'. Instalá Claude Code e iniciá sesión")

    ruta_imagen = os.path.abspath(ARCHIVO_FRAME_CLAUDE)
    with open(ruta_imagen, "wb") as archivo:
        archivo.write(image_bytes)

    resultado = subprocess.run(
        [
            CLAUDE_CLI, "-p",
            f"Leé la imagen {ruta_imagen}. {pregunta}",
            "--tools", "Read",
            "--allowedTools", "Read",
            "--output-format", "json",
            "--json-schema", json.dumps(AnalisisComida.model_json_schema()),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=180,
    )

    if resultado.returncode != 0:
        raise RuntimeError(f"Claude falló: {resultado.stderr or resultado.stdout}")

    salida = json.loads(resultado.stdout)
    if salida.get("structured_output"):
        return AnalisisComida.model_validate(salida["structured_output"])

    # Por si la versión de Claude Code no devuelve structured_output: buscamos el JSON en el texto
    texto = salida.get("result", "")
    return AnalisisComida.model_validate_json(texto[texto.find("{"):texto.rfind("}") + 1])


def armar_pregunta():
    pregunta = (
        f"Tu nombre es {logo.NOMBRE}. Analizá esta imagen de una cámara de seguridad. "
        "Indicá si hay un plato de comida o algún alimento listo para comer (hay_comida). "
        "Si lo hay, decí qué plato es (plato) y estimá sus calorías totales según la porción visible (calorias). "
        "En mensaje escribí una frase corta y amable para decir en voz alta con el plato y las calorías, "
        "sin asteriscos, en Español Latino. Si no hay comida, dejá plato y mensaje vacíos y calorias en 0."
    )

    if ultimo_plato is not None:
        nombre, momento = ultimo_plato
        minutos = (time.time() - momento) / 60
        if minutos < MINUTOS_MISMO_PLATO:
            pregunta += (
                f" Hace {minutos:.0f} minutos se registró este plato: '{nombre}'. "
                "Si lo que ves es ese mismo plato (por ejemplo, a medio comer), poné es_mismo_plato en true."
            )

    return pregunta


procesando = threading.Lock()  # evita dos preguntas a la vez
ultimo_plato = None  # (nombre, momento) del último plato registrado
ultimo_registro = None  # (plato, calorías, momento) de la última comida guardada, para el aviso en pantalla
SEGUNDOS_AVISO = 4  # cuánto se ve el aviso "Comida registrada" sobre el video
# Lo que está haciendo la IA, para mostrar en la ventana: (hora, texto, tipo).
# El tipo define el color: "espera", "analizando", "ok", "aviso" o "error"
estado_ia = ("", "Esperando un plato...", "espera")


def reproducir_aviso():
    try:
        # El audio del aviso siempre es el mismo, así que se genera una sola vez y se reutiliza
        if not os.path.exists(ARCHIVO_AVISO):
            texto_a_audio(TEXTO_AVISO, ARCHIVO_AVISO)
        reproducir_en_camara(ARCHIVO_AVISO)
    except Exception as exc:
        print("No se pudo reproducir el aviso:", exc)


def informar(texto, tipo="espera"):
    # La ventana muestra este texto en el panel de inicio (lo lee cada pocos milisegundos)
    global estado_ia
    estado_ia = (time.strftime("%H:%M"), texto, tipo)
    print(texto)


def preguntar(frame, origen="automatico"):
    global ultimo_plato, ultimo_registro

    informar("Analizando el plato...", "analizando")
    cronometro = metricas.Cronometro()  # para la tabla de tiempos de respuesta del trabajo

    # El aviso suena mientras la IA analiza, en paralelo, para no demorar la respuesta
    aviso = threading.Thread(target=reproducir_aviso, daemon=True)
    aviso.start()

    try:
        analisis = analizar_frame(frame, armar_pregunta())
        print("IA:", analisis)
        segundos = cronometro.segundos()

        if not analisis.hay_comida:
            metricas.registrar("analisis", "", "sin_comida", segundos, origen)
            informar("No se detectó comida, no se registró nada")
            return

        if analisis.es_mismo_plato and ultimo_plato is not None:
            metricas.registrar("analisis", analisis.plato, "mismo_plato", segundos, origen)
            informar(f"Es el mismo plato que antes ({ultimo_plato[0]}), no se registró de nuevo")
            return

        metricas.registrar("analisis", analisis.plato, "registrado", segundos, f"{origen};{analisis.calorias}")

        if registrar_comida(analisis.plato, analisis.calorias):
            resultado, tipo = f"Registrado: {analisis.plato} ({analisis.calorias} kcal)", "ok"
            ultimo_registro = (analisis.plato, analisis.calorias, time.time())  # la ventana muestra el aviso
        else:
            resultado, tipo = (f"{analisis.plato} ({analisis.calorias} kcal) quedó pendiente: "
                               "cerrá el Excel para que se guarde", "aviso")
        informar(resultado, tipo)
        ultimo_plato = (analisis.plato, time.time())

        # La comida ya quedó registrada: si falla el audio, se avisa pero no es un error de análisis
        try:
            audio = texto_a_audio(analisis.mensaje)
            aviso.join()  # que la respuesta no se pise con el aviso si la IA contestó muy rápido
            habla.ultimo_mensaje = analisis.mensaje  # para el comando de voz "repetí"
            reproducir_en_camara(audio)
        except Exception as exc:
            if "503" in str(exc):
                motivo = "el parlante de la cámara quedó bloqueado; reiniciá la cámara para recuperarlo"
            else:
                motivo = f"la cámara no respondió ({exc})"
            informar(f"{resultado}. No se pudo decir la respuesta: {motivo}", "aviso")
    except Exception as exc:
        metricas.registrar("analisis", "", "error", cronometro.segundos(), f"{origen};{exc}")
        informar(f"No se pudo analizar: {str(exc)[:300]}", "error")
    finally:
        aviso.join()
        procesando.release()


def preparar_para_comparar(frame):
    alto, ancho = frame.shape[:2]
    chico = cv2.resize(frame, (ANCHO_ANALISIS, int(alto * ANCHO_ANALISIS / ancho)))
    gris = cv2.cvtColor(chico, cv2.COLOR_BGR2GRAY)
    # el desenfoque evita que el ruido de la cámara cuente como movimiento
    return cv2.GaussianBlur(gris, (21, 21), 0)


def porcentaje_cambio(a, b):
    diferencia = cv2.absdiff(a, b)
    _, mascara = cv2.threshold(diferencia, UMBRAL_PIXEL, 255, cv2.THRESH_BINARY)
    return cv2.countNonZero(mascara) / mascara.size


def lanzar_analisis(frame, origen="automatico"):
    if procesando.acquire(blocking=False):
        # En otro hilo, para que el video siga leyendo frames y no se atrase
        threading.Thread(target=preguntar, args=(frame.copy(), origen), daemon=True).start()
        return True

    print("Todavía estoy respondiendo la pregunta anterior")
    return False


def _abrir_webcam(indice):
    # En Windows, DirectShow abre las webcams mucho más rápido que el modo por defecto
    cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(indice)
    if cap.isOpened() and cap.read()[0]:
        return cap
    cap.release()
    return None


def abrir_camara():
    """La cámara IP, o la primera webcam que funcione (o la elegida con MORFIA_CAMARA)."""
    global WEBCAM_ELEGIDA
    if USAR_CAMARA_IP:
        return cv2.VideoCapture(URL_CAMARA)

    if WEBCAM_ELEGIDA is not None:
        cap = _abrir_webcam(WEBCAM_ELEGIDA)
        if cap:
            return cap
        print(f"No se pudo abrir la webcam {WEBCAM_ELEGIDA}, buscando otra...")

    # Mientras se prueban webcams, OpenCV llena la consola de avisos por las que no existen
    nivel = cv2.utils.logging.getLogLevel()
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_SILENT)
    try:
        for indice in range(WEBCAMS_A_PROBAR):
            cap = _abrir_webcam(indice)
            if cap:
                print(f"Usando la webcam {indice} (para elegir otra: py listar_camaras.py)")
                WEBCAM_ELEGIDA = indice  # al reconectar se vuelve a usar la misma
                return cap
    finally:
        cv2.utils.logging.setLogLevel(nivel)
    return cv2.VideoCapture()  # vacía: se sigue intentando


class Camara(threading.Thread):
    """Lee la cámara y detecta platos en segundo plano, para que la ventana no se trabe
    (por ejemplo, mientras la cámara reconecta)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.detener = threading.Event()
        self.analizar_ya = threading.Event()  # pedido de análisis manual (botón, tecla E o comando de voz)
        self.origen_pedido = "manual"
        self.pausada = threading.Event()      # "pausá la detección": no se analiza solo, pero sí a pedido
        self.candado = threading.Lock()
        self.frame = None
        self.estado = "Conectando con la cámara..."  # se muestra mientras no hay video
        self.detalle = ("Conectando", "espera")  # (texto, tipo) de la insignia debajo del video
        self.cambio_escena = 0.0

    def ultimo_frame(self):
        with self.candado:
            return self.frame

    def run(self):
        cap = abrir_camara()

        anterior = None       # frame anterior, para detectar movimiento
        referencia = None     # última escena "quieta" que ya se analizó (o la del arranque)
        ultimo_movimiento = time.time()

        while not self.detener.is_set():
            ret, frame = cap.read()

            if not ret:
                self.estado = "No se pudo leer la cámara, reconectando..."
                print(self.estado)
                with self.candado:
                    self.frame = None
                cap.release()
                if self.detener.wait(1):
                    break
                cap = abrir_camara()
                anterior = None
                continue

            actual = preparar_para_comparar(frame)
            ahora = time.time()

            if anterior is not None and porcentaje_cambio(actual, anterior) > UMBRAL_MOVIMIENTO:
                ultimo_movimiento = ahora
            anterior = actual

            quieto = ahora - ultimo_movimiento > SEGUNDOS_QUIETO

            # La escena de referencia se toma cuando la imagen ya está quieta, y no con el primer frame:
            # al conectarse, la cámara a veces manda frames rotos (grises o manchados) que no sirven de comparación
            if referencia is None and quieto:
                referencia = actual
            cambio_escena = porcentaje_cambio(actual, referencia) if referencia is not None else 0.0

            if self.analizar_ya.is_set():
                self.analizar_ya.clear()
                if lanzar_analisis(frame, self.origen_pedido):
                    referencia = actual
                self.origen_pedido = "manual"

            # Algo nuevo apareció y ya dejó de moverse: lo analizamos.
            # Si alguien solo pasa por delante, la escena vuelve a ser igual a la referencia y no se dispara nada.
            elif (quieto and cambio_escena > UMBRAL_ESCENA_NUEVA and not procesando.locked()
                  and not self.pausada.is_set()):
                print(f"Disparo automático: escena nueva {cambio_escena:.1%}")
                if lanzar_analisis(frame):
                    referencia = actual

            # Lo que se muestra debajo del video: qué está esperando la detección, para entender por qué
            # (no) se dispara y poder ajustar los umbrales a tu cámara
            if referencia is None:
                self.detalle = ("Esperando que la imagen se quede quieta", "espera")
            elif self.pausada.is_set() and not procesando.locked():
                self.detalle = ("Detección automática en pausa", "aviso")
            elif procesando.locked():
                self.detalle = ("Analizando...", "analizando")
            elif cambio_escena > UMBRAL_ESCENA_NUEVA:
                falta = max(SEGUNDOS_QUIETO - (ahora - ultimo_movimiento), 0)
                self.detalle = (f"Algo nuevo  ·  quieto en {falta:.1f} s", "aviso")
            elif quieto:
                self.detalle = ("Quieto", "ok")
            else:
                self.detalle = ("Movimiento", "aviso")
            self.cambio_escena = cambio_escena
            with self.candado:
                self.frame = frame

        cap.release()


def tipo_de_comida(hora):
    """Desayuno, Almuerzo, Merienda o Cena según la hora (las comidas de madrugada cuentan como cena)."""
    if 5 <= hora < 11:
        return "Desayuno"
    if 11 <= hora < 16:
        return "Almuerzo"
    if 16 <= hora < 20:
        return "Merienda"
    return "Cena"


COLORES_ESTADO = {
    "espera": tema.TEXTO_SUAVE,
    "analizando": tema.AMARILLO,
    "ok": tema.ACENTO,
    "aviso": tema.AMARILLO,
    "error": tema.ROJO,
}


class Ventana(ctk.CTk):
    """Ventana principal: inicio con la cámara y el resumen del día, e historial de comidas."""

    def __init__(self, camara):
        super().__init__(fg_color=tema.FONDO)
        self.camara = camara
        self.title(logo.NOMBRE)
        self.iconbitmap(logo.preparar_icono_ventana())
        self.geometry("1280x760")
        self.minsize(1000, 620)
        # Arranca maximizada (CustomTkinter necesita que la ventana exista antes de maximizarla)
        self.after(0, lambda: self.state("zoomed"))

        self.escala = ctk.ScalingTracker.get_widget_scaling(self)  # escala de la pantalla (125%, 150%...)
        self.pastillas = {}                     # etiquetas ya dibujadas que van sobre el video
        self.aviso = None                       # (imagen, momento) del aviso de comida registrada
        self.registro_avisado = ultimo_registro
        self.frame_mostrado = None
        self.mascara_video = None        # esquinas redondeadas del video, se recalcula si cambia el tamaño
        self.ultima_modificacion = None  # del Excel, para releerlo solo cuando cambia
        self.dia_mostrado = None
        self.mostrado = {}               # últimos valores mostrados, para no redibujar lo que no cambió
        self.pedidos = queue.Queue()     # lo que piden los comandos de voz (se atiende en el hilo de la ventana)
        self.mostrar_voz = True          # recuadro de voz sobre el video (se oculta con la tecla V)
        self.ayuda_voz = None

        self.armar_encabezado()
        contenido = ctk.CTkFrame(self, fg_color="transparent")
        contenido.pack(fill="both", expand=True, padx=24, pady=(0, 24))
        self.secciones = {
            "Inicio": ctk.CTkFrame(contenido, fg_color="transparent"),
            "Historial": VistaHistorial(contenido),
        }
        self.armar_inicio(self.secciones["Inicio"])
        self.mostrar_seccion("Inicio")

        # E fuerza un análisis manual, V muestra u oculta el recuadro de voz y Q cierra el programa
        self.bind("<KeyPress-e>", lambda _: self.camara.analizar_ya.set())
        self.bind("<KeyPress-v>", lambda _: setattr(self, "mostrar_voz", not self.mostrar_voz))
        self.bind("<KeyPress-q>", lambda _: self.cerrar())
        self.protocol("WM_DELETE_WINDOW", self.cerrar)

        self.actualizar_video()
        self.actualizar_hoy()

    def armar_encabezado(self):
        encabezado = ctk.CTkFrame(self, fg_color="transparent")
        encabezado.pack(fill="x", padx=24, pady=18)

        marca = ctk.CTkFrame(encabezado, fg_color="transparent")
        marca.pack(side="left")
        # El ícono se dibuja grande y CTkImage lo muestra al tamaño indicado, según la escala de la pantalla
        icono = logo.dibujar_icono(160)
        ctk.CTkLabel(marca, text="", image=ctk.CTkImage(icono, icono, size=(44, 44))).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(marca, text="Morf", font=tema.fuente(26, "bold"), text_color=tema.TEXTO).pack(side="left")
        ctk.CTkLabel(marca, text="IA", font=tema.fuente(26, "bold"), text_color=tema.ACENTO).pack(side="left")
        ctk.CTkLabel(marca, text="Tu compañero fitness", font=tema.fuente(13), text_color=tema.TEXTO_SUAVE).pack(
            side="left", padx=(14, 0), pady=(6, 0))

        self.ajustes = None
        tema.boton(encabezado, "", self.abrir_ajustes, width=38, height=36,
                   image=tema.imagen_icono(iconos.AJUSTES, tema.TEXTO, 18)).pack(side="right", padx=(10, 0))

        self.selector_secciones = tema.SelectorConIconos(
            encabezado, [("Inicio", iconos.INICIO), ("Historial", iconos.HISTORIAL)], self.mostrar_seccion)
        self.selector_secciones.set("Inicio")
        self.selector_secciones.pack(side="right")

    def abrir_ajustes(self):
        if self.ajustes is not None and self.ajustes.winfo_exists():
            self.ajustes.focus()
            return
        self.ajustes = VentanaAjustes(self, self.ajustes_guardados)

    def ajustes_guardados(self, voz_cambiada):
        # El aviso "Analizando..." está guardado con la voz anterior: se borra para que se regenere
        if voz_cambiada and os.path.exists(ARCHIVO_AVISO):
            try:
                os.remove(ARCHIVO_AVISO)
            except OSError as exc:  # por ejemplo, si justo se está reproduciendo
                print("No se pudo borrar el aviso con la voz anterior:", exc)
        if voz_cambiada:
            habla.olvidar_frases_guardadas()  # lo mismo con las frases de los comandos de voz

        # La meta nueva se ve enseguida en el inicio y en el gráfico del historial
        if self.dia_mostrado is not None:
            self.mostrar_hoy()
        self.secciones["Historial"].mostrar()

    def mostrar_seccion(self, nombre):
        self.selector_secciones.set(nombre)
        for seccion in self.secciones.values():
            seccion.pack_forget()
        self.secciones[nombre].pack(fill="both", expand=True)

    def armar_inicio(self, inicio):
        # Derecha: resumen del día y MorfIA (se arma primero para que el video ocupe todo el resto)
        panel = ctk.CTkFrame(inicio, fg_color="transparent", width=360)
        panel.pack(side="right", fill="y", padx=(18, 0))
        panel.pack_propagate(False)

        # Izquierda: la cámara. El marco no cambia de tamaño con la imagen, así el video se adapta a la ventana
        tarjeta_video = tema.tarjeta(inicio)
        tarjeta_video.pack(side="left", fill="both", expand=True)
        self.marco_video = tk.Frame(tarjeta_video, bg=tema.TARJETA)
        self.marco_video.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        self.video = tk.Label(self.marco_video, bg=tema.TARJETA, fg=tema.TEXTO_SUAVE, font=(tema.FAMILIA, 13), bd=0)
        self.video.place(relx=0.5, rely=0.5, anchor="center")

        # El estado de la cámara y de la detección se dibujan sobre el video (ver superposiciones);
        # acá abajo queda el porcentaje, que sirve para ajustar el umbral
        barra = ctk.CTkFrame(tarjeta_video, fg_color="transparent")
        barra.pack(fill="x", padx=16, pady=(0, 14))
        self.texto_escena = ctk.CTkLabel(barra, text="", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
        self.texto_escena.pack(side="left")
        ctk.CTkLabel(barra, text="E  analizar     V  recuadro de voz     Q  salir", font=tema.fuente(12),
                     text_color=tema.TEXTO_SUAVE).pack(side="right")

        self.armar_tarjeta_hoy(panel)
        self.armar_tarjeta_comidas(panel)
        self.armar_tarjeta_ia(panel)

    def armar_tarjeta_hoy(self, panel):
        hoy = tema.tarjeta(panel)
        hoy.pack(fill="x")

        cabecera = ctk.CTkFrame(hoy, fg_color="transparent")
        cabecera.pack(fill="x", padx=20, pady=(16, 0))
        ctk.CTkLabel(cabecera, text="HOY", font=tema.fuente(12, "bold"), text_color=tema.TEXTO_SUAVE).pack(side="left")
        self.fecha_hoy = ctk.CTkLabel(cabecera, text="", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
        self.fecha_hoy.pack(side="right")

        # Anillo de progreso hacia la meta, con el porcentaje al lado
        fila = ctk.CTkFrame(hoy, fg_color="transparent")
        fila.pack(fill="x", padx=20, pady=(8, 0))
        self.anillo = ctk.CTkLabel(fila, text="")
        self.anillo.pack(side="left")
        textos = ctk.CTkFrame(fila, fg_color="transparent")
        textos.pack(side="left", padx=(16, 0))
        self.porcentaje_meta = ctk.CTkLabel(textos, text="", font=tema.fuente(16, "bold"), text_color=tema.TEXTO)
        self.porcentaje_meta.pack(anchor="w")
        self.resto_meta = ctk.CTkLabel(textos, text="", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
        self.resto_meta.pack(anchor="w")

        ctk.CTkLabel(hoy, text="Últimos 7 días", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE).pack(
            anchor="w", padx=20, pady=(10, 0))
        self.mini_semana = MiniBarras(hoy, height=int(64 * ctk.ScalingTracker.get_widget_scaling(self)))
        self.mini_semana.pack(fill="x", padx=20, pady=(2, 14))

    def armar_tarjeta_comidas(self, panel):
        comidas = tema.tarjeta(panel)
        comidas.pack(fill="both", expand=True, pady=14)

        cabecera = ctk.CTkFrame(comidas, fg_color="transparent")
        cabecera.pack(fill="x", padx=20, pady=(16, 6))
        ctk.CTkLabel(cabecera, text="COMIDAS DE HOY", font=tema.fuente(12, "bold"),
                     text_color=tema.TEXTO_SUAVE).pack(side="left")
        self.cantidad_hoy = ctk.CTkLabel(cabecera, text="", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
        self.cantidad_hoy.pack(side="right")

        self.lista_hoy = ctk.CTkScrollableFrame(comidas, fg_color="transparent", scrollbar_button_color=tema.BORDE,
                                                scrollbar_button_hover_color=tema.TEXTO_SUAVE)
        self.lista_hoy.pack(fill="both", expand=True, padx=10, pady=(0, 12))

    def armar_tarjeta_ia(self, panel):
        ia = tema.tarjeta(panel)
        ia.pack(fill="x")

        cabecera = ctk.CTkFrame(ia, fg_color="transparent")
        cabecera.pack(fill="x", padx=20, pady=(14, 0))
        self.punto_ia = ctk.CTkLabel(cabecera, text="●", font=tema.fuente(16), text_color=tema.TEXTO_SUAVE)
        self.punto_ia.pack(side="left")
        ctk.CTkLabel(cabecera, text=logo.NOMBRE, font=tema.fuente(15, "bold"), text_color=tema.TEXTO).pack(
            side="left", padx=(8, 0))
        self.hora_ia = ctk.CTkLabel(cabecera, text="", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
        self.hora_ia.pack(side="right")

        self.texto_ia = ctk.CTkLabel(ia, text="", font=tema.fuente(13), text_color=tema.TEXTO,
                                     wraplength=300, justify="left", anchor="w")
        self.texto_ia.pack(fill="x", padx=20, pady=(2, 12))
        tema.boton(ia, "Analizar ahora", self.camara.analizar_ya.set, principal=True, height=44).pack(
            fill="x", padx=20, pady=(0, 18))

    def poner(self, clave, widget, **opciones):
        # Solo se reconfigura si cambió: redibujar widgets de CustomTkinter 30 veces por segundo es pesado
        if self.mostrado.get(clave) != opciones:
            widget.configure(**opciones)
            self.mostrado[clave] = opciones

    def redondear(self, imagen):
        # Esquinas redondeadas: el video se pega sobre el color de la tarjeta usando una máscara
        if self.mascara_video is None or self.mascara_video.size != imagen.size:
            radio = int(12 * ctk.ScalingTracker.get_widget_scaling(self))
            self.mascara_video = Image.new("L", imagen.size, 0)
            ImageDraw.Draw(self.mascara_video).rounded_rectangle(
                (0, 0, imagen.width - 1, imagen.height - 1), radius=radio, fill=255)
            self.fondo_video = Image.new("RGB", imagen.size, tema.TARJETA)
        return Image.composite(imagen, self.fondo_video, self.mascara_video)

    # --- Lo que se dibuja sobre el video ---

    def superposiciones(self, imagen):
        """Arriba "● En vivo", abajo a la izquierda qué está esperando la detección, y abajo a la derecha
        el aviso de comida registrada (cuando corresponde). Se dibujan con transparencia sobre cada frame."""
        margen = round(12 * self.escala)
        self.pegar(imagen, self.pastilla("En vivo", tema.TEXTO, punto=tema.ROJO), margen, margen)

        # Arriba a la derecha, lo que está escuchando el reconocimiento de voz (ver pantalla_voz.py)
        if self.mostrar_voz and escucha is not None:
            capa = pantalla_voz.recuadro(voz.estado.copia(), self.escala)
            self.pegar(imagen, capa, imagen.width - capa.width - margen, margen)

        texto, tipo = self.camara.detalle
        estado = self.pastilla(texto, COLORES_ESTADO[tipo])
        self.pegar(imagen, estado, margen, imagen.height - estado.height - margen)

        if self.aviso is not None:
            capa, inicio = self.aviso
            t = time.time() - inicio
            if t > SEGUNDOS_AVISO + 0.4:
                self.aviso = None
                return
            # Entra deslizándose desde la derecha y al final se desvanece
            entrada = min(t / 0.3, 1)
            desplazamiento = round((1 - entrada) ** 3 * (capa.width + margen))
            if t > SEGUNDOS_AVISO:
                opacidad = 1 - (t - SEGUNDOS_AVISO) / 0.4
                capa = capa.copy()
                capa.putalpha(capa.getchannel("A").point(lambda v: round(v * opacidad)))
            self.pegar(imagen, capa, imagen.width - capa.width - margen + desplazamiento,
                       imagen.height - capa.height - margen)

    @staticmethod
    def pegar(imagen, capa, x, y):
        # Pega una capa con transparencia sobre el frame (solo la parte que cae dentro de la imagen)
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + capa.width, imagen.width), min(y + capa.height, imagen.height)
        if x1 <= x0 or y1 <= y0:
            return
        recorte = imagen.crop((x0, y0, x1, y1)).convert("RGBA")
        recorte.alpha_composite(capa.crop((x0 - x, y0 - y, x1 - x, y1 - y)))
        imagen.paste(recorte.convert("RGB"), (x0, y0))

    def pastilla(self, texto, color, punto=None):
        """Etiqueta redondeada semitransparente, como "● En vivo". Se guardan para no redibujarlas en cada frame."""
        clave = (texto, color, punto)
        if clave not in self.pastillas:
            if len(self.pastillas) > 100:  # la cuenta regresiva genera textos nuevos todo el tiempo
                self.pastillas.clear()
            k = 3  # se dibuja más grande y se achica, para que los bordes queden suaves
            s = self.escala * k
            fuente = iconos.fuente_texto(round(13 * s), "semibold")
            alto, relleno = round(28 * s), round(12 * s)
            espacio_punto = round(15 * s) if punto else 0
            ancho = iconos.ancho_texto(texto, fuente) + 2 * relleno + espacio_punto
            capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
            lapiz = ImageDraw.Draw(capa)
            lapiz.rounded_rectangle([0, 0, ancho - 1, alto - 1], radius=alto // 2, fill=(15, 17, 21, 205))
            if punto:
                r = round(4 * s)
                lapiz.ellipse([relleno, alto / 2 - r, relleno + 2 * r, alto / 2 + r], fill=punto)
            lapiz.text((relleno + espacio_punto, alto / 2), texto, font=fuente, fill=color, anchor="lm")
            self.pastillas[clave] = capa.resize((round(ancho / k), round(alto / k)), Image.LANCZOS)
        return self.pastillas[clave]

    def crear_aviso(self, plato, calorias):
        """Tarjeta "Comida registrada" con el plato y las calorías."""
        k = 3
        s = self.escala * k
        ancho, alto = round(300 * s), round(64 * s)
        capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
        lapiz = ImageDraw.Draw(capa)
        lapiz.rounded_rectangle([0, 0, ancho - 1, alto - 1], radius=round(12 * s), fill=tema.TARJETA_2,
                                outline=tema.BORDE, width=max(1, round(s)))

        tamano_icono = round(26 * s)
        icono = iconos.icono(iconos.LISTO, tamano_icono, tema.ACENTO)
        capa.alpha_composite(icono, (round(16 * s), (alto - tamano_icono) // 2))

        x = round(54 * s)
        fuente_titulo = iconos.fuente_texto(round(13 * s), "semibold")
        fuente_detalle = iconos.fuente_texto(round(12 * s))
        lapiz.text((x, alto / 2 - 2 * s), "Comida registrada", font=fuente_titulo, fill=tema.TEXTO, anchor="ls")
        # Si el plato es muy largo, se recorta con "…" para que entre en la tarjeta
        detalle, sufijo = plato, f"  ·  {formato_kcal(calorias)} kcal"
        while len(detalle) > 1 and iconos.ancho_texto(detalle + sufijo, fuente_detalle) > ancho - x - 16 * s:
            detalle = detalle[:-2] + "…"
        lapiz.text((x, alto / 2 + 3 * s), detalle + sufijo, font=fuente_detalle, fill=tema.TEXTO_SUAVE, anchor="lt")
        return capa.resize((round(ancho / k), round(alto / k)), Image.LANCZOS)

    def actualizar_video(self):
        self.atender_pedidos()
        frame = self.camara.ultimo_frame()

        if frame is None:
            self.video.configure(image="", text=self.camara.estado)
            self.video.imagen = None
        elif frame is not self.frame_mostrado or (self.mostrar_voz and escucha is not None):
            # Con el recuadro de voz se redibuja siempre, para que la barra de volumen se mueva
            # Se achica el frame para que entre en el espacio disponible sin deformarse
            ancho, alto = self.marco_video.winfo_width(), self.marco_video.winfo_height()
            alto_frame, ancho_frame = frame.shape[:2]
            escala = min(ancho / ancho_frame, alto / alto_frame)
            if escala > 0:
                chico = cv2.resize(frame, (max(int(ancho_frame * escala), 1), max(int(alto_frame * escala), 1)))
                imagen = Image.fromarray(cv2.cvtColor(chico, cv2.COLOR_BGR2RGB))
                self.superposiciones(imagen)
                foto = ImageTk.PhotoImage(self.redondear(imagen))
                self.video.configure(image=foto, text="")
                self.video.imagen = foto  # tkinter necesita guardar una referencia o la imagen desaparece
            self.frame_mostrado = frame

        # Si se registró una comida nueva, aparece el aviso sobre el video
        if ultimo_registro is not self.registro_avisado:
            self.registro_avisado = ultimo_registro
            if ultimo_registro is not None:
                plato, calorias, _ = ultimo_registro
                self.aviso = (self.crear_aviso(plato, calorias), time.time())

        # Porcentaje de escena nueva (sirve para ajustar el umbral)
        if frame is not None:
            self.poner("escena", self.texto_escena,
                       text=f"Escena nueva: {self.camara.cambio_escena:.1%}  (se analiza desde {UMBRAL_ESCENA_NUEVA:.0%})")
        else:
            self.poner("escena", self.texto_escena, text="")

        hora, texto, tipo = estado_ia
        self.poner("ia_punto", self.punto_ia, text_color=COLORES_ESTADO[tipo])
        self.poner("ia_texto", self.texto_ia, text=texto)
        self.poner("ia_hora", self.hora_ia, text=hora)

        self.after(30, self.actualizar_video)

    def actualizar_hoy(self):
        # Se relee el Excel solo si cambió (o si pasó la medianoche y empezó otro día)
        modificacion = os.path.getmtime(ARCHIVO_EXCEL) if os.path.exists(ARCHIVO_EXCEL) else None
        hoy = date.today()

        if modificacion != self.ultima_modificacion or hoy != self.dia_mostrado:
            try:
                desde = hoy - timedelta(days=6)
                self.comidas_recientes = [c for c in leer_comidas() if c["momento"].date() >= desde]
            except Exception as exc:
                # Puede pasar si se lee justo mientras se está guardando; se reintenta en la próxima vuelta
                print("No se pudo leer el Excel:", exc)
            else:
                self.ultima_modificacion, self.dia_mostrado = modificacion, hoy
                self.mostrar_hoy()

        self.after(3000, self.actualizar_hoy)

    def mostrar_hoy(self):
        hoy = self.dia_mostrado
        comidas = sorted((c for c in self.comidas_recientes if c["momento"].date() == hoy), key=lambda c: c["momento"])
        total = sum(c["calorias"] for c in comidas)
        self.fecha_hoy.configure(text=f"{DIAS[hoy.weekday()]} {hoy:%d/%m}")

        # Anillo de progreso hacia la meta diaria; se pone amarillo si se pasa
        objetivo = configuracion.obtener("meta_calorias_diarias")
        progreso = total / objetivo
        anillo = dibujar_anillo(300, progreso, formato_kcal(total))
        self.anillo.configure(image=ctk.CTkImage(anillo, anillo, size=(96, 96)))
        self.porcentaje_meta.configure(text=f"{progreso:.0%} de tu meta")
        if progreso <= 1:
            self.resto_meta.configure(text=f"Quedan {formato_kcal(objetivo - total)} kcal")
        else:
            self.resto_meta.configure(text=f"{formato_kcal(total - objetivo)} kcal por encima")

        # Últimos 7 días, terminando hoy
        barras = []
        for dias_atras in range(6, -1, -1):
            dia = hoy - timedelta(days=dias_atras)
            del_dia = [c for c in self.comidas_recientes if c["momento"].date() == dia]
            barras.append((DIAS[dia.weekday()][0], f"{DIAS[dia.weekday()]} {dia:%d/%m}",
                           sum(c["calorias"] for c in del_dia), len(del_dia)))
        self.mini_semana.mostrar(barras)

        self.cantidad_hoy.configure(text=f"{len(comidas)} comida{'s' if len(comidas) != 1 else ''}" if comidas else "")

        for fila in self.lista_hoy.winfo_children():
            fila.destroy()

        if not comidas:
            ctk.CTkLabel(self.lista_hoy, text="Todavía no se registraron comidas hoy", font=tema.fuente(13),
                         text_color=tema.TEXTO_SUAVE).pack(pady=24)

        for comida in comidas:
            fila = ctk.CTkFrame(self.lista_hoy, fg_color=tema.TARJETA_2, corner_radius=tema.RADIO_CONTROL)
            fila.pack(fill="x", pady=4, padx=(0, 6))
            fila.grid_columnconfigure(1, weight=1)
            # Etiqueta según la hora (Desayuno, Almuerzo...); la hora exacta sigue estando en el historial
            ctk.CTkLabel(fila, text=tipo_de_comida(comida["momento"].hour), font=tema.fuente(11, "bold"),
                         fg_color=tema.ACENTO_OSCURO, text_color=tema.ACENTO_CLARO, corner_radius=6,
                         width=74, height=22).grid(row=0, column=0, padx=(10, 8), pady=10)
            ctk.CTkLabel(fila, text=comida["plato"], font=tema.fuente(13), text_color=tema.TEXTO,
                         anchor="w", justify="left", wraplength=150).grid(row=0, column=1, sticky="w")
            ctk.CTkLabel(fila, text=formato_kcal(comida["calorias"]), font=tema.fuente(13, "bold"),
                         text_color=tema.ACENTO).grid(row=0, column=2, padx=14)

    # --- Pedidos de los comandos de voz ---

    def atender_pedidos(self):
        while True:
            try:
                pedido, datos = self.pedidos.get_nowait()
            except queue.Empty:
                return
            try:
                self.atender(pedido, **datos)
            except Exception as exc:
                print("No se pudo mostrar lo que pidió el comando de voz:", exc)

    def atender(self, pedido, fecha=None):
        historial = self.secciones["Historial"]
        if pedido == "hoy":
            self.mostrar_seccion("Inicio")
        elif pedido == "dia":  # el historial de ese día
            self.mostrar_seccion("Historial")
            historial.cambiar_periodo("Día")
            historial.mover((fecha - date.today()).days)
        elif pedido == "semana":
            self.mostrar_seccion("Historial")
            historial.cambiar_periodo("Semana")
        elif pedido == "ayuda":
            if self.ayuda_voz is not None and self.ayuda_voz.winfo_exists():
                self.ayuda_voz.actualizar()
                self.ayuda_voz.lift()
            else:
                self.ayuda_voz = VentanaAyudaVoz(self)
        elif pedido == "meta":
            self.ajustes_guardados(False)
        elif pedido == "voz":
            self.ajustes_guardados(True)
        elif pedido == "registro":
            # Se fuerza a releer el Excel enseguida, sin esperar la próxima revisión
            self.ultima_modificacion = None
            historial.ultima_modificacion = None
            self.actualizar_hoy_ya()

    def actualizar_hoy_ya(self):
        modificacion = os.path.getmtime(ARCHIVO_EXCEL) if os.path.exists(ARCHIVO_EXCEL) else None
        try:
            desde = date.today() - timedelta(days=6)
            self.comidas_recientes = [c for c in leer_comidas() if c["momento"].date() >= desde]
            self.comidas_recientes += [{"momento": datetime.combine(f, h), "plato": p, "calorias": c}
                                       for f, h, p, c in pendientes]  # las que esperan que se cierre el Excel
        except Exception as exc:
            print("No se pudo leer el Excel:", exc)
            return
        self.ultima_modificacion, self.dia_mostrado = modificacion, date.today()
        self.mostrar_hoy()
        self.secciones["Historial"].comidas = leer_comidas()
        self.secciones["Historial"].mostrar()

    def cerrar(self):
        self.camara.detener.set()
        self.destroy()


class ControlVentana:
    """Lo que los comandos de voz pueden pedirle al programa (ver comandos.py). Se llama desde el hilo
    de voz, así que lo que toca la ventana se deja en la cola de pedidos y lo atiende la ventana."""

    def __init__(self, ventana, camara):
        self.ventana = ventana
        self.camara = camara

    def informar(self, texto, tipo="ok"):
        informar(texto, tipo)

    def mostrar(self, pedido, **datos):
        self.ventana.pedidos.put((pedido, datos))

    def meta_cambiada(self):
        self.ventana.pedidos.put(("meta", {}))

    def voz_cambiada(self):
        # Los audios guardados (el aviso "Analizando..." y las frases fijas) tienen la voz anterior
        habla.olvidar_frases_guardadas()
        self.ventana.pedidos.put(("voz", {}))

    def registro_cambiado(self, plato=None, calorias=None, borrada=False):
        global ultimo_plato, ultimo_registro
        if borrada:
            ultimo_plato = None  # si vuelve a aparecer ese plato, se registra de nuevo
        if plato is not None:
            ultimo_registro = (plato, calorias, time.time())  # aparece el aviso "Comida registrada"
        self.ventana.pedidos.put(("registro", {}))

    def analizar_ahora(self):
        if procesando.locked():
            return False
        self.camara.origen_pedido = "voz"
        self.camara.analizar_ya.set()
        return True

    def pausar_deteccion(self, pausar):
        if pausar:
            self.camara.pausada.set()
        else:
            self.camara.pausada.clear()


client = genai.Client()

if USAR_CAMARA_IP:
    URL_CAMARA = f"rtsp://{CAMARA_USUARIO}:{CAMARA_PASSWORD}@{CAMARA_IP}:554/media/video1"
    voz.url_audio_camara = os.environ.get("MORFIA_URL_AUDIO_CAMARA", URL_CAMARA)

def preparar_parlante():
    # Se abre la sesión de audio al arrancar, así se detecta enseguida si el parlante está bloqueado
    if parlante is None:  # con la webcam la voz sale por la PC
        return
    try:
        parlante.preparar()
    except Exception as exc:
        if "503" in str(exc):
            informar("El parlante de la cámara está bloqueado: reiniciá la cámara para recuperar la voz", "aviso")
        else:
            print("No se pudo abrir el audio de la cámara (se reintenta con el primer plato):", exc)


tema.configurar()
camara = Camara()
# Con la webcam de la computadora, la cámara suele apuntar a la persona y no a la mesa: cada movimiento
# parecería un plato nuevo. Por eso la detección automática empieza en pausa y se analiza a pedido
# ("MorfIA, analizá el plato", tecla E o botón). Con MORFIA_DETECCION=auto se activa igual.
if not USAR_CAMARA_IP and os.environ.get("MORFIA_DETECCION", "").lower() != "auto":
    camara.pausada.set()
    informar("Con la webcam, la detección automática empieza en pausa. Decí \"MorfIA, analizá el plato\" "
             "o tocá Analizar ahora. Para que detecte sola: \"MorfIA, reanudá la detección\".", "espera")
camara.start()
threading.Thread(target=preparar_parlante, daemon=True).start()
escucha = None
ventana = Ventana(camara)

# Comandos de voz: si el micrófono o sus librerías fallan, el resto del programa sigue funcionando
try:
    escucha = voz.Escucha(Ejecutor(ControlVentana(ventana, camara)))
    escucha.iniciar()
except Exception as exc:
    print("No se pudieron iniciar los comandos de voz:", exc)

ventana.mainloop()
if escucha is not None:
    escucha.activo = False
camara.join(timeout=2)  # le damos un momento para soltar la cámara
if parlante is not None:
    parlante.cerrar()

# Si alguna comida no se pudo guardar porque el Excel estaba abierto, último intento antes de salir
if not guardar_pendientes():
    print("Estas comidas no se pudieron guardar porque el Excel estaba abierto:")
    for fecha, hora, plato, calorias in pendientes:
        print(f"  {fecha:%d/%m/%Y} {hora:%H:%M} - {plato} ({calorias} kcal)")
