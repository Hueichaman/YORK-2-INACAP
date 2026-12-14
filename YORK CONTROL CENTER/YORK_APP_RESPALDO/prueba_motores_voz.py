# -*- coding: utf-8 -*-

import os
import sys
import subprocess
import signal

from controlador_esp32 import ControladorESP32
from controlador_velocidad import ControladorVelocidad
from interprete_voz import interpretar


esp32 = ControladorESP32()
velocidad = ControladorVelocidad()

proceso = None


def mostrar_velocidad():

    print("--------------------------------")
    print("VELOCIDAD CONFIGURADA:", velocidad.consultar(), "%")
    print("PWM ENVIABLE:", velocidad.obtener_pwm())
    print("--------------------------------")


try:

    if not esp32.conectar():

        raise RuntimeError("ESP32 no conectada")

    print("ESP32 CONECTADA")
    print("YORK - CONTROL POR VOZ")
    print("MODO SIMULACION DE MOVIMIENTO")

    mostrar_velocidad()

    ruta = os.path.dirname(
        os.path.abspath(__file__)
    )

    entorno = os.environ.copy()

    entorno["LD_LIBRARY_PATH"] = (
        os.path.join(
            ruta,
            "librerias/voz/usr/lib/aarch64-linux-gnu"
        )
        + ":" +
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

        if not linea.startswith("YORK escucho:"):
            continue

        texto = linea.split(":", 1)[1].strip()

        accion, objetivo = interpretar(texto)

        # =====================================
        # DETENER
        # =====================================

        if accion == "DETENER":

            print("ESP32:", esp32.detener())

        # =====================================
        # CONTROL DE VELOCIDAD
        # =====================================

        elif accion == "AUMENTAR_VELOCIDAD":

            velocidad.aumentar()
            mostrar_velocidad()

        elif accion == "DISMINUIR_VELOCIDAD":

            velocidad.disminuir()
            mostrar_velocidad()

        elif accion == "VELOCIDAD_NORMAL":

            velocidad.normal()
            mostrar_velocidad()

        elif accion == "CONSULTAR_VELOCIDAD":

            mostrar_velocidad()

        # =====================================
        # AVANCE
        # =====================================

        elif accion == "AVANZAR":

            pwm = velocidad.obtener_pwm()

            comando = "M,{},{},{},{}".format(
                pwm, pwm, pwm, pwm
            )

            print("AVANCE SIMULADO:", comando)

        # =====================================
        # RETROCESO
        # =====================================

        elif accion == "RETROCEDER":

            pwm = -velocidad.obtener_pwm()

            comando = "M,{},{},{},{}".format(
                pwm, pwm, pwm, pwm
            )

            print("RETROCESO SIMULADO:", comando)

        # =====================================
        # GIROS
        # =====================================

        elif accion == "GIRAR":

            print("GIRO SOLICITADO:", objetivo)
            print("PWM:", velocidad.obtener_pwm())
            print("Pendiente calibrar motores")

        # =====================================
        # BUZZER
        # =====================================

        elif accion == "SALUDAR":

            print("ESP32:", esp32.saludar())

        elif accion == "LADRAR":

            print("ESP32:", esp32.ladrar())


except KeyboardInterrupt:

    print("Deteniendo YORK...")


finally:

    try:

        esp32.cerrar()

    finally:

        if proceso is not None:

            try:

                os.killpg(
                    proceso.pid,
                    signal.SIGINT
                )

                proceso.wait(timeout=2)

            except subprocess.TimeoutExpired:

                os.killpg(
                    proceso.pid,
                    signal.SIGKILL
                )

                proceso.wait()

            except ProcessLookupError:

                pass

    print("YORK DETENIDO")
