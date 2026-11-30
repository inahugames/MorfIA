from datetime import date, timedelta

import configuracion
import habla
import ia_texto
import interprete
import registro
from historial import DIAS, formato_kcal
from interprete import DIAS_SEMANA


# Qué hace cada comando de voz. Consulta o cambia el registro (el Excel), responde en voz alta y le pide
# a la ventana que muestre lo que corresponde (el inicio, el historial de un día o de la semana, la ayuda).
# La ventana se maneja a través de `app` (ver ControlVentana en proyecto.py), porque tkinter solo se
# puede tocar desde el hilo principal y los comandos se ejecutan en el hilo de voz.

META_MINIMA, META_MAXIMA = 500, 10000  # las mismas que en ajustes.py

TEXTO_AYUDA = (
    "Podés decir: {nombre}, cuántas calorías comí hoy. Resumen de la semana. Qué comí ayer. "
    "Cuál fue la última comida. Borrá la última comida. La última tenía 500 calorías. "
    "Agregá una manzana de 80 calorías. Mi meta es 2000 calorías. Cuánto me falta. "
    "Analizá el plato. Pausá o reanudá la detección. Repetí. Y para cambiar mi nombre: tu nombre es, y el nombre."
)

LISTA_AYUDA = [
    ("cuántas calorías comí hoy", "total y comidas del día"),
    ("qué comí ayer  /  el lunes", "historial de ese día"),
    ("resumen de la semana", "historial de la semana"),
    ("cuál fue la última comida", "dice el último registro"),
    ("borrá la última comida", "la elimina (pide confirmación)"),
    ("la última tenía 500 calorías", "corrige las calorías"),
    ("agregá una manzana de 80 calorías", "carga una comida a mano"),
    ("mi meta es 2000 calorías", "cambia la meta diaria"),
    ("cuánto me falta", "calorías que quedan para la meta"),
    ("analizá el plato", "analiza la cámara ahora"),
    ("pausá  /  reanudá la detección", "detección automática de platos"),
    ("repetí", "repite la última respuesta"),
    ("tu nombre es Jarvis", "cambia la palabra para hablarme"),
    ("usá la voz de Valentina", "cambia la voz (o: \"voz de Chile\")"),
]


def resolver_dia(texto_dia):
    hoy = date.today()
    if not texto_dia or texto_dia == "hoy":
        return hoy
    if texto_dia == "ayer":
        return hoy - timedelta(days=1)
    if texto_dia == "anteayer":
        return hoy - timedelta(days=2)
    texto_dia = interprete.normalizar(texto_dia)
    if texto_dia in DIAS_SEMANA:
        return hoy - timedelta(days=(hoy.weekday() - DIAS_SEMANA.index(texto_dia)) % 7)
    return hoy


def nombre_dia(dia):
    diferencia = (date.today() - dia).days
    if diferencia == 0:
        return "hoy"
    if diferencia == 1:
        return "ayer"
    return f"el {DIAS[dia.weekday()].lower()} {dia.day}"


def kcal(n):
    return f"{formato_kcal(n)} calorías"


def comidas_del_dia(dia):
    return [c for c in registro.leer_comidas() if c["momento"].date() == dia]


