import os
import subprocess
import threading
import wave
import winsound

import customtkinter as ctk
import edge_tts

import configuracion
import logo
import tema


# Ventana de ajustes (se abre con el botón ⚙ del encabezado): meta diaria y voz de MorfIA.

META_MINIMA = 500
META_MAXIMA = 10000

# (voz de Edge, nombre, país, tipo). Son las voces neurales en español de Microsoft Edge
# (lista completa: edge-tts --list-voices). También se pueden elegir con la voz: "MorfIA, usá la voz de Valentina"
VOCES = [
    ("es-AR-ElenaNeural", "Elena", "Argentina", "Mujer"),
    ("es-AR-TomasNeural", "Tomás", "Argentina", "Hombre"),
    ("es-UY-ValentinaNeural", "Valentina", "Uruguay", "Mujer"),
    ("es-UY-MateoNeural", "Mateo", "Uruguay", "Hombre"),
    ("es-CL-CatalinaNeural", "Catalina", "Chile", "Mujer"),
    ("es-CL-LorenzoNeural", "Lorenzo", "Chile", "Hombre"),
    ("es-PY-TaniaNeural", "Tania", "Paraguay", "Mujer"),
    ("es-PY-MarioNeural", "Mario", "Paraguay", "Hombre"),
    ("es-PE-CamilaNeural", "Camila", "Perú", "Mujer"),
    ("es-PE-AlexNeural", "Alex", "Perú", "Hombre"),
    ("es-CO-SalomeNeural", "Salomé", "Colombia", "Mujer"),
    ("es-CO-GonzaloNeural", "Gonzalo", "Colombia", "Hombre"),
    ("es-VE-PaolaNeural", "Paola", "Venezuela", "Mujer"),
    ("es-VE-SebastianNeural", "Sebastián", "Venezuela", "Hombre"),
    ("es-MX-DaliaNeural", "Dalia", "México", "Mujer"),
    ("es-MX-JorgeNeural", "Jorge", "México", "Hombre"),
    ("es-ES-ElviraNeural", "Elvira", "España", "Mujer"),
    ("es-ES-AlvaroNeural", "Álvaro", "España", "Hombre"),
    ("es-US-PalomaNeural", "Paloma", "Estados Unidos", "Mujer"),
    ("es-US-AlonsoNeural", "Alonso", "Estados Unidos", "Hombre"),
]
TEXTO_MUESTRA = (f"Hola, soy {logo.NOMBRE_HABLADO}. Registré una milanesa con puré, "
                 "son unas ochocientas cincuenta calorías.")
# Las muestras se generan la primera vez y se guardan acá para no volver a pedirlas
# (si cambiás TEXTO_MUESTRA, borrá esta carpeta para que se regeneren)
CARPETA_MUESTRAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "muestras_voz")


def crear_muestra(voz):
    """Genera la muestra con la calidad de la cámara (8 kHz), para escuchar cómo va a sonar de verdad."""
    os.makedirs(CARPETA_MUESTRAS, exist_ok=True)
    archivo = os.path.join(CARPETA_MUESTRAS, f"{voz}.wav")
    if not os.path.exists(archivo):
        temporal = os.path.join(CARPETA_MUESTRAS, f"{voz}.mp3")
        edge_tts.Communicate(TEXTO_MUESTRA, voz).save_sync(temporal)
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", temporal,
                        "-ar", "8000", "-ac", "1", archivo], check=True, capture_output=True, timeout=30)
        os.remove(temporal)
    return archivo


