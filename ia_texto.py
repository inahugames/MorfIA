import json
import shutil
import subprocess

from google import genai
from google.genai import types
from pydantic import BaseModel


# Consultas de solo texto a la IA, para los comandos de voz: entender una frase que el intérprete por
# reglas no reconoció, y estimar las calorías de una comida dicha en voz alta ("agregá una empanada").
# Igual que el análisis de imágenes: primero Gemini y, si falla, Claude.

MODELO_GEMINI = "gemini-3.5-flash-lite"  # el mismo que usa proyecto.py para las imágenes
SEGUNDOS_TIMEOUT_GEMINI = 10              # Google no acepta menos de 10
CLAUDE_CLI = shutil.which("claude")

INTENCIONES = (
    "calorias_hoy, calorias_dia, resumen_semana, ultima_comida, borrar_ultima, corregir_calorias, "
    "agregar_comida, fijar_meta, cuanto_falta, analizar_plato, repetir, ayuda, pausar_deteccion, "
    "reanudar_deteccion, desconocido"
)

_cliente = None


class ComandoInterpretado(BaseModel):
    intencion: str
    plato: str
    calorias: int
    dia: str


class EstimacionCalorias(BaseModel):
    plato: str
    calorias: int


def _consultar(pregunta, esquema):
    global _cliente
    try:
        if _cliente is None:
            _cliente = genai.Client()
        respuesta = _cliente.models.generate_content(
            model=MODELO_GEMINI,
            contents=[pregunta],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=esquema,
                http_options=types.HttpOptions(timeout=SEGUNDOS_TIMEOUT_GEMINI * 1000),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        )
        if respuesta.parsed is not None:
            return respuesta.parsed
        print("Gemini no devolvió un JSON válido, probando con Claude")
    except Exception as exc:
        print(f"Falló {MODELO_GEMINI}, probando con Claude:", exc)

    if CLAUDE_CLI is None:
        raise RuntimeError("Gemini no respondió y no se encontró el comando 'claude'")
    resultado = subprocess.run(
        [CLAUDE_CLI, "-p", pregunta, "--output-format", "json",
         "--json-schema", json.dumps(esquema.model_json_schema())],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    if resultado.returncode != 0:
        raise RuntimeError(f"Claude falló: {resultado.stderr or resultado.stdout}")
    salida = json.loads(resultado.stdout)
    if salida.get("structured_output"):
        return esquema.model_validate(salida["structured_output"])
    texto = salida.get("result", "")
    return esquema.model_validate_json(texto[texto.find("{"):texto.rfind("}") + 1])


def interpretar_comando(frase):
    pregunta = (
        "Sos el intérprete de comandos de voz de MorfIA, un registro de comidas y calorías. "
        f"El usuario dijo: \"{frase}\". Elegí la intención entre: {INTENCIONES}. "
        "Si menciona un plato ponelo en plato, si menciona calorías ponelas en calorias (si no, 0), "
        "y si menciona un día ponelo en dia como 'hoy', 'ayer', 'anteayer' o el nombre del día de la semana "
        "(si no, vacío). Si no tiene que ver con MorfIA, usá desconocido."
    )
    return _consultar(pregunta, ComandoInterpretado)


def estimar_calorias(plato):
    pregunta = (
        f"Estimá las calorías de una porción normal de: {plato}. "
        "Devolvé el nombre del plato corregido y las calorías como número entero."
    )
    return _consultar(pregunta, EstimacionCalorias)
