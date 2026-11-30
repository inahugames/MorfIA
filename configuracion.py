import json
import os


# Ajustes que se cambian desde el programa (botón ⚙ o comandos de voz) y se guardan en configuracion.json,
# junto al programa.
# Si el archivo no existe o le falta algún valor, se usan los de VALORES_INICIALES.
ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "configuracion.json")
VALORES_INICIALES = {
    "meta_calorias_diarias": 2000,
    "voz": "es-AR-ElenaNeural",
    "nombre_activacion": None,  # palabra extra para hablarle, elegida por voz ("tu nombre es Jarvis")
}

_valores = None


def obtener(clave):
    global _valores
    if _valores is None:
        _valores = dict(VALORES_INICIALES)
        try:
            with open(ARCHIVO, encoding="utf-8") as archivo:
                _valores.update(json.load(archivo))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            print("No se pudo leer la configuración, se usan los valores iniciales:", exc)
    return _valores[clave]


def guardar(clave, valor):
    obtener(clave)  # asegura que estén cargados los demás valores, para no pisarlos
    _valores[clave] = valor
    with open(ARCHIVO, "w", encoding="utf-8") as archivo:
        json.dump(_valores, archivo, indent=2, ensure_ascii=False)
