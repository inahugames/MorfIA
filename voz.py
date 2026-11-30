import os
import shutil
import subprocess
import threading
import time
from collections import deque

import numpy as np
import speech_recognition as sr

import configuracion
import habla
import ia_texto
import interprete
import metricas
from interprete import Comando, interpretar, separar_activacion


# Comandos de voz: escucha todo el tiempo desde el micrófono de la PC o desde el de la cámara IP,
# detecta la palabra para hablarle ("MorfIA" o la que se haya elegido), transcribe la frase con el
# reconocedor de Google (español de Argentina) y le pasa el comando a comandos.py.
#
# Todo lo que pasa se publica en `estado`, que la ventana dibuja en un recuadro sobre el video
# para ver en vivo qué está escuchando el programa.

# De dónde se escucha: "pc" (micrófono de la computadora) o "camara" (micrófono de la cámara IP).
# Se elige con la variable de entorno MORFIA_MICROFONO; el número de micrófono de la PC con
# MORFIA_INDICE_MICROFONO (para ver la lista: py listar_microfonos.py)
FUENTE_MICROFONO = os.environ.get("MORFIA_MICROFONO", "pc").lower()
INDICE_MICROFONO = int(os.environ["MORFIA_INDICE_MICROFONO"]) if os.environ.get("MORFIA_INDICE_MICROFONO") else None
# Si MORFIA_SIN_PALABRA=1, no hace falta decir el nombre: cualquier frase se toma como comando
# (cómodo con auricular; con un micrófono abierto puede activarse con la conversación)
EXIGIR_PALABRA_ACTIVACION = os.environ.get("MORFIA_SIN_PALABRA", "") not in ("1", "si", "true")
USAR_IA_PARA_COMANDOS = True        # si el intérprete por reglas no entiende, se le pregunta a la IA
IDIOMA_RECONOCIMIENTO = "es-AR"
FRECUENCIA_MUESTREO = 16000         # Hz, suficiente para voz
SEGUNDOS_MAXIMO_FRASE = 8           # una frase más larga se corta
SEGUNDOS_ESPERA_COMANDO = 6         # después de decir solo "MorfIA", cuánto se espera el comando
SEGUNDOS_ESPERA_CONFIRMACION = 8    # cuánto se espera un "sí" o "no" (cuenta desde que MorfIA termina de preguntar)
# Umbral de voz (la rayita amarilla del recuadro): a partir de qué volumen se considera que alguien habla.
# Se calcula a partir del ruido de fondo y se ajusta SOLO en los silencios: si se ajustara mientras uno
# habla, subiría con la propia voz y cortaría la frase por la mitad. Con MORFIA_UMBRAL se puede fijar a mano.
FACTOR_UMBRAL = 3.0                 # el umbral queda en 3 veces el ruido de fondo...
UMBRAL_MINIMO = 150                 # ...pero nunca por debajo de esto (si no, cualquier ruidito es "voz")
UMBRAL_MAXIMO = 900                 # ...ni por encima de esto (si no, la voz normal no llega)
UMBRAL_FIJO = float(os.environ["MORFIA_UMBRAL"]) if os.environ.get("MORFIA_UMBRAL") else None
SEGUNDOS_PAUSA_FIN_FRASE = 1.0      # silencio que marca el fin de una frase (después del nombre se suele hacer una pausa)
SEGUNDOS_ESPERA_RESTO = 4           # si la frase quedó a medias ("MorfIA, agregá..."), cuánto se espera el resto
# Palabras con las que una frase no puede terminar: si termina así, se cortó y falta el resto
TERMINA_INCOMPLETA = {"de", "del", "con", "a", "al", "una", "un", "unos", "unas", "el", "la", "los", "las", "y",
                      "que", "por", "en", "mi", "tu", "es", "son", "tenia", "eran"}
FRASE_TE_ESCUCHO = "¿Sí? Te escucho."
FFMPEG = shutil.which("ffmpeg")
url_audio_camara = None             # lo completa proyecto.py si se usa la cámara IP


