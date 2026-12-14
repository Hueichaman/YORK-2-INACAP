# -*- coding: utf-8 -*-

import os
import json
import re
import time
import subprocess
import threading
import queue

from vosk import Model
from vosk import KaldiRecognizer
from vosk import SetLogLevel

from interprete_voz import interpretar
from vocabulario_york import obtener_vocabulario
from cerebro_york import CerebroYork


# =====================================
# CONFIGURACION
# =====================================

SetLogLevel(-1)

FRECUENCIA = 16000
BLOQUE_AUDIO = 1600

TIEMPO_ESTABILIDAD = 0.4
TIEMPO_DUPLICADO = 3.0

# Limitar acumulacion de audio
cola_audio = queue.Queue(maxsize=4)

audio_perdido = threading.Event()

ruta = os.path.dirname(os.path.abspath(__file__))

modelo = Model(
    os.path.join(
        ruta,
        "modelos",
        "vosk-model-small-es-0.42"
    )
)

def gramatica_local():
    return obtener_vocabulario(
        lambda palabra: modelo.vosk_model_find_word(palabra) >= 0
    )


reconocedor = KaldiRecognizer(
    modelo,
    FRECUENCIA,
    gramatica_local()
)

york = CerebroYork()

candidato = None
tiempo_candidato = 0

ultima_orden = None
tiempo_ultima_orden = 0


# =====================================
# MICROFONO
# =====================================

microfono = subprocess.Popen(
    [
        "arecord",
        "-D", "plughw:C920,0",
        "-f", "S16_LE",
        "-r", "16000",
        "-c", "1",
        "--buffer-time=200000",
        "--period-time=50000",
        "-t", "raw",
        "-q"
    ],
    stdout=subprocess.PIPE
)


# =====================================
# CAPTURA INDEPENDIENTE DE AUDIO
# =====================================

def capturar_audio():

    while True:

        audio = microfono.stdout.read(
            BLOQUE_AUDIO
        )

        if not audio:
            break

        try:

            cola_audio.put_nowait(audio)

        except queue.Full:

            # Descartar audio acumulado
            # para evitar procesar ordenes antiguas

            audio_perdido.set()

            while True:

                try:
                    cola_audio.get_nowait()

                except queue.Empty:
                    break


hilo_audio = threading.Thread(
    target=capturar_audio,
    daemon=True
)

hilo_audio.start()


# =====================================
# PROCESAR INSTRUCCION
# =====================================

def interpretar_seguro(texto):

    palabras = re.findall(r"[a-z]+", texto.lower())

    parada = ("para", "alto", "quieto", "detente", "stop")

    if any(p in parada for p in palabras):

        return "DETENER", None

    return interpretar(texto)


def procesar_instruccion(texto, origen):

    global ultima_orden
    global tiempo_ultima_orden

    accion, objetivo = interpretar_seguro(texto)

    if accion in (
        None,
        "DESCONOCIDO",
        "OBJETIVO_NO_CONFIRMADO"
    ):
        return False

    orden = (accion, objetivo)

    ahora = time.monotonic()

    # Evitar instrucciones duplicadas
    # La parada siempre tiene prioridad

    if accion != "DETENER":

        if orden == ultima_orden:

            if ahora - tiempo_ultima_orden < TIEMPO_DUPLICADO:
                return False

    ultima_orden = orden
    tiempo_ultima_orden = ahora

    estado, objetivo_actual = york.recibir_orden(
        accion,
        objetivo
    )

    if accion == "DETENER":
        print("YORK escucho: york para", flush=True)
        palabras = set(re.findall(r"[a-z]+", texto.lower()))
        print("DIAGNOSTICO PARADA: {} | {}".format(
            origen, ", ".join(sorted(palabras.intersection(
                ("york", "para", "alto", "quieto", "detente", "stop")
            ))) or "OTRA FRASE DE PARADA"
        ), flush=True)
    else:
        print("YORK escucho: " + texto)
    print("ORIGEN: " + origen)
    print("ACCION: " + accion)
    print("ESTADO: " + estado)

    if objetivo_actual is None:
        objetivo_actual = "Ninguno"

    print(
        "OBJETIVO: {}".format(
            objetivo_actual
        )
    )

    print("------------------------")

    return True


# =====================================
# REINICIAR RECONOCIMIENTO
# =====================================

def reiniciar_reconocimiento():

    global reconocedor
    global candidato
    global tiempo_candidato

    if hasattr(reconocedor, "Reset"):

        reconocedor.Reset()

    else:

        reconocedor = KaldiRecognizer(
            modelo,
            FRECUENCIA,
            gramatica_local()
        )

    candidato = None
    tiempo_candidato = 0


# =====================================
# INICIO DEL SISTEMA
# =====================================

print("--------------------------------")
print("YORK - CEREBRO CENTRAL V6")
print("--------------------------------")
print("Escuchando instrucciones...")
print("Filtro de estabilidad activo")
print("Filtro de duplicados activo")
print("Resultados parciales activos")
print("Vocabulario especializado activo")
print("ESTADO: ESPERANDO")
print("Motores desactivados - Simulacion")
print("--------------------------------")


# =====================================
# RECONOCIMIENTO CONTINUO
# =====================================

try:

    while True:

        if audio_perdido.is_set():

            print("YORK escucho: york para", flush=True)
            print("DIAGNOSTICO PARADA: SATURACION DE AUDIO", flush=True)

            audio_perdido.clear()

            reiniciar_reconocimiento()

            print("AVISO: Audio saturado, reiniciando escucha")

        try:

            audio = cola_audio.get(timeout=1)

        except queue.Empty:

            if microfono.poll() is not None:
                break

            continue

        # =================================
        # RESULTADO FINAL
        # =================================

        if reconocedor.AcceptWaveform(audio):

            resultado = json.loads(
                reconocedor.Result()
            )

            texto = resultado.get(
                "text", ""
            ).strip()

            if texto:

                procesar_instruccion(
                    texto,
                    "RESULTADO FINAL"
                )

            candidato = None
            tiempo_candidato = 0

        # =================================
        # RESULTADO PARCIAL
        # =================================

        else:

            resultado = json.loads(
                reconocedor.PartialResult()
            )

            texto = resultado.get(
                "partial", ""
            ).strip()

            accion, objetivo = interpretar_seguro(texto)

            if accion in (
                None,
                "DESCONOCIDO",
                "OBJETIVO_NO_CONFIRMADO"
            ):

                candidato = None
                tiempo_candidato = 0

                continue

            orden = (accion, objetivo)

            ahora = time.monotonic()

            # Parada prioritaria

            if accion == "DETENER":

                procesar_instruccion(
                    texto,
                    "PARADA PRIORITARIA"
                )

                reiniciar_reconocimiento()

                continue

            # Un resultado parcial puede contener solo el prefijo de un
            # giro compuesto o de un nombre registrado.
            if accion in ("GIRAR", "SEGUIR", "SEGUIR_USUARIO"):

                candidato = None
                tiempo_candidato = 0

                continue

            # Comprobar estabilidad

            if orden != candidato:

                candidato = orden
                tiempo_candidato = ahora

                continue

            tiempo_estable = (
                ahora - tiempo_candidato
            )

            if tiempo_estable >= TIEMPO_ESTABILIDAD:

                procesar_instruccion(
                    texto,
                    "PARCIAL ESTABLE"
                )

                reiniciar_reconocimiento()


except KeyboardInterrupt:

    pass


finally:

    york.recibir_orden("DETENER")

    if microfono.poll() is None:
        microfono.terminate()

    microfono.wait()

    print("ESTADO: DETENIDO")
