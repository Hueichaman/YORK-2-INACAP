# -*- coding: utf-8 -*-

import json
import time
import queue
import threading
import subprocess

from collections import deque
from vosk import Model, KaldiRecognizer, SetLogLevel
from vocabulario_york import obtener_vocabulario

SetLogLevel(-1)

modelo = Model("modelos/vosk-model-small-es-0.42")

pasivo = KaldiRecognizer(
    modelo, 16000,
    json.dumps(["york", "detente", "[unk]"])
)

# Vocabulario para instrucciones despues de activar YORK.
comandos = json.loads(
    obtener_vocabulario(
        lambda p: modelo.vosk_model_find_word(p) >= 0
    )
)

frases = ["detente", "[unk]"]

for comando in comandos:
    if comando.startswith("york "):
        frases.append(comando[5:])
        frases.append(comando)

frases = [
    frase for frase in dict.fromkeys(frases)
    if frase == "[unk]" or all(
        modelo.vosk_model_find_word(palabra) >= 0
        for palabra in frase.split()
    )
]

activo = KaldiRecognizer(
    modelo, 16000,
    json.dumps(frases, ensure_ascii=False)
)

print("VOCABULARIO ACTIVO:", frases)

cola = queue.Queue(maxsize=8)
saturado = threading.Event()
terminado = threading.Event()

# Conservar 1.5 segundos de audio reciente.
memoria = deque(maxlen=60)

microfono = subprocess.Popen(
    [
        "arecord", "-D", "plughw:C920,0",
        "-f", "S16_LE", "-r", "16000",
        "-c", "1", "--buffer-time=200000",
        "--period-time=25000",
        "--fatal-errors", "-t", "raw", "-q"
    ],
    stdout=subprocess.PIPE,
    bufsize=0
)

def capturar():
    try:
        while True:
            bloque = bytearray()

            while len(bloque) < 800:
                datos = microfono.stdout.read(800-len(bloque))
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

threading.Thread(target=capturar, daemon=True).start()

escuchando = False
limite = 0
maximo = 0
informe = time.monotonic()

print("YORK: ESCUCHA PASIVA")

try:
    while True:

        if saturado.is_set():
            print("ALERTA: SATURACION DE AUDIO")
            break

        try:
            marca, audio = cola.get(timeout=0.2)
        except queue.Empty:
            if terminado.is_set():
                break
            continue

        if time.monotonic() - marca > 0.20:
            print("ALERTA: AUDIO RETRASADO")
            break

        inicio = time.monotonic()

        if not escuchando:

            memoria.append(audio)

            final = pasivo.AcceptWaveform(audio)

            resultado = json.loads(
                pasivo.Result() if final
                else pasivo.PartialResult()
            )

            texto = resultado.get(
                "text" if final else "partial", ""
            ).strip()

            if texto == "detente":
                print("PARADA RECONOCIDA")
                pasivo.Reset()
                memoria.clear()

            elif final and texto == "york":

                inicio_cambio = time.monotonic()

                activo.Reset()
                memoria.clear()
                escuchando = True
                limite = time.monotonic() + 8

                print("YORK: ESCUCHA ACTIVA")

                print(
                    "TRANSICION: {:.1f} ms | cola={}/8".format(
                        (time.monotonic()-inicio_cambio)*1000,
                        cola.qsize()
                    )
                )

        else:

            if activo.AcceptWaveform(audio):

                texto = json.loads(
                    activo.Result()
                ).get("text", "")

                print("VOZ DETECTADA:", repr(texto))

                if texto in frases and texto != "[unk]":
                    print("ORDEN:", texto)

                    escuchando = False
                    pasivo.Reset()
                    print("YORK: ESCUCHA PASIVA")

            if escuchando and time.monotonic() >= limite:
                print("SIN INSTRUCCION")
                escuchando = False
                activo.Reset()
                pasivo.Reset()
                print("YORK: ESCUCHA PASIVA")

        maximo = max(
            maximo,
            (time.monotonic()-inicio)*1000
        )

        if time.monotonic()-informe >= 5:
            print(
                "RENDIMIENTO: max={:.1f} ms | cola={}/8".format(
                    maximo, cola.qsize()
                )
            )
            informe = time.monotonic()
            maximo = 0

except KeyboardInterrupt:
    pass

finally:
    if microfono.poll() is None:
        microfono.terminate()
    microfono.wait()
    print("PRUEBA FINALIZADA")
