import math
import tkinter as tk

import customtkinter as ctk
from PIL import Image, ImageDraw

import iconos
import tema


# Gráficos de calorías, dibujados a mano para que combinen con el resto de la ventana:
#  - GraficoCalorias: barras del historial (cada barra es un día, una semana, un mes o una comida)
#  - MiniBarras: los últimos 7 días, en la tarjeta "Hoy" del inicio
#  - dibujar_anillo: el anillo de progreso hacia la meta diaria
# En las barras, al pasar el mouse se ve el detalle.

COLOR_HOVER = "#4ade80"  # verde un poco más claro para la barra bajo el mouse


def formato_kcal(calorias):
    return f"{calorias:,.0f}".replace(",", ".")


def paso_redondo(maximo):
    """Separación "linda" entre líneas de la grilla (100, 250, 500, 1000...) para unas 4 líneas."""
    for paso in (50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000, 100000):
        if maximo / paso <= 4:
            return paso
    return 250000


class GraficoCalorias(tk.Canvas):
    def __init__(self, padre, **opciones):
        super().__init__(padre, bg=tema.TARJETA, highlightthickness=0, bd=0, **opciones)
        self.barras = []        # lista de (etiqueta corta, etiqueta larga, calorías, cantidad de comidas)
        self.meta = None        # línea de referencia (meta diaria), o None
        self.por_dia = False
        self.posiciones = []    # (x0, x1) de cada barra, para saber cuál está bajo el mouse
        self.resaltada = None

        self.bind("<Configure>", lambda _: self.dibujar())
        self.bind("<Motion>", self.mover_mouse)
        self.bind("<Leave>", lambda _: self.resaltar(None))

    def mostrar(self, barras, meta=None, por_dia=False):
        """por_dia: las barras son promedios diarios (en el cartel dice "kcal por día")."""
        self.barras = barras
        self.meta = meta
        self.por_dia = por_dia
        self.dibujar()

    def dibujar(self):
        self.delete("all")
        self.resaltada = None
        self.posiciones = []
        ancho, alto = self.winfo_width(), self.winfo_height()
        if ancho < 50 or alto < 50 or not self.barras:
            return

        escala = ctk.ScalingTracker.get_widget_scaling(self)
        fuente = (tema.FAMILIA, 9)
        izquierda, derecha, arriba, abajo = 56 * escala, 16 * escala, 14 * escala, 28 * escala
        base = alto - abajo
        alto_util = base - arriba

        # Escala vertical: hasta la barra más alta (o la meta, si es mayor), redondeada hacia arriba
        maximo = max([b[2] for b in self.barras] + [self.meta or 0])
        paso = paso_redondo(maximo or 1)
        tope = max(paso, -(-maximo // paso) * paso)

        def y_de(calorias):
            return base - calorias / tope * alto_util

        # Grilla y números del eje (discretos, para que lo que resalte sean las barras)
        for valor in range(0, int(tope) + 1, paso):
            y = y_de(valor)
            self.create_line(izquierda, y, ancho - derecha, y, fill=tema.BORDE)
            self.create_text(izquierda - 8 * escala, y, text=formato_kcal(valor), anchor="e",
                             fill=tema.TEXTO_SUAVE, font=fuente)

        # Barras: finas, con las puntas de arriba redondeadas y separación entre una y otra
        cantidad = len(self.barras)
        espacio = (ancho - izquierda - derecha) / cantidad
        ancho_barra = max(2.0, min(espacio * 0.62, 48 * escala))
        # Si hay muchas barras (un mes), no entran todas las etiquetas: se muestra una de cada tantas
        cada = max(1, int(-(-(32 * escala) // espacio)))

        for i, (corta, _, calorias, _) in enumerate(self.barras):
            centro = izquierda + espacio * (i + 0.5)
            x0, x1 = centro - ancho_barra / 2, centro + ancho_barra / 2
            self.posiciones.append((izquierda + espacio * i, izquierda + espacio * (i + 1)))
            if calorias > 0:
                self.barra_redondeada(x0, y_de(calorias), x1, base, 4 * escala, f"barra{i}")
            if i % cada == 0:
                self.create_text(centro, base + 14 * escala, text=corta, fill=tema.TEXTO_SUAVE, font=fuente)

        # Meta diaria: línea punteada neutra con su nombre, para ver de un vistazo qué días se pasaron
        if self.meta:
            y = y_de(self.meta)
            self.create_line(izquierda, y, ancho - derecha, y, fill=tema.TEXTO_SUAVE, dash=(4, 4))
            self.create_text(ancho - derecha, y - 8 * escala, text=f"Meta {formato_kcal(self.meta)}",
                             anchor="e", fill=tema.TEXTO_SUAVE, font=fuente)

    def color_de(self, indice):
        # Color normal de cada barra (el mini gráfico del inicio resalta el día de hoy)
        return tema.ACENTO

    def barra_redondeada(self, x0, y0, x1, y1, radio, etiqueta, color=tema.ACENTO):
        radio = min(radio, (x1 - x0) / 2, (y1 - y0))
        opciones = dict(fill=color, outline="", tags=("barra", etiqueta))
        if radio < 1:
            self.create_rectangle(x0, y0, x1, y1, **opciones)
            return
        # Rectángulo + dos círculos en las esquinas de arriba; la base queda recta, apoyada en el eje
        self.create_rectangle(x0, y0 + radio, x1, y1, **opciones)
        self.create_rectangle(x0 + radio, y0, x1 - radio, y0 + radio, **opciones)
        self.create_oval(x0, y0, x0 + 2 * radio, y0 + 2 * radio, **opciones)
        self.create_oval(x1 - 2 * radio, y0, x1, y0 + 2 * radio, **opciones)

    def mover_mouse(self, evento):
        indice = next((i for i, (x0, x1) in enumerate(self.posiciones) if x0 <= evento.x < x1), None)
        self.resaltar(indice, evento.x, evento.y)

    def resaltar(self, indice, x=0, y=0):
        self.delete("detalle")
        if self.resaltada is not None:
            self.itemconfigure(f"barra{self.resaltada}", fill=self.color_de(self.resaltada))
        self.resaltada = indice
        if indice is None:
            return

        self.itemconfigure(f"barra{indice}", fill=COLOR_HOVER)
        _, larga, calorias, comidas = self.barras[indice]
        if comidas:
            unidad = "kcal por día" if self.por_dia else "kcal"
            detalle = f"{formato_kcal(calorias)} {unidad}  ·  {comidas} comida{'s' if comidas != 1 else ''}"
        else:
            detalle = "Sin comidas registradas"
        self.cartel(x, y, larga, detalle)

    def cartel(self, x, y, titulo, detalle):
        # Cartelito con el detalle de la barra, al lado del mouse y siempre dentro del gráfico
        escala = ctk.ScalingTracker.get_widget_scaling(self)
        margen = 10 * escala
        texto_titulo = self.create_text(0, 0, text=titulo, anchor="nw", fill=tema.TEXTO,
                                        font=(tema.FAMILIA, 10, "bold"), tags="detalle")
        texto_detalle = self.create_text(0, 0, text=detalle, anchor="nw", fill=tema.TEXTO_SUAVE,
                                         font=(tema.FAMILIA, 10), tags="detalle")
        caja_titulo, caja_detalle = self.bbox(texto_titulo), self.bbox(texto_detalle)
        ancho = max(caja_titulo[2] - caja_titulo[0], caja_detalle[2] - caja_detalle[0]) + 2 * margen
        alto = (caja_titulo[3] - caja_titulo[1]) + (caja_detalle[3] - caja_detalle[1]) + 2 * margen + 2 * escala

        izquierda = x + 14 * escala
        if izquierda + ancho > self.winfo_width():
            izquierda = x - 14 * escala - ancho
        # En gráficos angostos (como el mini gráfico) puede no entrar a ningún costado: se lo mantiene adentro
        izquierda = min(max(izquierda, 0), self.winfo_width() - ancho)
        arriba = min(max(y - alto / 2, 0), self.winfo_height() - alto)

        fondo = self.create_rectangle(izquierda, arriba, izquierda + ancho, arriba + alto,
                                      fill=tema.TARJETA_2, outline=tema.BORDE, tags="detalle")
        self.tag_raise(texto_titulo, fondo)
        self.tag_raise(texto_detalle, fondo)
        self.coords(texto_titulo, izquierda + margen, arriba + margen)
        self.coords(texto_detalle, izquierda + margen, arriba + margen + (caja_titulo[3] - caja_titulo[1]) + 2 * escala)


class MiniBarras(GraficoCalorias):
    """Mini gráfico de los últimos días para la tarjeta "Hoy": sin ejes ni grilla, con el último día (hoy)
    resaltado. Al pasar el mouse se ve el total de cada día, igual que en el gráfico grande."""

    def color_de(self, indice):
        return tema.ACENTO if indice == len(self.barras) - 1 else tema.ACENTO_TENUE

    def dibujar(self):
        self.delete("all")
        self.resaltada = None
        self.posiciones = []
        ancho, alto = self.winfo_width(), self.winfo_height()
        if ancho < 20 or alto < 20 or not self.barras:
            return

        escala = ctk.ScalingTracker.get_widget_scaling(self)
        base = alto - 16 * escala
        maximo = max(b[2] for b in self.barras) or 1
        espacio = ancho / len(self.barras)
        ancho_barra = espacio * 0.62

        for i, (corta, _, calorias, _) in enumerate(self.barras):
            centro = espacio * (i + 0.5)
            x0, x1 = centro - ancho_barra / 2, centro + ancho_barra / 2
            self.posiciones.append((espacio * i, espacio * (i + 1)))
            if calorias > 0:
                self.barra_redondeada(x0, base - calorias / maximo * (base - 2 * escala), x1, base,
                                      3 * escala, f"barra{i}", self.color_de(i))
            else:
                # Día sin comidas: una rayita, para que se note el hueco
                self.create_line(x0, base - 1, x1, base - 1, fill=tema.BORDE, width=2 * escala)
            hoy = i == len(self.barras) - 1
            self.create_text(centro, base + 9 * escala, text=corta, font=(tema.FAMILIA, 8, "bold" if hoy else "normal"),
                             fill=tema.TEXTO if hoy else tema.TEXTO_SUAVE)


def dibujar_anillo(tamano, progreso, numero, unidad="kcal"):
    """Anillo de progreso hacia la meta con el número en el medio, como imagen de tamano x tamano píxeles.
    Se pone amarillo si la meta se pasó (progreso > 1)."""
    s = tamano * 4  # se dibuja más grande y se achica, para que los bordes queden suaves
    imagen = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    lapiz = ImageDraw.Draw(imagen)
    grosor = round(s * 0.1)

    lapiz.ellipse([0, 0, s - 1, s - 1], outline=tema.TARJETA_2, width=grosor)
    fraccion = min(max(progreso, 0), 1)
    if fraccion > 0:
        color = tema.ACENTO if progreso <= 1 else tema.AMARILLO
        lapiz.arc([0, 0, s - 1, s - 1], start=-90, end=-90 + 360 * fraccion, fill=color, width=grosor)
        # Puntas redondeadas
        radio_medio = s / 2 - grosor / 2
        for angulo in (-90, -90 + 360 * fraccion):
            cx = s / 2 + radio_medio * math.cos(math.radians(angulo))
            cy = s / 2 + radio_medio * math.sin(math.radians(angulo))
            lapiz.ellipse([cx - grosor / 2, cy - grosor / 2, cx + grosor / 2, cy + grosor / 2], fill=color)

    fuente_numero = iconos.fuente_texto(round(s * 0.21), "semibold")
    fuente_unidad = iconos.fuente_texto(round(s * 0.11))
    lapiz.text((s / 2, s / 2 + s * 0.03), numero, font=fuente_numero, fill=tema.TEXTO, anchor="ms")
    lapiz.text((s / 2, s / 2 + s * 0.17), unidad, font=fuente_unidad, fill=tema.TEXTO_SUAVE, anchor="ms")
    return imagen.resize((tamano, tamano), Image.LANCZOS)
