import os

from PIL import Image, ImageDraw, ImageFont


# Íconos y texto dibujados como imágenes, con las fuentes que trae Windows.
# Los íconos son los de Microsoft (Segoe Fluent Icons en Windows 11, Segoe MDL2 Assets en Windows 10),
# así que no hace falta instalar nada.

CARPETA_FUENTES = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

INICIO = "\ue80f"
HISTORIAL = "\ue9d2"
AJUSTES = "\ue713"
LISTO = "\ue930"

_fuentes = {}


def _fuente(archivos, tamano):
    clave = (archivos, tamano)
    if clave not in _fuentes:
        for archivo in archivos:
            try:
                _fuentes[clave] = ImageFont.truetype(os.path.join(CARPETA_FUENTES, archivo), tamano)
                break
            except OSError:
                continue
        else:
            _fuentes[clave] = ImageFont.load_default(tamano)
    return _fuentes[clave]


def fuente_iconos(tamano):
    return _fuente(("SegoeIcons.ttf", "segmdl2.ttf"), tamano)


def fuente_texto(tamano, peso="normal"):
    archivos = {"normal": ("segoeui.ttf",), "semibold": ("seguisb.ttf", "segoeuib.ttf"), "bold": ("segoeuib.ttf",)}
    return _fuente(archivos[peso], tamano)


def icono(glifo, tamano, color):
    """El ícono centrado en una imagen transparente de tamano x tamano píxeles."""
    imagen = Image.new("RGBA", (tamano, tamano), (0, 0, 0, 0))
    lapiz = ImageDraw.Draw(imagen)
    fuente = fuente_iconos(tamano)
    x0, y0, x1, y1 = lapiz.textbbox((0, 0), glifo, font=fuente)
    lapiz.text(((tamano - (x1 - x0)) / 2 - x0, (tamano - (y1 - y0)) / 2 - y0), glifo, font=fuente, fill=color)
    return imagen


def ancho_texto(texto, fuente):
    x0, _, x1, _ = fuente.getbbox(texto)
    return x1 - x0
