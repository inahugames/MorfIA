import os
import time

import cv2
import numpy as np
from google import genai
from google.genai import types


# Diagnóstico de la conexión con Gemini: revisa la clave, prueba el modelo que usa MorfIA con texto
# y con una imagen, y muestra cuánto tarda y el error exacto si falla.
# Ejecutar con: py probar_gemini.py

MODELO = "gemini-3.5-flash-lite"  # el mismo que proyecto.py

clave = os.environ.get("GEMINI_API_KEY", "")
print(f"Clave cargada: {'sí' if clave else 'NO'}", f"(empieza con {clave[:4]!r}, {len(clave)} caracteres)" if clave else "")
if clave and not clave.startswith("AIza"):
    print("  Aviso: las claves de Gemini (AI Studio) suelen empezar con 'AIza'. Esta parece de otro tipo.")
if not clave:
    raise SystemExit("Cargá la clave con: $env:GEMINI_API_KEY=\"...\"")

cliente = genai.Client()


def probar(nombre, contenidos):
    inicio = time.perf_counter()
    try:
        respuesta = cliente.models.generate_content(
            model=MODELO, contents=contenidos,
            config=types.GenerateContentConfig(http_options=types.HttpOptions(timeout=30000)))
        print(f"{nombre}: OK en {time.perf_counter() - inicio:.1f} s -> {respuesta.text.strip()[:80]!r}")
        return True
    except Exception as exc:
        print(f"{nombre}: FALLÓ en {time.perf_counter() - inicio:.1f} s -> {exc}")
        return False


print(f"\nProbando {MODELO}...")
if probar("Texto", ["Respondé solo: hola"]):
    imagen = np.full((480, 640, 3), 200, np.uint8)
    cv2.circle(imagen, (320, 240), 150, (40, 120, 220), -1)
    ok, jpg = cv2.imencode(".jpg", imagen)
    probar("Imagen", [types.Part.from_bytes(data=jpg.tobytes(), mime_type="image/jpeg"),
                      "¿Qué figura hay? Respondé en una palabra."])
    print("\nMorfIA espera a Gemini 5 segundos por imagen: si la prueba de imagen tardó más, ese es el problema.")
else:
    print("\nModelos 'flash' disponibles con esta clave:")
    try:
        for modelo in cliente.models.list():
            if "flash" in modelo.name:
                print("  ", modelo.name.replace("models/", ""))
    except Exception as exc:
        print("   No se pudo listar:", exc)
