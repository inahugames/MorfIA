import ctypes
import os

from PIL import Image, ImageDraw

import tema


# Logo de MorfIA: un plato visto desde arriba que también es el lente de una cámara, con tenedor y cuchillo.
# Se dibuja con código (y no desde un archivo) para que quede nítido a cualquier tamaño.

NOMBRE = "MorfIA"
NOMBRE_HABLADO = "Morfía"  # cómo se escribe para la voz, así no lo deletrea "Morf I A"
ARCHIVO_ICONO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "morfia.ico")

LIENZO = 56  # el dibujo está pensado en una grilla de 56 x 56
SUPERMUESTREO = 4  # se dibuja 4 veces más grande y se achica, para que los bordes queden suaves


def dibujar_icono(tamano, con_fondo=False):
    """Devuelve el ícono de tamano x tamano píxeles, con fondo transparente.
    con_fondo: sobre un cuadrado oscuro redondeado, para que se vea también en barras de tareas claras."""
    k = tamano * SUPERMUESTREO / LIENZO
    imagen = Image.new("RGBA", (round(LIENZO * k),) * 2, (0, 0, 0, 0))
    lapiz = ImageDraw.Draw(imagen)
    if con_fondo:
        lapiz.rounded_rectangle([0, 0, LIENZO * k - 1, LIENZO * k - 1], radius=12 * k, fill=tema.FONDO)

    def circulo(cx, cy, radio, relleno=None, borde=None, grosor=0):
        # PIL dibuja el borde hacia adentro, así que se agranda medio grosor para centrarlo en el radio
        r = radio + grosor / 2
        lapiz.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k],
                      fill=relleno, outline=borde, width=round(grosor * k) if borde else 0)

    def trazo(puntos, color, grosor):
        # Línea con puntas redondeadas
        escalados = [(x * k, y * k) for x, y in puntos]
        lapiz.line(escalados, fill=color, width=round(grosor * k), joint="curve")
        for x, y in (escalados[0], escalados[-1]):
            r = grosor * k / 2
            lapiz.ellipse([x - r, y - r, x + r, y + r], fill=color)

    def curva(inicio, *controles_y_fin, pasos=24):
        # Curva de Bézier (cuadrática o cúbica) aproximada con puntos
        puntos = [inicio, *controles_y_fin]
        resultado = []
        for i in range(pasos + 1):
            t = i / pasos
            capa = puntos
            while len(capa) > 1:
                capa = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(capa, capa[1:])]
            resultado.append(capa[0])
        return resultado

    # Plato / lente
    circulo(28, 28, 15, borde=tema.ACENTO, grosor=3.5)
    circulo(28, 28, 8.5, borde=tema.TEXTO, grosor=2)
    circulo(28, 28, 4, relleno=tema.ACENTO)
    circulo(31.5, 24, 1.6, relleno=tema.TEXTO)  # brillo del lente

    # Tenedor
    for x in (4.5, 8, 11.5):
        trazo([(x, 13), (x, 20)], tema.TEXTO, 2)
    trazo(curva((4.5, 20), (8, 25), (11.5, 20)), tema.TEXTO, 2)
    trazo([(8, 22.5), (8, 44)], tema.TEXTO, 2)

    # Cuchillo
    trazo(curva((49, 13), (54, 17), (54, 26), (49, 28.5)) + [(49, 44)], tema.TEXTO, 2)

    return imagen.resize((tamano, tamano), Image.LANCZOS)


def preparar_icono_ventana():
    """Crea el .ico para la barra de título y la de tareas (si no existe) y devuelve su ruta."""
    if not os.path.exists(ARCHIVO_ICONO):
        dibujar_icono(256, con_fondo=True).save(ARCHIVO_ICONO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])

    # Sin esto, Windows agrupa la ventana con Python y en la barra de tareas muestra el ícono de Python
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NOMBRE)
    except (AttributeError, OSError):
        pass
    return ARCHIVO_ICONO