# --- Estado visible en pantalla ---

class EstadoVoz:
    """Lo que muestra el recuadro de voz sobre el video. Se actualiza desde el hilo de voz."""

    def __init__(self):
        self._candado = threading.Lock()
        self.fuente = FUENTE_MICROFONO
        self.estado = "iniciando"        # iniciando, escuchando, oyendo, reconociendo, esperando_comando,
        #                                  esperando_confirmacion, error
        self.detalle = ""
        self.nivel = 0.0                 # volumen actual del micrófono
        self.umbral = 300.0              # a partir de qué volumen se considera voz
        self.ultimo_texto = ""
        self.ultimo_comando = ""
        self.momento_texto = 0.0
        self.historial = deque(maxlen=4)  # últimas frases: (texto, resultado)

    def cambiar(self, estado, detalle=""):
        with self._candado:
            self.estado, self.detalle = estado, detalle

    def frase(self, texto, resultado):
        with self._candado:
            self.ultimo_texto, self.ultimo_comando = texto, resultado
            self.momento_texto = time.time()
            self.historial.appendleft((texto, resultado))

    def copia(self):
        with self._candado:
            return {
                "fuente": self.fuente, "estado": self.estado, "detalle": self.detalle,
                "nivel": self.nivel, "umbral": self.umbral, "ultimo_texto": self.ultimo_texto,
                "ultimo_comando": self.ultimo_comando, "momento_texto": self.momento_texto,
                "historial": list(self.historial), "nombre": interprete.nombre_actual(),
            }


estado = EstadoVoz()


# --- Fuentes de audio ---

