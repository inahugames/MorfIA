"""Muestra los micrófonos de la PC con su número, para elegir uno con MORFIA_INDICE_MICROFONO."""
import sounddevice

for indice, dispositivo in enumerate(sounddevice.query_devices()):
    if dispositivo["max_input_channels"] > 0:
        marca = "  (predeterminado)" if indice == sounddevice.default.device[0] else ""
        print(f"{indice}: {dispositivo['name']}{marca}")
