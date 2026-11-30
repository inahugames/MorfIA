import csv
import os
import threading
import time
from datetime import datetime


# Cada análisis de plato, cada frase reconocida y cada comando de voz queda anotado en metricas.csv,
# con cuánto tardó y cómo terminó. Con eso se arman las tablas de Resultados del trabajo
# (ver resumen_metricas.py).

ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "metricas.csv")
COLUMNAS = ["momento", "tipo", "detalle", "resultado", "segundos", "extra"]
_candado = threading.Lock()


def registrar(tipo, detalle="", resultado="", segundos=None, extra=""):
    try:
        with _candado:
            nuevo = not os.path.exists(ARCHIVO)
            with open(ARCHIVO, "a", newline="", encoding="utf-8") as archivo:
                escritor = csv.writer(archivo)
                if nuevo:
                    escritor.writerow(COLUMNAS)
                escritor.writerow([datetime.now().isoformat(timespec="seconds"), tipo, detalle, resultado,
                                   "" if segundos is None else f"{segundos:.3f}", extra])
    except OSError as exc:  # por ejemplo, si el CSV está abierto en Excel
        print("No se pudo guardar la métrica:", exc)


class Cronometro:
    def __init__(self):
        self.inicio = time.perf_counter()

    def segundos(self):
        return time.perf_counter() - self.inicio
