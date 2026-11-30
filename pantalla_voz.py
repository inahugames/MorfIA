import textwrap
import time

from PIL import Image, ImageDraw

import iconos
import tema


# Recuadro que se dibuja sobre el video (arriba a la derecha) para ver en vivo qué está escuchando
# MorfIA: el estado del micrófono, el volumen que llega, lo que entendió y qué comando ejecutó.
# Sirve para el usuario y para ajustar el micrófono y medir cómo funciona el reconocimiento.

NOMBRES_COMANDO = {
    "calorias_hoy": "calorías de hoy", "calorias_dia": "calorías de otro día",
    "resumen_semana": "resumen semanal", "ultima_comida": "última comida",
    "borrar_ultima": "borrar última comida", "corregir_calorias": "corregir calorías",
    "agregar_comida": "agregar comida", "fijar_meta": "cambiar meta", "cuanto_falta": "cuánto falta",
    "analizar_plato": "analizar plato", "repetir": "repetir", "ayuda": "ayuda",
    "pausar_deteccion": "pausar detección", "reanudar_deteccion": "reanudar detección",
    "cambiar_nombre": "cambiar nombre", "decir_nombre": "decir nombre",
    "cambiar_voz": "cambiar voz", "listar_voces": "listar voces",
    "desconocido": "no reconocido", "si": "sí", "no": "no", "vacio": "vacío",
}

ESTADOS = {  # texto y color de cada estado del micrófono
    "iniciando": ("Iniciando micrófono…", tema.TEXTO_SUAVE),
    "calibrando": ("Midiendo el ruido, silencio…", tema.AMARILLO),
    "escuchando": ("Decí \"{nombre}…\"", tema.ACENTO),
    "oyendo": ("Oyendo voz…", tema.AZUL),
    "reconociendo": ("Reconociendo…", tema.AMARILLO),
    "esperando_comando": ("Te escucho: decí el comando", tema.AZUL),
    "esperando_confirmacion": ("¿Sí o no?", tema.AMARILLO),
    "hablando": ("Hablando… (el micrófono espera)", tema.TEXTO_SUAVE),
    "error": ("Error de micrófono", tema.ROJO),
}

SEGUNDOS_RESALTADO = 8  # cuánto se ve resaltada la última frase


def nombre_comando(clave):
    return NOMBRES_COMANDO.get(clave, clave)


def _hex_a_rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def recuadro(voz, escala):
    """Devuelve la imagen RGBA del recuadro con el estado de voz (un diccionario de voz.estado.copia())."""
    e = escala
    ancho = round(340 * e)
    relleno = round(14 * e)
    f_titulo = iconos.fuente_texto(round(13 * e), "semibold")
    f_texto = iconos.fuente_texto(round(13 * e))
    f_chica = iconos.fuente_texto(round(11 * e))
    linea = round(20 * e)
    alto = round(132 * e)

    capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    lapiz = ImageDraw.Draw(capa)
    lapiz.rounded_rectangle([0, 0, ancho - 1, alto - 1], radius=round(12 * e), fill=(15, 17, 21, 215))
    x, y = relleno, round(12 * e)

    # Estado del micrófono, con un punto que titila mientras oye o reconoce
    texto, color = ESTADOS.get(voz["estado"], (voz["estado"], tema.TEXTO_SUAVE))
    texto = texto.format(nombre=voz.get("nombre", "MorfIA"))
    if voz["detalle"] and voz["estado"] not in ("escuchando", "oyendo"):
        texto += f"  ·  {voz['detalle']}"
    titila = voz["estado"] in ("oyendo", "reconociendo") and int(time.time() * 3) % 2
    r = round(4 * e)
    lapiz.ellipse([x, y + linea / 2 - r, x + 2 * r, y + linea / 2 + r], fill=tema.TEXTO if titila else color)
    fuente_mic = "PC" if voz["fuente"] == "pc" else "cámara"
    lapiz.text((x + 2 * r + round(8 * e), y + linea / 2), f"Mic {fuente_mic}  ·  {texto}", font=f_titulo,
               fill=color, anchor="lm")
    y += linea + round(4 * e)

    # Volumen que llega, con una marca amarilla en el umbral a partir del cual se considera voz
    ancho_barra, alto_barra = ancho - 2 * relleno, round(6 * e)
    tope = max(voz["umbral"] * 3, 1500)
    lapiz.rounded_rectangle([x, y, x + ancho_barra, y + alto_barra], radius=alto_barra // 2, fill=tema.TARJETA_2)
    lleno = round(ancho_barra * min(voz["nivel"] / tope, 1))
    if lleno > alto_barra:
        lapiz.rounded_rectangle([x, y, x + lleno, y + alto_barra], radius=alto_barra // 2,
                                fill=tema.AZUL if voz["nivel"] > voz["umbral"] else tema.TEXTO_SUAVE)
    marca = x + round(ancho_barra * min(voz["umbral"] / tope, 1))
    lapiz.line([marca, y - round(2 * e), marca, y + alto_barra + round(2 * e)], fill=tema.AMARILLO, width=max(1, round(2 * e)))
    y += alto_barra + round(10 * e)

    # Lo último que se escuchó y qué hizo con eso
    reciente = time.time() - voz["momento_texto"] < SEGUNDOS_RESALTADO
    oido = voz["ultimo_texto"] or "—"
    renglones = textwrap.wrap(f"Oí: «{oido}»", width=44)[:2] or [""]
    if len(renglones) == 2 and len(f"Oí: «{oido}»") > 88:
        renglones[1] = renglones[1][:-2] + "…»"
    for renglon in renglones:
        lapiz.text((x, y), renglon, font=f_texto, fill=tema.TEXTO if reciente else tema.TEXTO_SUAVE)
        y += linea
    if len(renglones) == 1:
        y += linea

    resultado = voz["ultimo_comando"]
    if resultado:
        bueno = resultado not in ("desconocido",) and "ignorado" not in resultado and resultado != "cancelado"
        color = (tema.ACENTO if bueno else tema.AMARILLO) if reciente else tema.TEXTO_SUAVE
        lapiz.text((x, y), f"→  {nombre_comando(resultado)}", font=f_titulo, fill=color)
    y += linea + round(2 * e)

    # La frase anterior, más chica
    if len(voz["historial"]) > 1:
        texto, resultado = voz["historial"][1]
        anterior = textwrap.shorten(f"«{texto}» → {nombre_comando(resultado)}", width=58, placeholder="…")
        lapiz.text((x, y), anterior, font=f_chica, fill=_hex_a_rgb(tema.TEXTO_SUAVE))
    return capa
