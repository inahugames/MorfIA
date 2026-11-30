"""Intérprete de comandos de voz por reglas.

Recibe el texto que devolvió el reconocimiento de voz y decide qué quiso pedir el usuario.
No depende de la cámara ni de Internet, así que se puede probar solo (ver probar_interprete.py).
"""
import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

# Palabra de activación: "MorfIA" siempre funciona, y además el usuario puede elegir otra por voz
# ("MorfIA, tu nombre es Jarvis"), que se guarda en configuracion.json.
# El reconocedor de Google a veces escribe el nombre como otra palabra parecida ("Morfía", "morfina",
# "mor fía"...). Por eso no se busca la palabra exacta sino algo que SUENE parecido: se pasa a una
# "clave fonética" simplificada y se mide cuánto se parece.
NOMBRES_BASE = ["morfia"]
_nombre_elegido = None  # el que eligió el usuario, normalizado (por ejemplo "jarvis")
PARECIDO_FUERTE = 0.9   # suena casi igual: se acepta aunque no venga un comando después
PARECIDO_DEBIL = 0.58   # suena algo parecido: se acepta solo si lo que sigue es un comando válido

DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]


@dataclass
class Comando:
    intencion: str
    datos: dict = field(default_factory=dict)
    texto: str = ""


def normalizar(texto):
    """minúsculas, sin tildes ni signos, espacios simples."""
    texto = re.sub(r"(\d)[.,](\d{3})\b", r"\1\2", texto)  # "1.200" -> "1200"
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9ñ ]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# ---------------------------------------------------------------- palabra de activación

def clave_fonetica(texto):
    """Simplifica cómo suena una palabra: 'Morfía', 'morphia' y 'mor fía' quedan todas como 'morfia'."""
    clave = normalizar(texto).replace(" ", "")
    for antes, despues in [("ph", "f"), ("ee", "i"), ("ea", "i"), ("y", "i"), ("h", ""), ("v", "b"),
                           ("p", "f"), ("d", "t"), ("ae", "ai"), ("ei", "ai"), ("e", "i"), ("ll", "i")]:
        clave = clave.replace(antes, despues)
    return re.sub(r"(.)\1+", r"\1", clave)  # letras repetidas: "fitty" -> "fiti"


# Palabras comunes que suenan algo parecido al nombre y no deben confundirse con él
NO_ES_ACTIVACION = {"mi", "me", "mas", "mostrame", "mostra", "mira", "manana", "muy", "mucho", "mejor",
                    "menos", "media", "medio", "mitad", "mama", "mesa", "fin", "fue", "fui", "para", "por",
                    "pero", "pues", "bueno", "bien", "voy", "vos", "ver", "vamos", "porque", "poco", "primero"}


def configurar_nombre(nombre):
    """Cambia la palabra de activación elegida por el usuario (None o "MorfIA" = solo la de siempre)."""
    global _nombre_elegido
    nombre = normalizar(nombre or "")
    _nombre_elegido = None if not nombre or clave_fonetica(nombre) in map(clave_fonetica, NOMBRES_BASE) else nombre


def nombre_actual():
    """Cómo mostrar la palabra de activación en pantalla y en las respuestas."""
    return _nombre_elegido.title() if _nombre_elegido else "MorfIA"


def _grupo(letra):
    return "f" if letra in ("f", "b") else letra  # f, p, b y v se confunden mucho al transcribir


def _candidatos(palabras):
    """(parecido, palabras usadas, clave) para las primeras 1, 2 y 3 palabras contra cada nombre válido."""
    claves = [clave_fonetica(n) for n in NOMBRES_BASE + ([_nombre_elegido] if _nombre_elegido else [])]
    for n in (1, 2, 3):  # el reconocedor puede partir el nombre en varias palabras ("mor fía")
        if n <= len(palabras):
            clave = clave_fonetica(" ".join(palabras[:n]))
            for objetivo in claves:
                yield SequenceMatcher(None, clave, objetivo).ratio(), n, objetivo


