import csv
import os
import statistics
from collections import Counter

from metricas import ARCHIVO


# Resume metricas.csv en los números que van en la sección Resultados del trabajo.
# Ejecutar con: py resumen_metricas.py


def tiempos(filas):
    valores = sorted(float(f["segundos"]) for f in filas if f["segundos"])
    if not valores:
        return "sin datos"
    p90 = valores[min(len(valores) - 1, round(0.9 * (len(valores) - 1)))]
    return (f"n={len(valores)}  media={statistics.mean(valores):.2f} s  mediana={statistics.median(valores):.2f} s  "
            f"p90={p90:.2f} s  máx={max(valores):.2f} s")


def main():
    if not os.path.exists(ARCHIVO):
        raise SystemExit("Todavía no hay metricas.csv: usá MorfIA un rato y volvé a correr este script")
    with open(ARCHIVO, newline="", encoding="utf-8") as archivo:
        filas = list(csv.DictReader(archivo))
    analisis = [f for f in filas if f["tipo"] == "analisis"]
    reconocimiento = [f for f in filas if f["tipo"] == "reconocimiento"]
    comandos = [f for f in filas if f["tipo"] == "comando"]

    print("== Análisis de platos ==")
    print("Resultados:", dict(Counter(f["resultado"] for f in analisis)))
    print("Origen del disparo:", dict(Counter(f["extra"].split(";")[0] for f in analisis)))
    print("Tiempo de respuesta de la IA:", tiempos([f for f in analisis if f["resultado"] != "error"]))

    print("\n== Reconocimiento de voz ==")
    conteo = Counter(f["resultado"] for f in reconocimiento)
    total = sum(conteo.values()) or 1
    for resultado, n in conteo.items():
        print(f"  {resultado}: {n} ({n / total:.0%})")
    print("Tiempo de transcripción:", tiempos([f for f in reconocimiento if f["resultado"] == "ok"]))

    print("\n== Comandos interpretados ==")
    for intencion, n in Counter(f["resultado"] for f in comandos).most_common():
        print(f"  {intencion}: {n}")
    print("Resueltos por reglas:", sum(f["extra"] == "reglas" for f in comandos),
          "| por IA:", sum(f["extra"] == "ia" for f in comandos))
    print("Tiempo de interpretación con IA:", tiempos([f for f in comandos if f["extra"] == "ia"]))


if __name__ == "__main__":
    main()
