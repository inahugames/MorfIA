import threading
import time

from backchannel_rtp import RtpBoundaryPlan, RtpPacer, RtpPacketizer
from onvif_play import file_audio, open_backchannel_transport
from rtsp_backchannel.playback import _select_codec


# Parlante de la cámara con una sola sesión de audio abierta mientras el programa funciona.
#
# play_file abre y cierra una sesión por cada audio (dos por comida: el aviso y la respuesta).
# Tu cámara a veces no contesta al cerrarla y deja el parlante bloqueado hasta reiniciarla,
# así que acá la sesión se abre una vez y se reutiliza. La librería la mantiene viva sola,
# mandándole un mensaje a la cámara cada 30 segundos. Si la sesión se cae, se abre otra.

FRECUENCIA = 8000           # lo único que acepta la cámara
MUESTRAS_POR_PAQUETE = 320  # 40 ms de audio por paquete, igual que play_file


class Parlante:
    def __init__(self, host, usuario, password, volumen=1.0):
        self.host = host
        self.usuario = usuario
        self.password = password
        self.volumen = volumen
        self.candado = threading.Lock()  # un solo audio a la vez
        self.sesion = None
        self.formato = None
        self.empaquetador = None
        self.fin_ultimo_audio = None

    def preparar(self):
        """Abre la sesión de antemano, para que el primer audio no tenga que esperar."""
        with self.candado:
            self._abrir()

    def reproducir(self, archivo):
        with self.candado:
            try:
                self._abrir()
                self._enviar(archivo)
            except Exception:
                # Se descarta la sesión; el próximo audio abre una nueva
                self._cerrar()
                raise

    def cerrar(self):
        with self.candado:
            self._cerrar()

    def _abrir(self):
        if self.sesion is not None and not self.sesion.closed and self.sesion.keepalive_failure is None:
            return
        self._cerrar()

        sesion = open_backchannel_transport(self.host, self.usuario, self.password, transport="tcp")
        # Mismo formato que elegiría play_file (en tu cámara, PCMU, que es el que suena bien)
        seleccion = _select_codec(sesion.send_track)
        self.sesion = sesion
        self.formato = seleccion.codec
        self.empaquetador = RtpPacketizer(seleccion.payload_type)
        self.fin_ultimo_audio = None

    def _enviar(self, archivo):
        datos = file_audio(archivo, self.formato, self.volumen, FRECUENCIA)
        paquetes = RtpBoundaryPlan.fixed(datos, MUESTRAS_POR_PAQUETE, sample_rate=FRECUENCIA,
                                         bytes_per_sample=1).packets

        # Entre un audio y el siguiente, la marca de tiempo avanza lo que pasó de verdad,
        # así la cámara entiende que hubo un silencio y no que el audio sigue de corrido
        if self.fin_ultimo_audio is not None:
            silencio = int((time.monotonic() - self.fin_ultimo_audio) * FRECUENCIA)
            anterior = self.empaquetador
            self.empaquetador = RtpPacketizer(anterior.payload_type, ssrc=anterior.ssrc, sequence=anterior.sequence,
                                              timestamp=(anterior.timestamp + silencio) & 0xFFFFFFFF)

        # Mismo ritmo que play_file: cada paquete sale cuando le toca sonar
        ritmo = RtpPacer(FRECUENCIA, mode="rebase")
        for numero, paquete in enumerate(paquetes):
            self.sesion.check_keepalive()
            ritmo.wait(paquete.samples)
            # La marca del primer paquete le indica a la cámara que empieza un audio nuevo
            self.sesion.send_rtp(self.empaquetador.build(paquete.payload, paquete.samples, marker=(numero == 0)))
        ritmo.finish()
        self.fin_ultimo_audio = time.monotonic()

    def _cerrar(self):
        if self.sesion is None:
            return
        try:
            self.sesion.close()
        except Exception as exc:
            print("No se pudo cerrar bien la sesión de audio de la cámara:", exc)
        finally:
            self.sesion = None
