import os
from datetime import date, timedelta
from tkinter import ttk

import customtkinter as ctk

import configuracion
import logo
import tema
from grafico import GraficoCalorias
from registro import ARCHIVO_EXCEL, leer_comidas


# Vista de las comidas registradas en el Excel, con filtros por período y orden.
# Es la sección "Historial" del programa principal, y también se puede abrir sola con: python historial.py

PERIODOS = ["Día", "Semana", "Mes", "Todo"]
ORDENES = {
    "Más recientes": (lambda c: c["momento"], True),
    "Más antiguas": (lambda c: c["momento"], False),
    "Más calorías": (lambda c: c["calorias"], True),
    "Menos calorías": (lambda c: c["calorias"], False),
}
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
SEGUNDOS_REVISAR_EXCEL = 3  # cada cuánto se fija si el Excel cambió (por ejemplo, si se registró una comida)

def rango_del_periodo(periodo, desplazamiento, hoy):
    """Devuelve (inicio, fin, texto) del período; fin no se incluye. desplazamiento -1 es el período anterior."""
    if periodo == "Día":
        inicio = hoy + timedelta(days=desplazamiento)
        return inicio, inicio + timedelta(days=1), f"{DIAS[inicio.weekday()]} {inicio:%d/%m/%Y}"

    if periodo == "Semana":
        inicio = hoy - timedelta(days=hoy.weekday()) + timedelta(weeks=desplazamiento)
        fin = inicio + timedelta(days=7)
        return inicio, fin, f"Semana del {inicio:%d/%m} al {fin - timedelta(days=1):%d/%m/%Y}"

    if periodo == "Mes":
        indice = hoy.year * 12 + hoy.month - 1 + desplazamiento
        inicio = date(indice // 12, indice % 12 + 1, 1)
        fin = date((indice + 1) // 12, (indice + 1) % 12 + 1, 1)
        return inicio, fin, f"{MESES[inicio.month - 1]} {inicio.year}"

    return None, None, "Todas las comidas"


def formato_kcal(calorias):
    # 12345 -> "12.345", con punto de miles como se usa en Argentina
    return f"{calorias:,.0f}".replace(",", ".")


def barras_del_periodo(comidas, periodo, inicio, fin, hoy):
    """Agrupa las comidas para el gráfico: por comida (Día), por día (Semana y Mes) o por mes (Todo).
    Devuelve una lista de (etiqueta corta, etiqueta larga, calorías, cantidad de comidas)."""
    if periodo == "Día":
        return [(f"{c['momento']:%H:%M}", f"{c['momento']:%H:%M}  ·  {c['plato']}", c["calorias"], 1)
                for c in sorted(comidas, key=lambda c: c["momento"])]

    if periodo in ("Semana", "Mes"):
        # Se incluyen todos los días del período, aunque no tengan comidas, para ver los huecos
        totales = {}
        for comida in comidas:
            total, cantidad = totales.get(comida["momento"].date(), (0, 0))
            totales[comida["momento"].date()] = (total + comida["calorias"], cantidad + 1)

        barras = []
        dia = inicio
        while dia < fin:
            total, cantidad = totales.get(dia, (0, 0))
            corta = f"{DIAS[dia.weekday()][:3]} {dia.day}" if periodo == "Semana" else str(dia.day)
            barras.append((corta, f"{DIAS[dia.weekday()]} {dia:%d/%m/%Y}", total, cantidad))
            dia += timedelta(days=1)
        return barras

    # Todo: un mes por barra, desde el primer mes con comidas hasta el actual. Se muestra el promedio
    # por día registrado y no el total, porque el primer mes y el actual están incompletos y su total
    # parecería mucho más bajo
    if not comidas:
        return []
    meses = {}
    for comida in comidas:
        clave = (comida["momento"].year, comida["momento"].month)
        total, cantidad, dias = meses.get(clave, (0, 0, set()))
        meses[clave] = (total + comida["calorias"], cantidad + 1, dias | {comida["momento"].date()})

    barras = []
    anio, mes = min(meses)
    while (anio, mes) <= (hoy.year, hoy.month):
        total, cantidad, dias = meses.get((anio, mes), (0, 0, set()))
        promedio = round(total / len(dias)) if dias else 0
        barras.append((f"{MESES[mes - 1][:3]} {anio % 100:02d}", f"{MESES[mes - 1]} {anio}", promedio, cantidad))
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return barras


class VistaHistorial(ctk.CTkFrame):
    """Historial de comidas. Se usa como sección de la ventana principal, o en una ventana sola."""

    def __init__(self, padre):
        super().__init__(padre, fg_color="transparent")

        self.comidas = []
        self.ultima_modificacion = None
        self.desplazamiento = 0
        self.periodo = "Día"
        self.orden = ctk.StringVar(value="Más recientes")

        self.armar_controles()
        self.armar_estadisticas()
        self.armar_grafico()
        self.armar_tabla()
        self.revisar_excel()

    def armar_controles(self):
        barra = tema.tarjeta(self)
        barra.pack(fill="x")

        self.selector_periodo = tema.selector(barra, PERIODOS, self.cambiar_periodo, height=36)
        self.selector_periodo.set(self.periodo)
        self.selector_periodo.pack(side="left", padx=16, pady=14)

        ctk.CTkLabel(barra, text="Ordenar por", font=tema.fuente(13), text_color=tema.TEXTO_SUAVE).pack(
            side="left", padx=(12, 8))
        ctk.CTkOptionMenu(
            barra, values=list(ORDENES), variable=self.orden, command=lambda _: self.mostrar(),
            width=170, height=36, corner_radius=tema.RADIO_CONTROL, font=tema.fuente(13),
            fg_color=tema.TARJETA_2, button_color=tema.TARJETA_2, button_hover_color=tema.BORDE,
            text_color=tema.TEXTO, dropdown_fg_color=tema.TARJETA_2, dropdown_hover_color=tema.BORDE,
            dropdown_text_color=tema.TEXTO, dropdown_font=tema.fuente(13),
        ).pack(side="left")

        tema.boton(barra, "Abrir Excel", self.abrir_excel, width=120, height=36).pack(side="right", padx=16)

        # Flechas para moverse al período anterior o siguiente (por ejemplo, la semana pasada)
        navegacion = ctk.CTkFrame(self, fg_color="transparent")
        navegacion.pack(fill="x", pady=(18, 14))

        self.boton_anterior = tema.boton(navegacion, "◀", lambda: self.mover(-1), width=40, height=36)
        self.boton_anterior.pack(side="left")
        self.texto_periodo = ctk.CTkLabel(navegacion, font=tema.fuente(20, "bold"), text_color=tema.TEXTO)
        self.texto_periodo.pack(side="left", fill="x", expand=True)
        self.boton_actual = tema.boton(navegacion, "Actual", lambda: self.mover(-self.desplazamiento),
                                       width=80, height=36)
        self.boton_actual.pack(side="right")
        self.boton_siguiente = tema.boton(navegacion, "▶", lambda: self.mover(1), width=40, height=36)
        self.boton_siguiente.pack(side="right", padx=(0, 8))

    def armar_estadisticas(self):
        fila = ctk.CTkFrame(self, fg_color="transparent")
        fila.pack(fill="x", pady=(0, 14))
        fila.grid_columnconfigure((0, 1, 2), weight=1, uniform="estadisticas")

        self.estadisticas = {}
        for columna, (clave, titulo, color) in enumerate([
            ("total", "Calorías totales", tema.ACENTO),
            ("cantidad", "Comidas", tema.TEXTO),
            ("promedio", "Promedio por día", tema.AZUL),
        ]):
            caja = tema.tarjeta(fila)
            caja.grid(row=0, column=columna, sticky="nsew", padx=(0 if columna == 0 else 7, 0 if columna == 2 else 7))
            etiqueta = ctk.CTkLabel(caja, text=titulo, font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
            etiqueta.pack(anchor="w", padx=18, pady=(14, 0))
            valor = ctk.CTkLabel(caja, text="—", font=tema.fuente(28, "bold"), text_color=color)
            valor.pack(anchor="w", padx=18, pady=(0, 14))
            self.estadisticas[clave] = (etiqueta, valor)

    def armar_grafico(self):
        marco = tema.tarjeta(self)
        marco.pack(fill="x", pady=(0, 14))

        cabecera = ctk.CTkFrame(marco, fg_color="transparent")
        cabecera.pack(fill="x", padx=20, pady=(14, 0))
        self.titulo_grafico = ctk.CTkLabel(cabecera, text="", font=tema.fuente(12, "bold"),
                                           text_color=tema.TEXTO_SUAVE)
        self.titulo_grafico.pack(side="left")
        self.comparacion = ctk.CTkLabel(cabecera, text="", font=tema.fuente(12), text_color=tema.TEXTO_SUAVE)
        self.comparacion.pack(side="right")

        self.grafico = GraficoCalorias(marco, height=190)
        self.grafico.pack(fill="x", padx=12, pady=(4, 12))

    def armar_tabla(self):
        marco = tema.tarjeta(self)
        marco.pack(fill="both", expand=True)

        columnas = ("fecha", "hora", "plato", "calorias")
        self.tabla = ttk.Treeview(marco, columns=columnas, show="headings", style=tema.estilo_tabla(self))
        for columna, titulo, ancho, alineacion in [
            ("fecha", "FECHA", 120, "center"),
            ("hora", "HORA", 80, "center"),
            ("plato", "PLATO", 380, "w"),
            ("calorias", "CALORÍAS", 110, "e"),
        ]:
            self.tabla.heading(columna, text=titulo, anchor=alineacion)
            self.tabla.column(columna, width=ancho, anchor=alineacion, stretch=(columna == "plato"))
        self.tabla.tag_configure("par", background=tema.TARJETA_2)

        barra = ctk.CTkScrollbar(marco, command=self.tabla.yview, button_color=tema.BORDE,
                                 button_hover_color=tema.TEXTO_SUAVE)
        self.tabla.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y", padx=(0, 6), pady=10)
        self.tabla.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)

        self.sin_comidas = ctk.CTkLabel(marco, text="No hay comidas registradas en este período",
                                        font=tema.fuente(14), text_color=tema.TEXTO_SUAVE, fg_color=tema.TARJETA)

    def revisar_excel(self):
        # Se vuelve a leer el Excel solo si cambió, así la vista se actualiza sola con cada comida nueva
        modificacion = os.path.getmtime(ARCHIVO_EXCEL) if os.path.exists(ARCHIVO_EXCEL) else None
        if modificacion != self.ultima_modificacion:
            try:
                self.comidas = leer_comidas()
                self.ultima_modificacion = modificacion
            except Exception as exc:
                # Puede pasar si se lee justo mientras se está guardando; se reintenta en la próxima vuelta
                print("No se pudo leer el Excel:", exc)
            self.mostrar()
        self.after(SEGUNDOS_REVISAR_EXCEL * 1000, self.revisar_excel)

    def cambiar_periodo(self, periodo):
        self.periodo = periodo
        self.selector_periodo.set(periodo)
        self.desplazamiento = 0
        self.mostrar()

    def mover(self, pasos):
        self.desplazamiento += pasos
        self.mostrar()

    def mostrar(self):
        inicio, fin, texto = rango_del_periodo(self.periodo, self.desplazamiento, date.today())

        if inicio is None:
            visibles = list(self.comidas)
        else:
            visibles = [c for c in self.comidas if inicio <= c["momento"].date() < fin]

        clave, descendente = ORDENES[self.orden.get()]
        visibles.sort(key=clave, reverse=descendente)

        self.tabla.delete(*self.tabla.get_children())
        for numero, comida in enumerate(visibles):
            self.tabla.insert("", "end", tags=("par",) if numero % 2 else (), values=(
                f"{comida['momento']:%d/%m/%Y}",
                f"{comida['momento']:%H:%M}",
                comida["plato"],
                f"{formato_kcal(comida['calorias'])} kcal",
            ))

        if visibles:
            self.sin_comidas.place_forget()
        else:
            self.sin_comidas.place(relx=0.5, rely=0.5, anchor="center")

        self.texto_periodo.configure(text=texto)
        self.actualizar_estadisticas(visibles)
        self.actualizar_grafico(visibles, inicio, fin)

        # Las flechas no tienen sentido en "Todo", y no se puede ir más allá del período actual
        navegable = self.periodo != "Todo"
        self.boton_anterior.configure(state="normal" if navegable else "disabled")
        self.boton_siguiente.configure(state="normal" if navegable and self.desplazamiento < 0 else "disabled")
        self.boton_actual.configure(state="normal" if self.desplazamiento < 0 else "disabled")

    def actualizar_estadisticas(self, visibles):
        total = sum(c["calorias"] for c in visibles)
        etiqueta_promedio, valor_promedio = self.estadisticas["promedio"]

        self.estadisticas["total"][1].configure(text=f"{formato_kcal(total)} kcal" if visibles else "—")
        self.estadisticas["cantidad"][1].configure(text=str(len(visibles)) if visibles else "—")

        if self.periodo == "Día":
            etiqueta_promedio.configure(text="Promedio por comida")
            divisor = len(visibles)
        else:
            # Promedio sobre los días que tienen alguna comida registrada, así un día con la cámara
            # apagada no baja el promedio
            divisor = len({c["momento"].date() for c in visibles})
            dias = f" ({divisor} día{'s' if divisor != 1 else ''})" if divisor else ""
            etiqueta_promedio.configure(text=f"Promedio por día registrado{dias}")
        valor_promedio.configure(text=f"{formato_kcal(total / divisor)} kcal" if divisor else "—")

    def actualizar_grafico(self, visibles, inicio, fin):
        hoy = date.today()
        titulos = {"Día": "CALORÍAS POR COMIDA", "Semana": "CALORÍAS POR DÍA",
                   "Mes": "CALORÍAS POR DÍA", "Todo": "PROMEDIO DIARIO DE CADA MES"}
        self.titulo_grafico.configure(text=titulos[self.periodo])

        # La meta es diaria, así que la línea solo tiene sentido cuando cada barra es un día (o un promedio diario)
        meta = configuracion.obtener("meta_calorias_diarias") if self.periodo != "Día" else None
        self.grafico.mostrar(barras_del_periodo(visibles, self.periodo, inicio, fin, hoy), meta,
                             por_dia=(self.periodo == "Todo"))
        self.comparacion.configure(text=self.comparar_con_anterior(visibles, hoy))

    def comparar_con_anterior(self, visibles, hoy):
        """Texto como "▲ 12% de promedio diario vs. la semana anterior"."""
        if self.periodo == "Todo" or not visibles:
            return ""
        inicio, fin, _ = rango_del_periodo(self.periodo, self.desplazamiento - 1, hoy)
        anteriores = [c for c in self.comidas if inicio <= c["momento"].date() < fin]
        if not anteriores:
            return ""

        if self.periodo == "Día":
            actual = sum(c["calorias"] for c in visibles)
            previo = sum(c["calorias"] for c in anteriores)
            que, contra = "", "el día anterior"
        else:
            # Se compara el promedio por día registrado, así una semana que todavía no terminó
            # no parece "menos" solo por tener menos días
            def promedio(comidas):
                return sum(c["calorias"] for c in comidas) / len({c["momento"].date() for c in comidas})
            actual, previo = promedio(visibles), promedio(anteriores)
            que = "de promedio diario "
            contra = "la semana anterior" if self.periodo == "Semana" else "el mes anterior"

        cambio = (actual - previo) / previo * 100 if previo else 0
        if round(cambio) == 0:
            return f"= Igual {que}que {contra}"
        flecha = "▲" if cambio > 0 else "▼"
        return f"{flecha} {abs(cambio):.0f}% {que}vs. {contra}"

    def abrir_excel(self):
        if os.path.exists(ARCHIVO_EXCEL):
            os.startfile(ARCHIVO_EXCEL)
        else:
            self.texto_periodo.configure(text="Todavía no hay un Excel: se crea con la primera comida registrada")


if __name__ == "__main__":
    tema.configurar()
    ventana = ctk.CTk(fg_color=tema.FONDO)
    ventana.title(f"{logo.NOMBRE} - Historial de comidas")
    ventana.iconbitmap(logo.preparar_icono_ventana())
    ventana.geometry("900x640")
    ventana.minsize(760, 480)
    VistaHistorial(ventana).pack(fill="both", expand=True, padx=20, pady=20)
    ventana.mainloop()
