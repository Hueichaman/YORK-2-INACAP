# -*- coding: utf-8 -*-

import os
import sys
import subprocess
import signal

from controlador_esp32 import ControladorESP32
from interprete_voz import interpretar


esp32 = ControladorESP32()
proceso = None

try:

    if not esp32.conectar():

        print("ERROR: ESP32 no conectada")

    else:

        print("ESP32 CONECTADA")
        print("MOTORES DESHABILITADOS")
        print("Iniciando reconocimiento de voz...")

        ruta = os.path.dirname(
            os.path.abspath(__file__)
        )

        entorno = os.environ.copy()

        biblioteca = os.path.join(
            ruta,
            "librerias/voz/usr/lib/aarch64-linux-gnu"
        )

        entorno["LD_LIBRARY_PATH"] = (
            biblioteca + ":" +
            entorno.get("LD_LIBRARY_PATH", "")
        )

        proceso = subprocess.Popen(
            [sys.executable, "-u", "prueba_voz.py"],
            cwd=ruta,
            env=entorno,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            start_new_session=True
        )

        for linea in proceso.stdout:

            linea = linea.strip()

            print(linea)

            if linea.startswith("YORK escucho:"):

                texto = linea.split(":", 1)[1].strip()

                accion, objetivo = interpretar(texto)

                if accion == "SALUDAR":

                    print("ESP32:", esp32.saludar())

                elif accion == "LADRAR":

                    print("ESP32:", esp32.ladrar())

                elif accion == "DETENER":

                    print("ESP32:", esp32.detener())


except KeyboardInterrupt:

    print("Deteniendo YORK...")


finally:

    try:
        esp32.cerrar()

    finally:

        if proceso is not None:

            try:
                os.killpg(proceso.pid, signal.SIGINT)
                proceso.wait(timeout=2)

            except subprocess.TimeoutExpired:
                os.killpg(proceso.pid, signal.SIGKILL)
                proceso.wait()

            except ProcessLookupError:
                pass

    print("YORK DETENIDO")
