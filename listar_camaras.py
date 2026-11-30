"""Muestra qué cámaras de la computadora funcionan, para elegir una con MORFIA_CAMARA."""
import os

import cv2

cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_SILENT)

for indice in range(6):
    cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(indice)
    ok, frame = cap.read() if cap.isOpened() else (False, None)
    cap.release()
    if ok:
        alto, ancho = frame.shape[:2]
        print(f"{indice}: cámara funcionando ({ancho}x{alto})")
        cv2.imwrite(f"camara_{indice}.jpg", frame)

print("Se guardó una foto de cada una (camara_N.jpg) para que veas cuál es cuál.")