class VentanaAjustes(ctk.CTkToplevel):
    def __init__(self, padre, al_guardar):
        super().__init__(padre, fg_color=tema.FONDO)
        self.al_guardar = al_guardar
        self.title(f"{logo.NOMBRE} - Ajustes")
        self.iconbitmap(logo.preparar_icono_ventana())
        self.geometry("480x680")
        self.resizable(False, False)
        self.transient(padre)  # queda siempre delante de la ventana principal

        self.voz = ctk.StringVar(value=configuracion.obtener("voz"))
        self.botones_muestra = {}
        self.sonando = None       # voz cuya muestra se está reproduciendo
        self.muestra_lista = None  # (voz, archivo o error) que dejó el hilo que genera la muestra

        tarjeta = tema.tarjeta(self)
        tarjeta.pack(fill="both", expand=True, padx=16, pady=16)
        ctk.CTkLabel(tarjeta, text="AJUSTES", font=tema.fuente(12, "bold"), text_color=tema.TEXTO_SUAVE).pack(
            anchor="w", padx=20, pady=(16, 10))

        self.armar_meta(tarjeta)
        self.armar_voces(tarjeta)

        self.error = ctk.CTkLabel(tarjeta, text="", font=tema.fuente(12), text_color=tema.ROJO)
        self.error.pack(anchor="w", padx=20)
        botones = ctk.CTkFrame(tarjeta, fg_color="transparent")
        botones.pack(fill="x", padx=20, pady=(4, 18), side="bottom")
        tema.boton(botones, "Guardar", self.guardar, principal=True, width=110, height=38).pack(side="right")
        tema.boton(botones, "Cancelar", self.cerrar, width=110, height=38).pack(side="right", padx=(0, 10))

        self.bind("<Return>", lambda _: self.guardar())
        self.bind("<Escape>", lambda _: self.cerrar())
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        # En Windows la ventana nueva a veces aparece detrás; se la trae al frente cuando ya existe
        self.after(150, self.enfocar)
        self.revisar_muestra()

    def armar_meta(self, tarjeta):
        ctk.CTkLabel(tarjeta, text="Meta diaria de calorías", font=tema.fuente(14, "bold"),
                     text_color=tema.TEXTO).pack(anchor="w", padx=20)

        fila = ctk.CTkFrame(tarjeta, fg_color="transparent")
        fila.pack(fill="x", padx=20, pady=(6, 0))
        self.entrada = ctk.CTkEntry(fila, width=140, height=38, corner_radius=tema.RADIO_CONTROL,
                                    font=tema.fuente(16, "bold"), fg_color=tema.TARJETA_2, border_color=tema.BORDE,
                                    text_color=tema.TEXTO)
        self.entrada.insert(0, str(configuracion.obtener("meta_calorias_diarias")))
        self.entrada.pack(side="left")
        ctk.CTkLabel(fila, text="kcal", font=tema.fuente(14), text_color=tema.TEXTO_SUAVE).pack(side="left", padx=10)

        ctk.CTkLabel(tarjeta, text=f"Entre {META_MINIMA:,} y {META_MAXIMA:,} kcal. Se usa en la barra de "
                                   "progreso del inicio y en la línea punteada del gráfico.".replace(",", "."),
                     font=tema.fuente(12), text_color=tema.TEXTO_SUAVE, wraplength=380, justify="left").pack(
            anchor="w", padx=20, pady=(8, 0))

    def armar_voces(self, tarjeta):
        ctk.CTkLabel(tarjeta, text=f"Voz de {logo.NOMBRE}", font=tema.fuente(14, "bold"), text_color=tema.TEXTO).pack(
            anchor="w", padx=20, pady=(20, 0))
        ctk.CTkLabel(tarjeta, text="Con ▶ se escucha una muestra en la computadora, con la calidad de la cámara.",
                     font=tema.fuente(12), text_color=tema.TEXTO_SUAVE, wraplength=380, justify="left").pack(
            anchor="w", padx=20, pady=(2, 8))

        # Son muchas: van en una lista que se desplaza
        lista = ctk.CTkScrollableFrame(tarjeta, fg_color="transparent", height=300,
                                       scrollbar_button_color=tema.BORDE, scrollbar_button_hover_color=tema.TEXTO_SUAVE)
        lista.pack(fill="x", padx=(14, 8))
        for voz, nombre, pais, tipo in VOCES:
            fila = ctk.CTkFrame(lista, fg_color=tema.TARJETA_2, corner_radius=tema.RADIO_CONTROL)
            fila.pack(fill="x", padx=(0, 6), pady=3)
            ctk.CTkRadioButton(fila, text=nombre, value=voz, variable=self.voz, font=tema.fuente(13, "bold"),
                               text_color=tema.TEXTO, fg_color=tema.ACENTO, hover_color=tema.ACENTO_HOVER,
                               border_color=tema.TEXTO_SUAVE, width=112).pack(side="left", padx=(14, 6), pady=9)
            ctk.CTkLabel(fila, text=f"{tipo}  ·  {pais}", font=tema.fuente(12),
                         text_color=tema.TEXTO_SUAVE).pack(side="left")
            boton = tema.boton(fila, "▶", lambda v=voz: self.tocar_muestra(v), width=34, height=30,
                               font=ctk.CTkFont(family="Segoe UI Symbol", size=12))
            boton.pack(side="right", padx=8)
            self.botones_muestra[voz] = boton

    def enfocar(self):
        self.lift()
        self.focus_force()
        self.entrada.focus()
        self.entrada.select_range(0, "end")
        self.grab_set()  # mientras está abierta no se puede tocar la ventana principal

    # --- Muestras de voz ---

    def tocar_muestra(self, voz):
        # Si esa muestra ya está sonando, el botón la corta
        if self.sonando == voz:
            self.detener_muestra()
            return
        self.detener_muestra()
        self.botones_muestra[voz].configure(text="…")
        self.sonando = voz
        # Generar la muestra tarda un par de segundos la primera vez: se hace en otro hilo
        threading.Thread(target=self.generar_muestra, args=(voz,), daemon=True).start()

    def generar_muestra(self, voz):
        try:
            self.muestra_lista = (voz, crear_muestra(voz))
        except Exception as exc:
            self.muestra_lista = (voz, exc)

    def revisar_muestra(self):
        # tkinter solo se puede tocar desde el hilo principal, así que acá se revisa si el hilo terminó
        if self.muestra_lista is not None:
            voz, resultado = self.muestra_lista
            self.muestra_lista = None
            if voz == self.sonando:  # si mientras tanto se eligió otra muestra, esta se descarta
                if isinstance(resultado, Exception):
                    self.error.configure(text=f"No se pudo generar la muestra: {resultado}")
                    self.detener_muestra()
                else:
                    winsound.PlaySound(resultado, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    self.botones_muestra[voz].configure(text="■")
                    with wave.open(resultado) as audio:
                        duracion = audio.getnframes() / audio.getframerate()
                    self.after(int(duracion * 1000) + 300, lambda: self.fin_muestra(voz))
        self.revision = self.after(100, self.revisar_muestra)

    def fin_muestra(self, voz):
        if self.sonando == voz:
            self.detener_muestra()

    def detener_muestra(self):
        winsound.PlaySound(None, 0)
        if self.sonando is not None:
            self.botones_muestra[self.sonando].configure(text="▶")
        self.sonando = None

    # --- Guardar / cerrar ---

    def guardar(self):
        texto = self.entrada.get().strip().replace(".", "").replace(" ", "")
        if not texto.isdigit() or not META_MINIMA <= int(texto) <= META_MAXIMA:
            self.error.configure(text=f"Escribí una meta entre {META_MINIMA:,} y {META_MAXIMA:,}".replace(",", "."))
            return

        voz_cambiada = self.voz.get() != configuracion.obtener("voz")
        configuracion.guardar("meta_calorias_diarias", int(texto))
        configuracion.guardar("voz", self.voz.get())
        self.al_guardar(voz_cambiada)
        self.cerrar()

    def cerrar(self):
        self.detener_muestra()
        self.after_cancel(self.revision)
        self.destroy()
