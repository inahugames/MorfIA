"""Prueba automática del intérprete de comandos de voz (no necesita cámara, micrófono ni Internet).

Cada caso es una frase como la devolvería el reconocedor de voz y la intención esperada.
Al final muestra el porcentaje de aciertos por comando: son los datos de la Tabla de
Resultados sobre el intérprete. Agregá frases nuevas que digan ustedes para ampliar la muestra.

Ejecutar con:  python probar_interprete.py
"""
from collections import defaultdict

from interprete import interpretar, separar_activacion

CASOS = [
    # (frase transcripta, intención esperada, datos esperados)
    ("MorfIA cuántas calorías comí hoy", "calorias_hoy", {}),
    ("morfia cuántas calorías llevo", "calorias_hoy", {}),
    ("MorfIA mostrame el resumen de hoy", "calorias_hoy", {}),
    ("MorfIA qué comí hoy", "calorias_hoy", {}),
    ("Morfía total del día", "calorias_hoy", {}),
    ("MorfIA cómo voy hoy", "calorias_hoy", {}),
    ("MorfIA qué comí ayer", "calorias_dia", {"dia": "ayer"}),
    ("MorfIA cuántas calorías comí el lunes", "calorias_dia", {"dia": "lunes"}),
    ("morfia calorías de anteayer", "calorias_dia", {"dia": "anteayer"}),
    ("MorfIA mostrame el registro del sábado", "calorias_dia", {"dia": "sabado"}),
    ("MorfIA resumen de la semana", "resumen_semana", {}),
    ("MorfIA mostrame los últimos 7 días", "resumen_semana", {}),
    ("morfia cómo vengo esta semana", "resumen_semana", {}),
    ("MorfIA mostrame el gráfico", "resumen_semana", {}),
    ("MorfIA cuál fue la última comida", "ultima_comida", {}),
    ("MorfIA qué comí recién", "ultima_comida", {}),
    ("morfia último plato", "ultima_comida", {}),
    ("MorfIA borrá la última comida", "borrar_ultima", {}),
    ("MorfIA eliminá lo último", "borrar_ultima", {}),
    ("morfia eso no lo comí", "borrar_ultima", {}),
    ("MorfIA deshacer", "borrar_ultima", {}),
    ("MorfIA la última comida tenía 500 calorías", "corregir_calorias", {"calorias": 500}),
    ("MorfIA corregí a 350", "corregir_calorias", {"calorias": 350}),
    ("MorfIA en realidad eran 1.200 calorías", "corregir_calorias", {"calorias": 1200}),
    ("MorfIA cambiá las calorías a ochocientas", "corregir_calorias", {"calorias": 800}),
    ("MorfIA agregá una manzana de 80 calorías", "agregar_comida", {"plato": "manzana", "calorias": 80}),
    ("MorfIA anotá un café con leche", "agregar_comida", {"plato": "cafe con leche"}),
    ("morfia me comí una banana", "agregar_comida", {"plato": "banana"}),
    ("MorfIA registrá dos empanadas de 600 calorías", "agregar_comida", {"plato": "dos empanadas", "calorias": 600}),
    ("MorfIA mi meta es 2000 calorías", "fijar_meta", {"calorias": 2000}),
    ("MorfIA poné el objetivo en mil ochocientas", "fijar_meta", {"calorias": 1800}),
    ("MorfIA cuánto me falta", "cuanto_falta", {}),
    ("morfia cuántas calorías me quedan", "cuanto_falta", {}),
    ("MorfIA cuánto más puedo comer", "cuanto_falta", {}),
    ("MorfIA analizá el plato", "analizar_plato", {}),
    ("MorfIA mirá esto", "analizar_plato", {}),
    ("morfia qué es esto", "analizar_plato", {}),
    ("MorfIA repetí", "repetir", {}),
    ("MorfIA qué dijiste", "repetir", {}),
    ("MorfIA ayuda", "ayuda", {}),
    ("MorfIA qué podés hacer", "ayuda", {}),
    ("MorfIA pausá la detección", "pausar_deteccion", {}),
    ("MorfIA reanudá la detección", "reanudar_deteccion", {}),
    ("MorfIA poné música", "desconocido", {}),
    ("sí", "si", {}),
    ("no", "no", {}),
    ("dale", "si", {}),
]