def separar_activacion(texto):
    """Si la frase empieza con el nombre (o algo que suena parecido), devuelve (True, resto de la frase)."""
    palabras = normalizar(texto).split()
    if not palabras:
        return False, ""
    if palabras[0] in ("oye", "hola", "che", "ey", "eh") and len(palabras) > 1:  # "oye MorfIA..."
        activa, resto = separar_activacion(" ".join(palabras[1:]))
        if activa:
            return True, resto

    candidatos = sorted(_candidatos(palabras), reverse=True)
    # Suena casi igual: se acepta, aunque no venga nada después ("MorfIA" solo -> "¿Sí?")
    parecido, n, _ = candidatos[0]
    if parecido >= PARECIDO_FUERTE:
        return True, " ".join(palabras[n:])
    # Suena algo parecido ("Morfeo" por "MorfIA"): solo si empieza con el mismo sonido, no es una
    # palabra común y lo que sigue es un comando válido
    if palabras[0] not in NO_ES_ACTIVACION:
        inicial = _grupo(clave_fonetica(palabras[0])[:1])
        for parecido, n, objetivo in candidatos:
            resto = " ".join(palabras[n:])
            if parecido >= PARECIDO_DEBIL and resto and inicial == _grupo(objetivo[:1]) and \
                    interpretar(resto).intencion not in ("desconocido", "vacio", "si", "no"):
                return True, resto
    return False, " ".join(palabras)


# ---------------------------------------------------------------- números dichos con palabras

UNIDADES = {
    "cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
    "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
    "veintiun": 21, "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
    "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
    "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
    "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300,
    "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500, "quinientas": 500,
    "seiscientos": 600, "seiscientas": 600, "setecientos": 700, "setecientas": 700,
    "ochocientos": 800, "ochocientas": 800, "novecientos": 900, "novecientas": 900,
}


def extraer_numero(texto):
    """Busca un número en la frase, en cifras ('500', '1.500') o en palabras ('mil quinientas')."""
    cifras = re.search(r"\d+(?:[.,]\d{3})*", texto)
    if cifras:
        return int(re.sub(r"[.,]", "", cifras.group()))

    total, actual, encontrado = 0, 0, False
    for palabra in texto.split():
        if palabra in UNIDADES:
            actual += UNIDADES[palabra]
            encontrado = True
        elif palabra == "mil":
            total += (actual or 1) * 1000
            actual = 0
            encontrado = True
        elif palabra == "y" and encontrado:
            continue
        elif encontrado:
            break
    return total + actual if encontrado else None


# ---------------------------------------------------------------- días

def extraer_dia(texto):
    if "anteayer" in texto or "antes de ayer" in texto:
        return "anteayer"
    if "ayer" in texto:
        return "ayer"
    for dia in DIAS_SEMANA:
        if re.search(rf"\b{dia}\b", texto):
            return dia
    if "hoy" in texto:
        return "hoy"
    return None


# ---------------------------------------------------------------- reglas

def _contiene(texto, *opciones):
    return any(re.search(rf"\b{o}\b", texto) for o in opciones)