class Ejecutor:
    def __init__(self, app):
        self.app = app

    def ejecutar(self, comando):
        """Ejecuta el comando. Si necesita confirmación, devuelve (acción si dice "sí", texto si dice "no")."""
        metodo = getattr(self, "_" + comando.intencion, None)
        if metodo is None:
            self.responder(f"Perdón, no te entendí. Decí {interprete.nombre_actual()}, ayuda, "
                           "para escuchar los comandos.", "aviso", fija=True)
            return None
        try:
            return metodo(**comando.datos)
        except registro.ExcelAbierto as exc:
            self.responder(f"No pude cambiar el registro: {exc}.", "aviso")
        except Exception as exc:
            print("Error al ejecutar el comando:", exc)
            self.responder("Tuve un problema al hacer eso, probá de nuevo.", "error")
        return None

    def responder(self, texto, tipo="ok", fija=False):
        # Se ve en la tarjeta de MorfIA de la ventana y se dice en voz alta
        self.app.informar(texto, tipo)
        habla.decir_en_cola(texto, fija=fija, para_repetir=not fija)

    # --- Consultas ---

    def _calorias_hoy(self, **_):
        self.resumen_de(date.today())

    def _calorias_dia(self, dia=None, **_):
        self.resumen_de(resolver_dia(dia))

    def resumen_de(self, dia):
        comidas = comidas_del_dia(dia)
        total = sum(c["calorias"] for c in comidas)
        self.app.mostrar("hoy" if dia == date.today() else "dia", fecha=dia)
        cuando = nombre_dia(dia)
        if not comidas:
            self.responder(f"No tengo comidas registradas {cuando}.")
        elif dia == date.today():
            meta = configuracion.obtener("meta_calorias_diarias")
            self.responder(f"Hoy llevás {kcal(total)} en {len(comidas)} comida{'s' if len(comidas) != 1 else ''}, "
                           f"de una meta de {formato_kcal(meta)}.")
        else:
            self.responder(f"{cuando.capitalize()} comiste {kcal(total)} en {len(comidas)} "
                           f"comida{'s' if len(comidas) != 1 else ''}.")

    def _resumen_semana(self, **_):
        self.app.mostrar("semana")
        desde = date.today() - timedelta(days=6)
        recientes = [c for c in registro.leer_comidas() if c["momento"].date() >= desde]
        dias = {c["momento"].date() for c in recientes}
        if not dias:
            self.responder("No hay comidas registradas en los últimos siete días.")
            return
        promedio = round(sum(c["calorias"] for c in recientes) / len(dias))
        self.responder(f"Te muestro la semana. En los días con registro comiste en promedio {kcal(promedio)}.")

    def _ultima_comida(self, **_):
        ultima = registro.ultima_comida()
        self.app.mostrar("hoy")
        if not ultima:
            self.responder("Todavía no hay comidas registradas.")
            return
        self.responder(f"Lo último fue {ultima['plato']}, con {kcal(ultima['calorias'])}, "
                       f"{nombre_dia(ultima['momento'].date())} a las {ultima['momento']:%H:%M}.")

    def _cuanto_falta(self, **_):
        meta = configuracion.obtener("meta_calorias_diarias")
        total = sum(c["calorias"] for c in comidas_del_dia(date.today()))
        self.app.mostrar("hoy")
        if total <= meta:
            self.responder(f"Llevás {formato_kcal(total)} de {formato_kcal(meta)}. "
                           f"Te quedan {kcal(meta - total)} para hoy.")
        else:
            self.responder(f"Llevás {formato_kcal(total)}: te pasaste {kcal(total - meta)} "
                           f"de tu meta de {formato_kcal(meta)}.", "aviso")

    # --- Cambios en el registro ---

    def _borrar_ultima(self, **_):
        ultima = registro.ultima_comida()
        if not ultima:
            self.responder("No hay nada para borrar.")
            return None

        def confirmar():
            try:
                borrada = registro.borrar_ultima_comida()
            except registro.ExcelAbierto as exc:
                self.responder(f"No pude borrarla: {exc}.", "aviso")
                return
            self.app.registro_cambiado(borrada=True)
            self.responder(f"Listo, borré {borrada['plato']}.")

        self.app.mostrar("hoy")
        self.responder(f"¿Borro {ultima['plato']} de {kcal(ultima['calorias'])}? Decí sí o no.", "aviso")
        return confirmar, "Bueno, no borro nada."

    def _corregir_calorias(self, calorias=None, **_):
        if not calorias:
            self.responder("Decime cuántas calorías tenía, por ejemplo: tenía 500 calorías.")
            return
        corregida = registro.corregir_ultima_comida(calorias)
        if not corregida:
            self.responder("No hay comidas para corregir.")
            return
        self.app.registro_cambiado()
        self.responder(f"Corregido: {corregida['plato']} ahora tiene {kcal(calorias)}.")

    def _agregar_comida(self, plato="", calorias=None, **_):
        if not plato:
            self.responder("¿Qué comida querés agregar?")
            return
        if not calorias:
            self.app.informar(f"Calculando las calorías de {plato}...", "analizando")
            estimacion = ia_texto.estimar_calorias(plato)
            plato, calorias = estimacion.plato or plato, estimacion.calorias
        plato = plato[:1].upper() + plato[1:]
        guardada = registro.registrar_comida(plato, int(calorias))
        self.app.registro_cambiado(plato=plato, calorias=int(calorias))
        if guardada:
            self.responder(f"Agregué {plato} con {kcal(calorias)}.")
        else:
            self.responder(f"Anoté {plato} con {kcal(calorias)}, pero se va a guardar cuando cierres el Excel.",
                           "aviso")

    def _fijar_meta(self, calorias=None, **_):
        if not calorias or not META_MINIMA <= calorias <= META_MAXIMA:
            self.responder(f"Decime una meta entre {formato_kcal(META_MINIMA)} y {formato_kcal(META_MAXIMA)} calorías.")
            return
        configuracion.guardar("meta_calorias_diarias", int(calorias))
        self.app.meta_cambiada()
        self.responder(f"Listo, tu meta diaria ahora es de {kcal(calorias)}.")

    # --- Control del programa ---

    def _analizar_plato(self, **_):
        if not self.app.analizar_ahora():
            self.responder("Todavía estoy analizando el plato anterior.", "aviso")

    def _pausar_deteccion(self, **_):
        self.app.pausar_deteccion(True)
        self.responder("Pausé la detección automática. Decí reanudá la detección para volver.", "aviso")

    def _reanudar_deteccion(self, **_):
        self.app.pausar_deteccion(False)
        self.responder("Listo, vuelvo a mirar la mesa.")

    def _repetir(self, **_):
        texto = habla.ultimo_mensaje or "Todavía no dije nada."
        self.app.informar(texto, "ok")
        habla.decir_en_cola(texto, para_repetir=False)

    def _ayuda(self, **_):
        # La lista completa se ve en la ventana de ayuda; leerla entera en voz alta tarda medio minuto
        self.app.mostrar("ayuda")
        nombre = interprete.nombre_actual()
        self.responder(f"Te muestro los comandos en la pantalla. Empezá siempre con {nombre}.", fija=True)

    def _si(self, **_):
        self.responder("No había nada para confirmar.")

    _no = _si

    def _vacio(self, **_):
        pass

    # --- Voz de MorfIA ---

    def _cambiar_voz(self, voz="", **_):
        from ajustes import VOCES  # acá, para no cargar la ventana de ajustes al importar este módulo
        buscado = interprete.normalizar(voz)
        palabras = set(buscado.split())
        elegida = None
        for codigo, nombre, pais, tipo in VOCES:  # primero por nombre ("Valentina")
            if interprete.normalizar(nombre) in palabras:
                elegida = (codigo, nombre, pais)
                break
        if elegida is None:  # después por país ("de Chile"), prefiriendo "mujer"/"hombre" si lo dijo
            tipo_pedido = "Hombre" if palabras & {"hombre", "masculina", "varon"} else \
                          "Mujer" if palabras & {"mujer", "femenina"} else None
            for codigo, nombre, pais, tipo in VOCES:
                if interprete.normalizar(pais) in buscado and tipo_pedido in (None, tipo):
                    elegida = (codigo, nombre, pais)
                    break
        if elegida is None:
            nombres = ", ".join(n for _, n, _, _ in VOCES[:6])
            self.responder(f"No encontré esa voz. Probá con un nombre, por ejemplo {nombres}, o con un país.", "aviso")
            return
        codigo, nombre, pais = elegida
        configuracion.guardar("voz", codigo)
        self.app.voz_cambiada()
        self.responder(f"Listo, ahora hablo con la voz de {nombre}, de {pais}.")

    def _listar_voces(self, **_):
        from ajustes import VOCES
        paises = []
        for _, _, pais, _ in VOCES:
            if pais not in paises:
                paises.append(pais)
        self.responder(f"Tengo {len(VOCES)} voces, de {', '.join(paises[:-1])} y {paises[-1]}. "
                       "Decí por ejemplo: usá la voz de Valentina. También las podés escuchar en los ajustes.")

    # --- Palabra para hablarle ---

    def _cambiar_nombre(self, nombre="", **_):
        limpio = interprete.normalizar(nombre)
        if len(limpio.replace(" ", "")) < 3:
            self.responder("No entendí el nombre. Probá de nuevo, por ejemplo: tu nombre es Jarvis.", "aviso")
            return None
        if interprete.interpretar(limpio).intencion not in ("desconocido", "vacio"):
            self.responder(f"{limpio.title()} se parece a un comando, mejor elegí otro nombre.", "aviso")
            return None
        volver = interprete.clave_fonetica(limpio) in map(interprete.clave_fonetica, interprete.NOMBRES_BASE)
        mostrar = "MorfIA" if volver else limpio.title()

        def confirmar():
            configuracion.guardar("nombre_activacion", None if volver else limpio)
            interprete.configurar_nombre(None if volver else limpio)
            if volver:
                self.responder("Listo, vuelvo a responder solo a MorfIA.")
            else:
                self.responder(f"Listo, desde ahora decí {mostrar} antes de cada pregunta. "
                               "MorfIA también sigue funcionando.")

        self.responder(f"¿Querés que te escuche cuando digas {mostrar}? Decí sí o no.", "aviso")
        return confirmar, "Bueno, dejo el nombre como estaba."

    def _decir_nombre(self, **_):
        nombre = interprete.nombre_actual()
        extra = "" if nombre == "MorfIA" else " También respondo a MorfIA."
        self.responder(f"Me llamo {nombre}. Decí {nombre} antes de cada pregunta.{extra}")
