import customtkinter as ctk

import interprete
import logo
import tema
from comandos import LISTA_AYUDA


# Ventana con la lista de comandos de voz. Se abre diciendo "MorfIA, ayuda".

class VentanaAyudaVoz(ctk.CTkToplevel):
    def __init__(self, padre):
        super().__init__(padre, fg_color=tema.FONDO)
        self.title(f"{logo.NOMBRE} - Comandos de voz")
        self.iconbitmap(logo.preparar_icono_ventana())
        self.geometry("640x700")
        self.resizable(False, False)
        self.transient(padre)

        tarjeta = tema.tarjeta(self)
        tarjeta.pack(fill="both", expand=True, padx=16, pady=16)
        ctk.CTkLabel(tarjeta, text="COMANDOS DE VOZ", font=tema.fuente(12, "bold"),
                     text_color=tema.TEXTO_SUAVE).pack(anchor="w", padx=20, pady=(16, 4))
        self.indicacion = ctk.CTkLabel(tarjeta, text="", font=tema.fuente(13), text_color=tema.TEXTO_SUAVE,
                                       wraplength=540, justify="left")
        self.indicacion.pack(anchor="w", padx=20, pady=(0, 10))

        # El botón se ubica primero, abajo, así siempre queda visible; la lista ocupa el resto y se desplaza
        tema.boton(tarjeta, "Cerrar", self.destroy, width=110, height=38).pack(side="bottom", anchor="e",
                                                                              padx=20, pady=(8, 18))
        lista = ctk.CTkScrollableFrame(tarjeta, fg_color="transparent", scrollbar_button_color=tema.BORDE,
                                       scrollbar_button_hover_color=tema.TEXTO_SUAVE)
        lista.pack(fill="both", expand=True, padx=10)
        for frase, que_hace in LISTA_AYUDA:
            fila = ctk.CTkFrame(lista, fg_color=tema.TARJETA_2, corner_radius=tema.RADIO_CONTROL)
            fila.pack(fill="x", padx=(0, 6), pady=3)
            ctk.CTkLabel(fila, text=f"«{frase}»", font=tema.fuente(13, "bold"), text_color=tema.TEXTO,
                         anchor="w", width=290).pack(side="left", padx=(14, 6), pady=7)
            ctk.CTkLabel(fila, text=que_hace, font=tema.fuente(12), text_color=tema.TEXTO_SUAVE,
                         anchor="w").pack(side="left")

        self.bind("<Escape>", lambda _: self.destroy())
        self.actualizar()
        self.after(150, self.lift)

    def actualizar(self):
        # Por si se cambió el nombre mientras la ventana estaba abierta
        nombre = interprete.nombre_actual()
        self.indicacion.configure(text=f"Empezá siempre con \"{nombre}\", por ejemplo: \"{nombre}, cuántas "
                                       "calorías comí hoy\". Si decís solo el nombre, te responde \"¿Sí?\" y "
                                       "espera la pregunta.")