def _plato_mencionado(texto):
    """Saca el nombre del plato de frases como 'agregá una manzana de 80 calorías'."""
    t = re.sub(r"^(por favor )?", "", texto)
    t = re.sub(r"\b(agrega(le)?|agregar|anota(le)?|anotar|registra|registrar|suma(le)?|sumar|"
               r"carga|cargar|pone|poner|me comi|comi|acabo de comer|tambien)\b", " ", t)
    t = re.sub(r"\b(de|con)?\s*(\d+(?:[.,]\d{3})*|[a-z]+ ?)?\s*(calorias|kcal|kilocalorias)\b.*", " ", t)
    t = re.sub(r"\b(por favor|al registro|a mi registro|hoy|recien|ahora)\b", " ", t)
    t = re.sub(r"^\s*(un|una|unos|unas|el|la|los|las)\s+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


PATRONES_NOMBRE = [
    r"(?:despues de (?:que )?(?:decir|diga|digo)|cuando (?:te )?(?:diga|digo|digas)|al decir|si (?:te )?digo)\s+(.+)$",
    r"(?:tu nombre (?:es|sea|va a ser|ahora es)|te (?:vas a llamar|llamas|llamaras|llamo)|llamate|"
    r"cambia(?:te)? (?:tu|el) nombre (?:a|por)|ahora te llamas|tu palabra(?: de activacion)? (?:es|sea|va a ser)|"
    r"volve a llamarte|te voy a decir|te voy a llamar)\s+(.+)$",
]
PALABRAS_DE_RELLENO = {"por", "favor", "ahora", "a", "partir", "de", "desde", "ya", "dale", "porfa"}


def extraer_nombre_nuevo(t):
    """Devuelve el nombre nuevo si la frase pide cambiar la palabra de activación, si no None."""
    for patron in PATRONES_NOMBRE:
        encontrado = re.search(patron, t)
        if encontrado:
            palabras = [p for p in encontrado.group(1).split() if p not in PALABRAS_DE_RELLENO]
            return " ".join(palabras[:2])  # nombres de una o dos palabras
    return None


# ---------------------------------------------------------------- confirmaciones ("sí" / "no")

PALABRAS_SI = {"si", "dale", "confirmo", "confirmado", "obvio", "claro", "correcto", "afirmativo", "ok", "okay",
               "exacto", "seguro", "perfecto", "sip", "sii", "bueno"}
FRASES_SI = ("de una", "por supuesto", "esta bien", "hacelo")
# Un "sí" suelto es una sola sílaba y Google a veces lo escribe como otra cosa
SI_MAL_TRANSCRIPTO = {"c", "se", "sin", "6", "she", "see", "yes"}
PALABRAS_NO = {"no", "cancelar", "cancela", "cancelalo", "negativo", "dejalo", "deja", "nada", "nop"}
FRASES_NO = ("mejor no", "para nada", "ni ahi")


def respuesta_confirmacion(textos):
    """Mira todas las transcripciones posibles de una respuesta y devuelve "si", "no" o None si no queda claro.

    A diferencia de interpretar(), acepta el "sí" dentro de una frase ("sí, dale", "Samuel sí") y no toma
    como "no" cualquier cosa que no sea "sí": si no queda claro, devuelve None y se sigue esperando.
    """
    for texto in textos:
        t = separar_activacion(texto)[1] or normalizar(texto)  # sin el nombre adelante ("Samuel sí")
        palabras = set(t.split())
        dijo_no = bool(palabras & PALABRAS_NO) or any(f in t for f in FRASES_NO)
        dijo_si = bool(palabras & PALABRAS_SI) or any(f in t for f in FRASES_SI) or t in SI_MAL_TRANSCRIPTO
        if dijo_no:  # "no", "bueno, no", "sí... no, mejor no": ante la duda, no se hace nada
            return "no"
        if dijo_si:
            return "si"
    return None


def interpretar(texto):
    """Devuelve un Comando con la intención detectada, o intencion='desconocido'."""
    t = normalizar(texto)
    if not t:
        return Comando("vacio", texto=texto)

    numero = extraer_numero(t)
    dia = extraer_dia(t)
    habla_de_calorias = _contiene(t, "calorias", "caloria", "kcal", "kilocalorias", "comi", "comido")

    # Respuestas cortas (para confirmaciones)
    if t in ("si", "sí", "dale", "confirmo", "si dale", "obvio", "claro", "correcto", "afirmativo", "de una"):
        return Comando("si", texto=texto)
    if t in ("no", "cancelar", "cancela", "no gracias", "dejalo", "deja", "nada", "negativo"):
        return Comando("no", texto=texto)

    # Cambiar la voz: "usá la voz de Valentina", "cambiá la voz a Tomás", "hablá con voz de Chile"
    voz = re.search(r"\b(?:voz|acento)\b(?: de| a| por| con| en)? (?:la |el |una? )?(?:de )?(.+)$", t)
    if voz and _contiene(t, "cambia", "cambiar", "usa", "usar", "pone", "poner", "habla", "hablame", "quiero",
                         "elegi", "elegir", "proba", "probar", "otra"):
        return Comando("cambiar_voz", {"voz": voz.group(1)}, texto)
    if _contiene(t, "que voces hay", "que voces tenes", "voces disponibles", "lista de voces"):
        return Comando("listar_voces", texto=texto)

    # Cambiar la palabra de activación: "tu nombre es Jarvis", "escuchame cuando diga Jarvis"
    nombre = extraer_nombre_nuevo(t)
    if nombre is not None:
        return Comando("cambiar_nombre", {"nombre": nombre}, texto)
    if _contiene(t, "como te llamas", "cual es tu nombre", "como te digo", "como te llamo"):
        return Comando("decir_nombre", texto=texto)

    if _contiene(t, "ayuda", "que podes hacer", "que puedo decir", "comandos", "que sabes hacer"):
        return Comando("ayuda", texto=texto)

    if _contiene(t, "repeti", "repetir", "repetime", "repite", "de nuevo", "otra vez", "que dijiste"):
        return Comando("repetir", texto=texto)

    if _contiene(t, "pausa", "pausar", "pausa la deteccion", "deja de mirar", "desactiva", "apaga la deteccion"):
        return Comando("pausar_deteccion", texto=texto)
    if _contiene(t, "reanuda", "reanudar", "activa", "volve a mirar", "segui mirando", "prende la deteccion"):
        return Comando("reanudar_deteccion", texto=texto)

    if _contiene(t, "analiza", "analizar", "analizame", "mira el plato", "mira esto", "que es esto",
                 "fijate", "escanea", "saca una foto"):
        return Comando("analizar_plato", texto=texto)

    # Meta diaria
    if _contiene(t, "meta", "objetivo", "limite") and numero and not _contiene(t, "cuanto me falta", "falta"):
        return Comando("fijar_meta", {"calorias": numero}, texto)
    if _contiene(t, "falta", "faltan", "me queda", "me quedan", "puedo comer", "meta", "objetivo"):
        return Comando("cuanto_falta", texto=texto)

    # Borrar / corregir la última comida
    if _contiene(t, "borra", "borrar", "borrala", "elimina", "eliminar", "eliminala", "saca", "quita",
                 "deshace", "deshacer", "eso no lo comi", "no lo comi", "estuvo mal", "anula"):
        return Comando("borrar_ultima", texto=texto)
    if _contiene(t, "corregi", "corregir", "cambia", "cambiar", "modifica", "en realidad", "tenia", "eran",
                 "era de") and numero:
        return Comando("corregir_calorias", {"calorias": numero}, texto)

    # Agregar una comida a mano
    if _contiene(t, "agrega", "agregar", "agregale", "anota", "anotar", "anotale", "registra", "registrar",
                 "suma", "sumale", "carga", "cargar", "me comi", "acabo de comer"):
        plato = _plato_mencionado(t)
        if plato:
            return Comando("agregar_comida", {"plato": plato, "calorias": numero}, texto)

    # Consultas
    if _contiene(t, "semana", "semanal", "ultimos dias", r"ultimos \w+ dias", "grafico", "estadisticas"):
        return Comando("resumen_semana", texto=texto)
    if _contiene(t, "ultima comida", "ultimo plato", "que comi recien", "que fue lo ultimo", "lo ultimo que comi"):
        return Comando("ultima_comida", texto=texto)
    if dia and dia != "hoy" and (habla_de_calorias or _contiene(t, "que comi", "resumen", "mostra", "registro")):
        return Comando("calorias_dia", {"dia": dia}, texto)
    if habla_de_calorias or _contiene(t, "resumen", "total", "registro", "mostrame", "mostra", "que comi",
                                      "como voy", "panel", "hoy"):
        return Comando("calorias_hoy", texto=texto)

    return Comando("desconocido", texto=texto)
