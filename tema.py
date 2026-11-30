from tkinter import ttk

import customtkinter as ctk

import iconos


# Colores y estilos compartidos por todas las pantallas. Cambiando estos valores cambia todo el programa.
FONDO = "#0f1115"          # fondo de la ventana
TARJETA = "#181b22"        # tarjetas (los bloques con bordes redondeados)
TARJETA_2 = "#21252e"      # elementos dentro de las tarjetas: filas, controles
BORDE = "#2a2f3a"
TEXTO = "#e8eaed"
TEXTO_SUAVE = "#8b93a1"
TEXTO_DESACTIVADO = "#4b5260"  # botones que no se pueden usar
ACENTO = "#22c55e"         # verde principal
ACENTO_HOVER = "#16a34a"
ACENTO_OSCURO = "#14532d"  # fila seleccionada en las tablas y fondo de las etiquetas de comida
ACENTO_CLARO = "#86efac"   # texto sobre ACENTO_OSCURO
ACENTO_TENUE = "#237a46"   # barras de días anteriores en el mini gráfico (se distingue de hoy y del fondo)
AMARILLO = "#f59e0b"
ROJO = "#ef4444"
AZUL = "#60a5fa"

RADIO = 16                 # redondeo de las tarjetas
RADIO_CONTROL = 10         # redondeo de botones y selectores

FAMILIA = "Segoe UI"


def configurar():
    ctk.set_appearance_mode("dark")


def fuente(tamano=13, peso="normal"):
    return ctk.CTkFont(family=FAMILIA, size=tamano, weight=peso)


def tarjeta(padre, **opciones):
    return ctk.CTkFrame(padre, fg_color=TARJETA, corner_radius=RADIO, border_width=1, border_color=BORDE, **opciones)


def boton(padre, texto, comando, principal=False, **opciones):
    if principal:
        colores = dict(fg_color=ACENTO, hover_color=ACENTO_HOVER, text_color="#05200e")
    else:
        colores = dict(fg_color=TARJETA_2, hover_color=BORDE, text_color=TEXTO, border_width=1, border_color=BORDE)
    opciones.setdefault("font", fuente(13, "bold"))
    return ctk.CTkButton(padre, text=texto, command=comando, corner_radius=RADIO_CONTROL,
                         text_color_disabled=TEXTO_DESACTIVADO, **colores, **opciones)


def selector(padre, valores, comando, **opciones):
    return ctk.CTkSegmentedButton(
        padre, values=valores, command=comando, corner_radius=RADIO_CONTROL, font=fuente(13, "bold"),
        fg_color=TARJETA_2, selected_color=ACENTO, selected_hover_color=ACENTO_HOVER,
        unselected_color=TARJETA_2, unselected_hover_color=BORDE, text_color=TEXTO, **opciones)


def imagen_icono(glifo, color, tamano=16):
    """Ícono de Windows listo para usar en botones de CustomTkinter (se ve nítido con cualquier escala)."""
    dibujo = iconos.icono(glifo, tamano * 3, color)
    return ctk.CTkImage(dibujo, dibujo, size=(tamano, tamano))


class SelectorConIconos(ctk.CTkFrame):
    """Como tema.selector, pero cada opción lleva un ícono (CTkSegmentedButton no admite imágenes).
    opciones: lista de (nombre, glifo)."""

    TEXTO_SELECCIONADO = "#05200e"

    def __init__(self, padre, opciones, comando, alto=36):
        super().__init__(padre, fg_color=TARJETA_2, corner_radius=RADIO_CONTROL)
        self.comando = comando
        self.botones = {}
        for nombre, glifo in opciones:
            imagenes = (imagen_icono(glifo, TEXTO), imagen_icono(glifo, self.TEXTO_SELECCIONADO))
            boton_opcion = ctk.CTkButton(self, text=nombre, image=imagenes[0], compound="left", height=alto - 6,
                                         width=0, corner_radius=RADIO_CONTROL - 2, font=fuente(13, "bold"),
                                         fg_color="transparent", hover_color=BORDE, text_color=TEXTO,
                                         command=lambda n=nombre: self.comando(n))
            boton_opcion.pack(side="left", padx=3, pady=3)
            self.botones[nombre] = (boton_opcion, imagenes)

    def set(self, elegido):
        for nombre, (boton_opcion, (imagen_normal, imagen_elegida)) in self.botones.items():
            if nombre == elegido:
                boton_opcion.configure(fg_color=ACENTO, hover_color=ACENTO_HOVER,
                                       text_color=self.TEXTO_SELECCIONADO, image=imagen_elegida)
            else:
                boton_opcion.configure(fg_color="transparent", hover_color=BORDE, text_color=TEXTO, image=imagen_normal)


def estilo_tabla(widget):
    """Estilo oscuro para las tablas (ttk.Treeview), que CustomTkinter no trae."""
    escala = ctk.ScalingTracker.get_widget_scaling(widget)
    estilo = ttk.Style(widget)
    estilo.theme_use("clam")
    estilo.configure("MorfIA.Treeview", background=TARJETA, fieldbackground=TARJETA, foreground=TEXTO,
                     rowheight=int(36 * escala), borderwidth=0, font=(FAMILIA, 11))
    estilo.map("MorfIA.Treeview", background=[("selected", ACENTO_OSCURO)], foreground=[("selected", TEXTO)])
    estilo.layout("MorfIA.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # sin borde exterior
    estilo.configure("MorfIA.Treeview.Heading", background=TARJETA, foreground=TEXTO_SUAVE, relief="flat",
                     borderwidth=0, font=(FAMILIA, 10, "bold"), padding=(10, 10))
    estilo.map("MorfIA.Treeview.Heading", background=[("active", TARJETA_2)])
    return "MorfIA.Treeview"
