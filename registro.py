import os
from datetime import datetime, time

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill


# El Excel se guarda junto al programa, sin importar desde qué carpeta se lo ejecute
ARCHIVO_EXCEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "registro_comidas.xlsx")
HOJA = "Comidas"
ENCABEZADOS = ["Fecha", "Hora", "Plato", "Calorías"]

# Comidas que no se pudieron guardar porque el Excel estaba abierto; se reintentan en la próxima escritura
pendientes = []


def crear_excel():
    libro = Workbook()
    hoja = libro.active
    hoja.title = HOJA
    hoja.append(ENCABEZADOS)

    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="4F81BD")

    for columna, ancho in zip("ABCD", [12, 10, 40, 10]):
        hoja.column_dimensions[columna].width = ancho

    hoja.freeze_panes = "A2"  # los encabezados quedan fijos al bajar
    return libro


def registrar_comida(plato, calorias):
    """Agrega una comida al Excel. Si el archivo está abierto en Excel, la guarda para más tarde."""
    ahora = datetime.now()
    pendientes.append((ahora.date(), ahora.time().replace(microsecond=0), plato, calorias))
    return guardar_pendientes()


def guardar_pendientes():
    if not pendientes:
        return True

    libro = load_workbook(ARCHIVO_EXCEL) if os.path.exists(ARCHIVO_EXCEL) else crear_excel()
    hoja = libro[HOJA]

    for fecha, hora, plato, calorias in pendientes:
        hoja.append([fecha, hora, plato, calorias])
        fila = hoja.max_row
        hoja.cell(fila, 1).number_format = "DD/MM/YYYY"
        hoja.cell(fila, 2).number_format = "HH:MM"

    # Filtros de Excel sobre toda la tabla, por si se quiere filtrar desde el propio Excel
    hoja.auto_filter.ref = f"A1:D{hoja.max_row}"

    try:
        libro.save(ARCHIVO_EXCEL)
    except PermissionError:
        print(f"No se pudo guardar en el Excel (¿está abierto?). Se reintentará con la próxima comida "
              f"({len(pendientes)} pendiente/s)")
        return False

    pendientes.clear()
    return True


def leer_comidas():
    """Devuelve todas las comidas registradas como una lista de diccionarios."""
    if not os.path.exists(ARCHIVO_EXCEL):
        return []

    libro = load_workbook(ARCHIVO_EXCEL, read_only=True)
    comidas = []

    for fecha, hora, plato, calorias in libro[HOJA].iter_rows(min_row=2, max_col=4, values_only=True):
        if fecha is None:
            continue
        # openpyxl devuelve las fechas como datetime; la hora puede venir como time, datetime o vacía
        # (por ejemplo, si se editó el Excel a mano)
        if isinstance(fecha, datetime):
            fecha = fecha.date()
        if isinstance(hora, datetime):
            hora = hora.time()
        momento = datetime.combine(fecha, hora or time(0))
        comidas.append({"momento": momento, "plato": plato or "", "calorias": int(calorias or 0)})

    libro.close()
    return comidas


# --- Cambios hechos con comandos de voz ("borrá la última comida", "la última tenía 500 calorías") ---

class ExcelAbierto(Exception):
    """El Excel está abierto en otro programa y no se puede modificar."""


def _ultima_fila(hoja):
    # La última fila con fecha (al final puede haber filas vacías si se editó el Excel a mano)
    for fila in range(hoja.max_row, 1, -1):
        if hoja.cell(fila, 1).value is not None:
            return fila
    return None


def _comida_de_fila(hoja, fila):
    fecha, hora, plato, calorias = (hoja.cell(fila, columna).value for columna in range(1, 5))
    if isinstance(fecha, datetime):
        fecha = fecha.date()
    if isinstance(hora, datetime):
        hora = hora.time()
    return {"momento": datetime.combine(fecha, hora or time(0)), "plato": plato or "", "calorias": int(calorias or 0)}


def _comida_pendiente(indice):
    fecha, hora, plato, calorias = pendientes[indice]
    return {"momento": datetime.combine(fecha, hora), "plato": plato, "calorias": int(calorias)}


def _guardar_libro(libro):
    try:
        libro.save(ARCHIVO_EXCEL)
    except PermissionError:
        raise ExcelAbierto("Cerrá el Excel para poder modificar el registro") from None


def ultima_comida():
    """La última comida registrada (incluida una pendiente de guardar), o None."""
    if pendientes:
        return _comida_pendiente(-1)
    comidas = leer_comidas()
    return comidas[-1] if comidas else None


def borrar_ultima_comida():
    """Borra la última comida registrada y la devuelve (None si no había)."""
    if pendientes:
        comida = _comida_pendiente(-1)
        pendientes.pop()
        return comida
    if not os.path.exists(ARCHIVO_EXCEL):
        return None
    libro = load_workbook(ARCHIVO_EXCEL)
    hoja = libro[HOJA]
    fila = _ultima_fila(hoja)
    if fila is None:
        return None
    comida = _comida_de_fila(hoja, fila)
    hoja.delete_rows(fila)
    hoja.auto_filter.ref = f"A1:D{max(hoja.max_row, 1)}"
    _guardar_libro(libro)
    return comida


def corregir_ultima_comida(calorias):
    """Cambia las calorías de la última comida registrada y la devuelve (None si no había)."""
    if pendientes:
        fecha, hora, plato, _ = pendientes[-1]
        pendientes[-1] = (fecha, hora, plato, int(calorias))
        return _comida_pendiente(-1)
    if not os.path.exists(ARCHIVO_EXCEL):
        return None
    libro = load_workbook(ARCHIVO_EXCEL)
    hoja = libro[HOJA]
    fila = _ultima_fila(hoja)
    if fila is None:
        return None
    hoja.cell(fila, 4).value = int(calorias)
    _guardar_libro(libro)
    return _comida_de_fila(hoja, fila)
