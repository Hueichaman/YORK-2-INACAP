# -*- coding: utf-8 -*-

import time
import subprocess
import sys
import select
import unicodedata

from controlador_esp32 import ControladorESP32

esp32 = ControladorESP32()

pwm = 15.0
duracion = 0.20
autorizado_hasta = 0
voz = None

movimientos = {
    "york avanza": (1, 1, 1, 1),
    "york retrocede": (-1, -1, -1, -1),
    "york derecha": (1, -1, -1, 1),
    "york izquierda": (-1, 1, 1, -1)
}

def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto)
    return "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    ).lower().strip()

def detener():

    respuesta = esp32.detener()
    print("ESP32:", respuesta)

    if respuesta != "OK STOP":
        raise RuntimeError("STOP no confirmado")

def mover(sentidos):

    detener()

    motores = [
        int(round(pwm)) * sentido
        for sentido in sentidos
    ]

    comando = "M,{},{},{},{}".format(*motores)

    try:

        if esp32.enviar("ARM") != "OK ARM":
            raise RuntimeError("Error ARM")

        print("ENVIANDO:", comando)

        respuesta = esp32.enviar(comando)
        print("ESP32:", respuesta)

        if respuesta != "OK USB":
            raise RuntimeError("Error de movimiento")

        time.sleep(duracion)

    finally:
        detener()

try:

    if not esp32.conectar():
        raise RuntimeError("ESP32 no conectada")

    esp32.conexion.timeout = 0.1
    esp32.conexion.write_timeout = 0.1

    detener()

    voz = subprocess.Popen(
        [sys.executable, "-u", "prueba_voz.py"],
        stdout=subprocess.PIPE
    )

    print("""
--------------------------------
 YORK - PRUEBA DE VOZ EN BANCO
--------------------------------
 PWM inicial: 15%
 PWM maximo: 25%
 Pulso: 0.20 segundos
 LIDAR: NO UTILIZADO EN BANCO
--------------------------------
 ENTER: Autorizar un movimiento
 CTRL+C: Finalizar
--------------------------------
""")

    buffer = b""

    import os

    while True:

        disponibles, _, _ = select.select(
            [sys.stdin, voz.stdout], [], [], 0.1
        )

        if voz.stdout in disponibles:

            datos = os.read(voz.stdout.fileno(), 4096)

            if not datos:
                break

            buffer += datos

            while b"\n" in buffer:

                linea, buffer = buffer.split(b"\n", 1)
                linea = linea.decode("utf-8", "replace")

                if not linea.startswith("YORK escucho:"):
                    continue

                orden = normalizar(
                    linea.split(":", 1)[1]
                )

                print("\nYORK escucho:", orden)

                if any(p in orden.split() for p in [
                    "para", "detente", "quieto", "stop"
                ]):

                    autorizado_hasta = 0
                    detener()

                elif orden == "york rapido":

                    pwm = min(25, pwm * 1.10)

                elif orden == "york lento":

                    pwm = max(0, pwm * 0.90)

                elif orden == "york normal":

                    pwm = 15.0

                elif orden == "york saluda":

                    autorizado_hasta = 0
                    detener()
                    esp32.saludar()

                elif orden == "york ladra":

                    autorizado_hasta = 0
                    detener()
                    esp32.ladrar()

                elif orden in movimientos:

                    if time.monotonic() < autorizado_hasta:

                        autorizado_hasta = 0
                        mover(movimientos[orden])

                    else:
                        print("MOVIMIENTO NO AUTORIZADO")
                        print("Presiona ENTER primero")

                print("VELOCIDAD: {:.2f}%".format(pwm))

        if sys.stdin in disponibles:

            entrada = sys.stdin.readline()

            if not entrada:
                break

            autorizado_hasta = time.monotonic() + 15

            print("UN MOVIMIENTO AUTORIZADO")
            print("Di una orden dentro de 15 segundos")

except KeyboardInterrupt:

    print("\nPARADA MANUAL")

finally:

    try:
        esp32.cerrar()
    finally:
        if voz is not None:
            voz.terminate()

    print("YORK DETENIDO")

