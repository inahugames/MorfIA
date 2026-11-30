import hashlib
import os
import queue
import subprocess
import threading
import time

import edge_tts
from gtts import gTTS

import configuracion
import logo


# Todo lo que MorfIA dice en voz alta pasa por acá: convierte el texto en audio y lo reproduce por el
# parlante de la cámara o, si se usa la cámara de la computadora, por los parlantes de la PC.
# También lleva la cuenta de cuándo está hablando, para que el reconocimiento de voz no confunda
# la voz de MorfIA con una orden del usuario (eco).

CARPETA = os.path.dirname(os.path.abspath(__file__))
VELOCIDAD_VOZ = "+0%"  # por ejemplo "-10%" para que hable más despacio
MILISEGUNDOS_SILENCIO_INICIAL = 500  # si las primeras sílabas se siguen cortando, subilo
# Después de hablar, cuánto se sigue ignorando el micrófono: el parlante de la cámara reproduce con
# un poco de demora, así que su voz se sigue oyendo un instante después de que terminamos de mandarla
SEGUNDOS_MARGEN_ECO = 1.0
# Con auricular (MORFIA_AURICULAR=1) el micrófono no oye los parlantes: no hace falta ignorarlo
# mientras MorfIA habla, y se le puede hablar encima
CON_AURICULAR = os.environ.get("MORFIA_AURICULAR", "") in ("1", "si", "true")
# Frases que se repiten siempre igual: se generan una vez y se guardan acá
# (se borran solas si se cambia la voz en los ajustes)
CARPETA_FRASES = os.path.join(CARPETA, "frases_voz")

parlante = None              # Parlante de la cámara, o None para usar los parlantes de la PC
_candado = threading.Lock()  # un solo audio a la vez
hablando = threading.Event()
fin_ultima_habla = 0.0
ultimo_mensaje = ""          # para el comando "repetí"


def texto_a_audio(texto, archivo="respuesta.wav"):
    voz = os.path.splitext(archivo)[0] + "_voz.mp3"
    # Si la IA dice su nombre, se escribe como se pronuncia (si no, la voz lo deletrea "Morf I A")
    texto = texto.replace(logo.NOMBRE, logo.NOMBRE_HABLADO)

    # Voz neural de Microsoft Edge (gratis, sin API key). Si falla, por ejemplo sin internet
    # o si Microsoft cambia el servicio, se usa la voz de Google Traductor de antes
    try:
        edge_tts.Communicate(texto, configuracion.obtener("voz"), rate=VELOCIDAD_VOZ).save_sync(voz)
    except Exception as exc:
        print("No se pudo generar la voz de Edge, usando gTTS:", exc)
        gTTS(text=texto, lang="es", tld="com.ar").save(voz)

    # Silencio al principio: la cámara tarda un momento en arrancar el parlante, y sin esto
    # las primeras sílabas se entrecortan
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", voz,
         "-af", f"adelay={MILISEGUNDOS_SILENCIO_INICIAL}:all=1", "-ac", "1", archivo],
        check=True, capture_output=True, timeout=30,
    )
    os.remove(voz)
    return archivo


def reproducir(archivo):
    """Reproduce un .wav por el parlante de la cámara o de la PC, y espera a que termine."""
    global fin_ultima_habla
    with _candado:
        hablando.set()
        try:
            if parlante is not None:
                parlante.reproducir(archivo)
            else:
                import winsound
                winsound.PlaySound(archivo, winsound.SND_FILENAME)
        finally:
            fin_ultima_habla = time.time()
            hablando.clear()


def audio_de_frase(texto):
    """Audio de una frase fija (por ejemplo "¿Sí? Te escucho"), generado una sola vez."""
    os.makedirs(CARPETA_FRASES, exist_ok=True)
    archivo = os.path.join(CARPETA_FRASES, hashlib.md5(texto.encode("utf-8")).hexdigest()[:12] + ".wav")
    if not os.path.exists(archivo):
        texto_a_audio(texto, archivo)
    return archivo


def olvidar_frases_guardadas():
    """Se llama al cambiar la voz: las frases guardadas tienen la voz anterior."""
    if os.path.isdir(CARPETA_FRASES):
        for nombre in os.listdir(CARPETA_FRASES):
            try:
                os.remove(os.path.join(CARPETA_FRASES, nombre))
            except OSError as exc:
                print("No se pudo borrar una frase con la voz anterior:", exc)


def decir(texto, fija=False, para_repetir=True):
    """Dice un texto y espera a que termine. Si falla el audio, lo avisa en la consola y sigue."""
    global ultimo_mensaje
    if not texto:
        return
    print(f"{logo.NOMBRE}:", texto)
    if para_repetir:
        ultimo_mensaje = texto
    try:
        archivo = audio_de_frase(texto) if fija else texto_a_audio(texto, os.path.join(CARPETA, "respuesta_comando.wav"))
        reproducir(archivo)
    except Exception as exc:
        print("No se pudo decir la respuesta:", exc)


# Las respuestas a los comandos se dicen en otro hilo, en orden, así el micrófono sigue escuchando
# mientras MorfIA habla (por ejemplo, para cortar una respuesta larga con otra pregunta)
_cola = queue.Queue()
_por_decir = 0  # frases en la cola o sonando
_cola_iniciada = False


def _decir_de_la_cola():
    global _por_decir
    while True:
        texto, fija, para_repetir = _cola.get()
        try:
            decir(texto, fija, para_repetir)
        finally:
            _por_decir -= 1


def decir_en_cola(texto, fija=False, para_repetir=True):
    global _cola_iniciada, _por_decir
    if not texto:
        return
    if not _cola_iniciada:
        threading.Thread(target=_decir_de_la_cola, daemon=True).start()
        _cola_iniciada = True
    _por_decir += 1
    _cola.put((texto, fija, para_repetir))


def ocupada():
    """True mientras MorfIA tiene algo para decir o está hablando."""
    return _por_decir > 0 or hablando.is_set()


def tapa_el_microfono():
    """True si lo que oiga el micrófono ahora puede ser la voz de MorfIA (está por hablar, hablando
    o recién terminó). Con auricular nunca, porque el micrófono no oye los parlantes."""
    if CON_AURICULAR:
        return False
    return ocupada() or time.time() < fin_ultima_habla + SEGUNDOS_MARGEN_ECO


def se_superpone_con_habla(inicio, fin):
    """True si un audio grabado entre inicio y fin pudo haber captado la voz de MorfIA."""
    if CON_AURICULAR:
        return False
    if hablando.is_set():
        return True
    return inicio < fin_ultima_habla + SEGUNDOS_MARGEN_ECO
