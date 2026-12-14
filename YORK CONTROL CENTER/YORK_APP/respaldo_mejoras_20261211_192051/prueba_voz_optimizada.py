# -*- coding: utf-8 -*-

import json
import time
import queue
import threading
import subprocess
import sys
import wave

from vosk import Model, KaldiRecognizer
from vocabulario_york import obtener_vocabulario

FRECUENCIA = 16000

ruta = (
    "modelos/vosk-model-small-es-0.42"
    if "original" in sys.argv
    else "modelos/vosk-model-york-optimizado"
)

modelo = Model(ruta)

gramatica = obtener_vocabulario(
    lambda p: modelo.vosk_model_find_word(p) >= 0
)

reconocedor = KaldiRecognizer(
    modelo, FRECUENCIA, gramatica
)

# Calentar el modelo antes de escuchar.
try:
    with wave.open("prueba_voz.wav", "rb") as entrada:
        if (entrada.getframerate(),
            entrada.getnchannels(),
            entrada.getsampwidth()) == (16000, 1, 2):

            for _ in range(20):
                datos = entrada.readframes(1600)
                if not datos:
                    break
                reconocedor.AcceptWaveform(datos)
except (OSError, wave.Error):
    pass

reconocedor.Reset()

cola = queue.Queue(maxsize=8)
saturado = threading.Event()
terminado = threading.Event()

paradas = {
    "detente",
    "york para",
    "york detente",
    "york alto",
    "york quieto",
    "york stop"
}

comandos = set(json.loads(gramatica))

microfono = subprocess.Popen(
    [
        "arecord",
        "-D", "plughw:C920,0",
        "-f", "S16_LE",
        "-r", "16000",
        "-c", "1",
        "--buffer-time=200000",
        "--period-time=25000",
        "--fatal-errors",
        "-t", "raw", "-q"
    ],
    stdout=subprocess.PIPE,
    bufsize=0
)

def capturar():
    try:
        while True:
            bloque = bytearray()

            while len(bloque) < 800:
                datos = microfono.stdout.read(
                    800-len(bloque)
                )

                if not datos:
                    return

                bloque.extend(datos)

            try:
                cola.put_nowait(
                    (time.monotonic(), bytes(bloque))
                )
            except queue.Full:
                saturado.set()
                return
    finally:
        terminado.set()

threading.Thread(
    target=capturar,
    daemon=True
).start()

maximo = 0
espera_maxima = 0
cola_maxima = 0
contador = 0
informe = time.monotonic()

print("MODELO:", ruta)
print("YORK: ESCUCHANDO INSTRUCCIONES")

try:
    while True:

        if saturado.is_set():
            print("ALERTA: SATURACION 8/8")
            break

        try:
            marca, audio = cola.get(timeout=0.2)
        except queue.Empty:
            if terminado.is_set():
                break
            continue

        inicio = time.monotonic()
        edad = inicio-marca

        if edad > 0.20:
            print("ALERTA: AUDIO RETRASADO")
            break

        cola_maxima = max(
            cola_maxima, 1+cola.qsize()
        )

        espera_maxima = max(
            espera_maxima, edad*1000
        )

        final = reconocedor.AcceptWaveform(audio)
        contador += 1

        if final or contador >= 2:

            contador = 0

            resultado = json.loads(
                reconocedor.Result() if final
                else reconocedor.PartialResult()
            )

            texto = resultado.get(
                "text" if final else "partial", ""
            ).strip()

            if saturado.is_set():
                print("ALERTA: SATURACION 8/8")
                break

            if time.monotonic()-marca > 0.20:
                print("ALERTA: RESULTADO VENCIDO")
                break

            if texto in paradas:
                print("PARADA RECONOCIDA:", texto)
                reconocedor.Reset()

            elif final and texto:
                if texto.startswith("york ") and texto in comandos:
                    print("ORDEN:", texto)
                else:
                    print("IGNORADO:", texto)

        if saturado.is_set():
            print("ALERTA: SATURACION 8/8")
            break

        if time.monotonic()-marca > 0.20:
            print("ALERTA: AUDIO VENCIDO")
            break

        maximo = max(
            maximo,
            (time.monotonic()-inicio)*1000
        )

        if time.monotonic()-informe >= 5:

            print(
                "RENDIMIENTO: proceso={:.1f} ms | "
                "espera={:.1f} ms | cola={}/8".format(
                    maximo, espera_maxima, cola_maxima
                )
            )

            maximo = 0
            espera_maxima = 0
            cola_maxima = 0
            informe = time.monotonic()

except KeyboardInterrupt:
    pass

finally:
    if microfono.poll() is None:
        microfono.terminate()

    microfono.wait()

    print("PRUEBA FINALIZADA")