class _MedidorNivel:
    """Envuelve el flujo de audio para medir el volumen de cada bloque (para la barra del recuadro)."""

    def __init__(self, flujo, escucha):
        self.flujo, self.escucha = flujo, escucha

    def read(self, tamanio):
        datos = self.flujo.read(tamanio)
        if datos:
            muestras = np.frombuffer(datos[: len(datos) // 2 * 2], dtype=np.int16).astype(np.float32)
            estado.nivel = float(np.sqrt(np.mean(muestras ** 2))) if muestras.size else 0.0
            esperando_voz = estado.estado in ("escuchando", "esperando_comando", "esperando_confirmacion")
            if esperando_voz and estado.nivel <= self.escucha.reconocedor.energy_threshold:
                self.escucha.actualizar_ruido(estado.nivel)  # solo en silencio
            estado.umbral = float(self.escucha.reconocedor.energy_threshold)
            if esperando_voz and estado.nivel > estado.umbral:
                estado.cambiar("oyendo")
        return datos

    def close(self):
        self.flujo.close()


class _FlujoProceso:
    def __init__(self, salida, ancho):
        self.salida, self.ancho = salida, ancho

    def read(self, cuadros):
        """Devuelve exactamente `cuadros` muestras (o menos si se cortó la transmisión)."""
        faltan, partes = cuadros * self.ancho, []
        while faltan > 0:
            parte = self.salida.read(faltan)
            if not parte:
                break
            partes.append(parte)
            faltan -= len(parte)
        return b"".join(partes)

    def close(self):
        self.salida.close()


class MicrofonoCamara(sr.AudioSource):
    """Toma el audio de la cámara IP por RTSP usando ffmpeg y lo entrega como un micrófono más."""

    def __init__(self, url):
        if FFMPEG is None:
            raise RuntimeError("Para usar el micrófono de la cámara hace falta instalar ffmpeg")
        self.url = url
        self.SAMPLE_RATE = FRECUENCIA_MUESTREO
        self.SAMPLE_WIDTH = 2
        self.CHUNK = 1024
        self.stream = None
        self.proceso = None

    def __enter__(self):
        transporte = ["-rtsp_transport", "tcp"] if self.url.startswith("rtsp") else []
        self.proceso = subprocess.Popen(
            [FFMPEG, "-loglevel", "error", *transporte, "-i", self.url,
             "-vn", "-ac", "1", "-ar", str(self.SAMPLE_RATE), "-f", "s16le", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )
        self.stream = _FlujoProceso(self.proceso.stdout, self.SAMPLE_WIDTH)
        return self

    def __exit__(self, *_):
        if self.proceso:
            self.proceso.kill()
        self.stream = None


class _FlujoSounddevice:
    def __init__(self, flujo):
        self.flujo = flujo

    def read(self, cuadros):
        datos, _desbordado = self.flujo.read(cuadros)
        return bytes(datos)

    def close(self):
        self.flujo.stop()
        self.flujo.close()


class MicrofonoPC(sr.AudioSource):
    """Micrófono de la computadora usando sounddevice (no necesita PyAudio ni compilar nada)."""

    def __init__(self, indice=None):
        self.indice = indice
        self.SAMPLE_RATE = FRECUENCIA_MUESTREO
        self.SAMPLE_WIDTH = 2
        self.CHUNK = 1024
        self.stream = None

    def __enter__(self):
        import sounddevice
        flujo = sounddevice.RawInputStream(samplerate=self.SAMPLE_RATE, channels=1, dtype="int16",
                                           blocksize=self.CHUNK, device=self.indice)
        flujo.start()
        self.stream = _FlujoSounddevice(flujo)
        return self

    def __exit__(self, *_):
        if self.stream:
            self.stream.close()
        self.stream = None


def crear_fuente():
    if FUENTE_MICROFONO == "camara":
        if not url_audio_camara:
            raise RuntimeError("El micrófono de la cámara solo funciona con la cámara IP")
        return MicrofonoCamara(url_audio_camara)
    return MicrofonoPC(INDICE_MICROFONO)


# --- Bucle de escucha ---

class Escucha:
    def __init__(self, ejecutor):
        self.ejecutor = ejecutor
        # Palabra de activación elegida por voz en otra sesión ("tu nombre es Jarvis")
        interprete.configurar_nombre(configuracion.obtener("nombre_activacion"))
        self.reconocedor = sr.Recognizer()
        self.reconocedor.pause_threshold = SEGUNDOS_PAUSA_FIN_FRASE
        # El ajuste automático de la librería también sube el umbral mientras uno habla y corta las frases:
        # se desactiva y el umbral se maneja con actualizar_ruido()
        self.reconocedor.dynamic_energy_threshold = False
        self.ruido = None
        self.esperando_comando_hasta = 0.0         # después de decir solo "MorfIA"
        self.fragmento = None                      # comienzo de una frase que quedó cortada
        self.fragmento_hasta = 0.0
        self.confirmacion = None                   # (accion_si, texto_si_no) cuando se espera "sí"/"no"
        self.confirmacion_hasta = 0.0
        self.confirmacion_repreguntada = False     # si ya se dijo "No te escuché bien" una vez
        self.activo = True

    def iniciar(self):
        threading.Thread(target=self._bucle, daemon=True).start()

    # -- escucha con reconexión
    def _bucle(self):
        while self.activo:
            try:
                fuente = crear_fuente()
                with fuente:
                    fuente.stream = _MedidorNivel(fuente.stream, self)
                    estado.cambiar("calibrando", "silencio, por favor")
                    self.calibrar(fuente)
                    estado.cambiar("escuchando")
                    while self.activo:
                        self._escuchar_una_frase(fuente)
            except Exception as exc:
                print("Problema con el micrófono:", exc)
                estado.cambiar("error", str(exc)[:60])
                time.sleep(5)

    # -- umbral de voz
    def calibrar(self, fuente):
        """Mide un segundo de ruido de fondo para fijar el umbral inicial."""
        niveles = []
        for _ in range(int(fuente.SAMPLE_RATE / fuente.CHUNK)):  # un segundo de audio
            datos = fuente.stream.read(fuente.CHUNK)
            if not datos:
                break
            niveles.append(estado.nivel)
        self.ruido = float(np.median(niveles)) if niveles else 100.0
        self._fijar_umbral()

    def actualizar_ruido(self, nivel):
        if self.ruido is None:
            return
        # Promedio lento (unos 3 segundos), para seguir cambios del ambiente sin saltar por un golpe
        self.ruido = 0.98 * self.ruido + 0.02 * nivel
        self._fijar_umbral()

    def _fijar_umbral(self):
        if UMBRAL_FIJO is not None:
            self.reconocedor.energy_threshold = UMBRAL_FIJO
        else:
            self.reconocedor.energy_threshold = min(max(self.ruido * FACTOR_UMBRAL, UMBRAL_MINIMO), UMBRAL_MAXIMO)

    def _espera_activa(self):
        ahora = time.time()
        # Mientras MorfIA todavía está diciendo la pregunta ("¿Borro...? Decí sí o no"), el tiempo
        # para responder no corre: empieza a contar cuando termina de hablar
        if habla.ocupada():
            if self.confirmacion:
                self.confirmacion_hasta = max(self.confirmacion_hasta, ahora + SEGUNDOS_ESPERA_CONFIRMACION)
            if self.esperando_comando_hasta > ahora:
                self.esperando_comando_hasta = max(self.esperando_comando_hasta, ahora + SEGUNDOS_ESPERA_COMANDO)
        if self.confirmacion and ahora < self.confirmacion_hasta:
            return self.confirmacion_hasta - ahora
        if self.fragmento and ahora < self.fragmento_hasta:
            return self.fragmento_hasta - ahora
        if ahora < self.esperando_comando_hasta:
            return self.esperando_comando_hasta - ahora
        return None

    def _esperar_que_termine_de_hablar(self, fuente):
        """Mientras MorfIA habla, el micrófono se sigue leyendo pero no se graba nada.

        Antes se grababa igual y después se descartaba la grabación si coincidía con la voz de MorfIA.
        El problema: la grabación empezaba con su voz y seguía hasta el primer silencio, así que si uno
        contestaba "sí" apenas terminaba la pregunta, el "sí" quedaba en la misma grabación y se tiraba
        todo como "(era la voz de MorfIA)". Ahora la grabación recién arranca cuando MorfIA terminó.
        """
        if not habla.tapa_el_microfono():
            return False
        inicio = time.time()
        estado.cambiar("hablando")
        while self.activo and habla.tapa_el_microfono():
            if not fuente.stream.read(fuente.CHUNK):
                raise RuntimeError("se cortó el audio")
        # El tiempo para contestar ("¿Borro...? Decí sí o no", o "¿Sí? Te escucho") empieza ahora que
        # terminó de hablar, no cuando se mandó la pregunta (generarla y decirla tarda varios segundos)
        ahora = time.time()
        if self.confirmacion:
            self.confirmacion_hasta = max(self.confirmacion_hasta, ahora + SEGUNDOS_ESPERA_CONFIRMACION)
        if self.esperando_comando_hasta > inicio:
            self.esperando_comando_hasta = max(self.esperando_comando_hasta, ahora + SEGUNDOS_ESPERA_COMANDO)
        return True

    def _escuchar_una_frase(self, fuente):
        # Si se esperaba el resto de una frase cortada y no llegó, se procesa lo que se tenía
        if self.fragmento and time.time() >= self.fragmento_hasta:
            fragmento, self.fragmento = self.fragmento, None
            self._resolver(fragmento, fragmento, puede_esperar=False)

        if self._esperar_que_termine_de_hablar(fuente):
            return  # se vuelve a calcular cuánto esperar, ahora que terminó de hablar

        espera = self._espera_activa()
        if self.fragmento and espera is not None and not self.confirmacion:
            estado.cambiar("esperando_comando", "seguí, te escucho")
        elif espera is None:
            if self.confirmacion:  # se venció el tiempo para confirmar
                self.confirmacion = None
                estado.frase("(sin respuesta)", "cancelado")
            estado.cambiar("escuchando")
        elif self.confirmacion:
            estado.cambiar("esperando_confirmacion", "decí sí o no")
        else:
            estado.cambiar("esperando_comando", "decí el comando")

        try:
            audio = self.reconocedor.listen(fuente, timeout=espera,
                                            phrase_time_limit=SEGUNDOS_MAXIMO_FRASE)
        except sr.WaitTimeoutError:
            return
        fin = time.time()
        duracion = len(audio.frame_data) / (audio.sample_rate * audio.sample_width)
        if duracion == 0:
            raise RuntimeError("se cortó el audio")

        # Si MorfIA estaba hablando mientras se grababa, lo que se oyó es su propia voz
        if habla.se_superpone_con_habla(fin - duracion, fin):
            estado.frase("(era la voz de MorfIA)", "ignorado")
            return

        # Si se estaba esperando un "sí" o "no", cuenta cuándo empezó a hablar, no cuándo terminó
        # el reconocimiento (que tarda un segundo o más): si no, un "sí" dicho a tiempo llegaba tarde
        inicio = fin - duracion
        esperaba_confirmacion = self.confirmacion is not None and inicio < self.confirmacion_hasta

        estado.cambiar("reconociendo", f"{duracion:.1f} s de audio")
        cronometro = metricas.Cronometro()
        try:
            texto, opciones = self._transcribir(audio)
        except sr.UnknownValueError:
            estado.frase("(no se entendió)", "")
            metricas.registrar("reconocimiento", "", "no_entendido", cronometro.segundos())
            if esperaba_confirmacion:
                self._repreguntar()
            return
        except sr.RequestError as exc:
            estado.frase("(sin conexión con el reconocedor)", str(exc)[:40])
            metricas.registrar("reconocimiento", "", "error_conexion", cronometro.segundos())
            return
        metricas.registrar("reconocimiento", texto, "ok", cronometro.segundos(), f"{duracion:.1f}")
        print("Oí:", texto)
        self._procesar(texto, opciones, esperaba_confirmacion)

    def _transcribir(self, audio):
        """Pide a Google varias transcripciones posibles. Devuelve (la elegida, todas).

        Se prefiere la que empieza con el nombre: Google a veces lo escribe como otra palabra en su primera
        opción, pero bien en la segunda o la tercera. Si ninguna lo tiene, se usa la más probable.
        Todas sirven para las confirmaciones: un "sí" suelto a veces aparece recién en la segunda opción.
        """
        resultado = self.reconocedor.recognize_google(audio, language=IDIOMA_RECONOCIMIENTO, show_all=True)
        opciones = [a["transcript"] for a in (resultado or {}).get("alternative", []) if a.get("transcript")]
        if not opciones:
            raise sr.UnknownValueError()
        for opcion in opciones:
            if separar_activacion(opcion)[0]:
                return opcion, opciones
        return opciones[0], opciones

    def _repreguntar(self):
        """No se entendió la respuesta a una confirmación: se pregunta de nuevo una vez (después ya no,
        para no quedar en un ida y vuelta si lo que se oye es ruido)."""
        if self.confirmacion and not self.confirmacion_repreguntada:
            self.confirmacion_repreguntada = True
            habla.decir_en_cola("No te escuché bien. Decí sí o no.", fija=True, para_repetir=False)

    # -- de texto a acción
    def _procesar(self, texto, opciones=None, esperaba_confirmacion=None):
        if esperaba_confirmacion is None:
            esperaba_confirmacion = self.confirmacion is not None and time.time() < self.confirmacion_hasta
        en_espera = time.time() < self.esperando_comando_hasta

        if esperaba_confirmacion and self.confirmacion is not None:
            accion, texto_no = self.confirmacion
            respuesta = interprete.respuesta_confirmacion(opciones or [texto])
            metricas.registrar("confirmacion", texto, respuesta or "no_claro", 0.0)
            if respuesta == "si":
                self.confirmacion = None
                estado.frase(texto, "confirmado")
                accion()
                return
            if respuesta == "no":
                self.confirmacion = None
                estado.frase(texto, "cancelado")
                habla.decir_en_cola(texto_no)
                return
            # No es ni "sí" ni "no". Antes esto cancelaba la confirmación (un "MorfIA" suelto, ruido o
            # el eco de la propia voz bastaban para cancelar). Ahora: si es otro comando con el nombre
            # adelante, se cancela y se hace ese comando; si no, se sigue esperando el "sí" o el "no"
            activa, resto = separar_activacion(texto)
            if not (activa and interpretar(resto).intencion not in ("desconocido", "vacio")):
                estado.frase(texto, "decí sí o no")
                self._repreguntar()
                return
            self.confirmacion = None
            estado.frase(texto, "confirmación cancelada por otro comando")

        activa, resto = separar_activacion(texto)

        # Continuación de una frase que había quedado cortada: se une con lo anterior
        if self.fragmento and time.time() < self.fragmento_hasta:
            fragmento, self.fragmento = self.fragmento, None
            continuacion = resto if activa else interprete.normalizar(texto)
            # En el recuadro se ve la frase completa, armada con las dos partes
            self._resolver(f"{fragmento} {continuacion}".strip(), f"{fragmento} … {texto}", puede_esperar=False)
            return

        if not activa and not en_espera and EXIGIR_PALABRA_ACTIVACION:
            estado.frase(texto, "sin palabra de activación, ignorado")
            return
        if activa and not resto:
            # Dijo solo el nombre: avisamos que escuchamos y esperamos el comando
            estado.frase(texto, "activado")
            habla.decir_en_cola(FRASE_TE_ESCUCHO, fija=True, para_repetir=False)
            self.esperando_comando_hasta = time.time() + SEGUNDOS_ESPERA_COMANDO
            return
        self.esperando_comando_hasta = 0.0
        self._resolver(resto if activa else interprete.normalizar(texto), texto, puede_esperar=True)

    def _parece_incompleta(self, frase, comando):
        palabras = frase.split()
        if not palabras:
            return False
        if palabras[-1] in TERMINA_INCOMPLETA:  # "agregá una banana de..."
            return True
        if comando.intencion == "agregar_comida" and not comando.datos.get("plato"):
            return True
        # Pocas palabras que no forman ningún comando ("MorfIA, agregá"): seguramente falta el resto
        return comando.intencion == "desconocido" and len(palabras) <= 3

    def _resolver(self, frase, texto, puede_esperar):
        cronometro = metricas.Cronometro()
        comando = interpretar(frase)
        if puede_esperar and self._parece_incompleta(frase, comando):
            self.fragmento = frase
            self.fragmento_hasta = time.time() + SEGUNDOS_ESPERA_RESTO
            estado.frase(texto, "esperando el resto de la frase")
            return
        origen = "reglas"
        if comando.intencion == "desconocido" and USAR_IA_PARA_COMANDOS:
            estado.cambiar("reconociendo", "consultando a la IA")
            comando, origen = self._interpretar_con_ia(comando.texto), "ia"
        metricas.registrar("comando", frase, comando.intencion, cronometro.segundos(), origen)
        estado.frase(texto, comando.intencion)

        pendiente = self.ejecutor.ejecutar(comando)
        if pendiente:  # el comando pide confirmación (por ejemplo, borrar)
            self.confirmacion = pendiente
            self.confirmacion_hasta = time.time() + SEGUNDOS_ESPERA_CONFIRMACION
            self.confirmacion_repreguntada = False

    def _interpretar_con_ia(self, texto):
        try:
            r = ia_texto.interpretar_comando(texto)
        except Exception as exc:
            print("La IA no pudo interpretar el comando:", exc)
            return Comando("desconocido", texto=texto)
        datos = {}
        if r.calorias:
            datos["calorias"] = r.calorias
        if r.plato:
            datos["plato"] = r.plato
        if r.dia:
            datos["dia"] = r.dia.lower()
        return Comando(r.intencion, datos, texto)