# Conjunto de validación: frases escritas DESPUÉS de ajustar las reglas y que no se usaron
# para corregirlas. Mide qué tan bien generaliza el intérprete a formas de hablar nuevas.
VALIDACION = [
    ("MorfIA decime las calorías de hoy", "calorias_hoy"), ("morfía cuánto comí hoy", "calorias_hoy"),
    ("MorfIA cuántas calorías consumí", "calorias_hoy"), ("mor fía mostrame mi día", "calorias_hoy"),
    ("MorfIA qué comí el martes", "calorias_dia"), ("MorfIA y ayer cuántas calorías", "calorias_dia"),
    ("MorfIA cómo me fue la semana pasada", "resumen_semana"), ("MorfIA estadísticas", "resumen_semana"),
    ("MorfIA qué fue lo último que comí", "ultima_comida"), ("MorfIA decime el último registro", "ultima_comida"),
    ("MorfIA sacá eso", "borrar_ultima"), ("MorfIA anulá la última", "borrar_ultima"),
    ("MorfIA me equivoqué borralo", "borrar_ultima"), ("MorfIA eran 300 calorías", "corregir_calorias"),
    ("MorfIA modificá a 450", "corregir_calorias"), ("MorfIA sumale un yogur", "agregar_comida"),
    ("MorfIA cargá una milanesa con puré", "agregar_comida"), ("MorfIA acabo de comer una pera", "agregar_comida"),
    ("MorfIA quiero comer 1800 por día", "fijar_meta"), ("MorfIA mi límite es 2200", "fijar_meta"),
    ("MorfIA cuánto me queda para hoy", "cuanto_falta"), ("MorfIA llegué a la meta", "cuanto_falta"),
    ("MorfIA escaneá la comida", "analizar_plato"), ("MorfIA fijate qué hay en el plato", "analizar_plato"),
    ("MorfIA otra vez", "repetir"), ("MorfIA no te escuché", "repetir"), ("MorfIA qué comandos hay", "ayuda"),
    ("MorfIA dejá de mirar", "pausar_deteccion"), ("MorfIA seguí mirando", "reanudar_deteccion"),
    ("MorfIA qué hora es", "desconocido"),
]

# Formas en que Google puede transcribir "MorfIA": todas deben activar el comando
VARIANTES_RECONOCIDAS = [
    "Morfía cuántas calorías", "Morfina resumen de la semana", "mor fía cuánto me falta",
    "Morfeo cuántas calorías comí hoy", "more fia ayuda", "Orfía analizá el plato", "oye Morfía qué comí ayer",
]

FRASES_SIN_ACTIVACION = [  # conversación normal que NO debe activar a MorfIA
    "pasame la sal", "qué rico está esto", "mañana voy al gimnasio", "ayer comí mucho",
    "fijate si hay pan", "hoy hace calor", "mostrame el resumen", "mi meta es 2000",
    "me comí una banana", "mirá esto", "mañana como pizza", "pero cuántas calorías tiene",
]


def main():
    por_intencion = defaultdict(lambda: [0, 0])
    errores = []
    for frase, esperada, datos in CASOS:
        activa, resto = separar_activacion(frase)
        comando = interpretar(resto if activa else frase)
        ok = comando.intencion == esperada and all(comando.datos.get(k) == v for k, v in datos.items())
        por_intencion[esperada][0] += ok
        por_intencion[esperada][1] += 1
        if not ok:
            errores.append((frase, esperada, comando.intencion, comando.datos))

    falsas = [f for f in FRASES_SIN_ACTIVACION if separar_activacion(f)[0]]
    no_activadas = [f for f in VARIANTES_RECONOCIDAS if not separar_activacion(f)[0]]

    print("== Conjunto de desarrollo (usado para ajustar las reglas) ==")
    print(f"{'Intención':<22}{'Aciertos':>10}{'Casos':>8}{'%':>8}")
    total_ok = total = 0
    for intencion, (ok, n) in sorted(por_intencion.items()):
        print(f"{intencion:<22}{ok:>10}{n:>8}{ok / n:>8.0%}")
        total_ok, total = total_ok + ok, total + n
    print(f"{'TOTAL':<22}{total_ok:>10}{total:>8}{total_ok / total:>8.0%}")
    print(f"Activaciones falsas: {len(falsas)} de {len(FRASES_SIN_ACTIVACION)} frases sin 'MorfIA'")
    for frase, esperada, obtenida, datos in errores:
        print(f"  ✗ «{frase}»: esperaba {esperada}, obtuvo {obtenida} {datos}")
    print(f"Variantes mal transcriptas de 'MorfIA' reconocidas: "
          f"{len(VARIANTES_RECONOCIDAS) - len(no_activadas)} de {len(VARIANTES_RECONOCIDAS)}")
    for frase in no_activadas:
        print(f"  ✗ no se activó: «{frase}»")
    for frase in falsas:
        print(f"  ✗ se activó sin 'MorfIA': «{frase}»")
    print("\n== Conjunto de validación (frases nuevas, no usadas para ajustar) ==")
    ok_val = a_ia = 0
    for frase, esperada in VALIDACION:
        activa, resto = separar_activacion(frase)
        obtenida = interpretar(resto if activa else frase).intencion
        if obtenida == esperada:
            ok_val += 1
        else:
            a_ia += obtenida == "desconocido"
            print(f"  ✗ «{frase}»: esperaba {esperada}, obtuvo {obtenida}")
    print(f"Aciertos: {ok_val} de {len(VALIDACION)} ({ok_val / len(VALIDACION):.0%}); "
          f"de los errores, {a_ia} quedaron como 'desconocido' y pasarían a la IA")



if __name__ == "__main__":
    main()
