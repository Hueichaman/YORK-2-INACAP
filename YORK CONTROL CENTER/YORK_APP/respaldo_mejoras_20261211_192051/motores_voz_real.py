# -*- coding: utf-8 -*-

import os
import sys
import time
import signal
import subprocess
import threading
import queue

from controlador_esp32 import ControladorESP32
from controlador_velocidad import ControladorVelocidad
from controlador_lidar import ControladorLidar
from interprete_voz import interpretar


# =====================================
# CONFIGURACION
# =====================================

esp32 = ControladorESP32()
velocidad = ControladorVelocidad()
lidar = ControladorLidar()

DURACION = 0.5
INTERVALO = 0.05

proceso = None
mensajes = queue.Queue()

movimiento = None
fin_movimiento = 0
ultimo_envio = 0


# =====================================
# DETENER MOTORES
# =====================================

def detener():

    global movimiento

    movimiento = None

    respuesta = esp32.detener()

    print("ESP32:", respuesta)

    if respuesta != "OK STOP":
        raise RuntimeError("STOP no confirmado")


# =====================================
# COMPROBAR LIDAR
# =====================================

def seguridad():

    estado, distancia = lidar.consultar()

    if estado != "DESPEJADO":
        return False

    if distancia is None:
        return False

    return distancia > 0.39


# =====================================
# INICIAR MOVIMIENTO
# =====================================

def iniciar_movimiento(sentido):

    global movimiento
    global fin_movimiento
    global ultimo_envio

    detener()

    if not seguridad():

        print("MOVIMIENTO BLOQUEADO POR LIDAR")
        return

    pwm = velocidad.obtener_pwm()

    if pwm <= 0:
        print("VELOCIDAD EN CERO")
        return

    if esp32.enviar("ARM") != "OK ARM":

        detener()
        print("ERROR AL ARMAR MOTORES")
        return

    movimiento = sentido

    fin_movimiento = time.monotonic() + DURACION

    ultimo_envio = 0

    print("MOVIMIENTO AUTORIZADO")
    print("PWM:", pwm)


# =====================================
# ACTUALIZAR MOTORES
# =====================================

def actualizar_motores():

    global ultimo_envio

    if movimiento is None:
        return

    ahora = time.monotonic()

    if ahora >= fin_movimiento:

        detener()
        print("MOVIMIENTO FINALIZADO")
        return

    if not seguridad():

        detener()
        print("PARADA POR SEGURIDAD LIDAR")
        return

    if ahora - ultimo_envio < INTERVALO:
        return

    pwm = velocidad.obtener_pwm()

    if pwm == 0:
        detener()
        return

    motores = [pwm * sentido for sentido in movimiento]

    comando = "M,{},{},{},{}".format(*motores)

    respuesta = esp32.enviar(comando)

    if respuesta != "OK USB":

        detener()

        raise RuntimeError(
            "Error de comunicacion: " + str(respuesta)
        )

    ultimo_envio = ahora


# =====================================
# LEER RECONOCIMIENTO DE VOZ
# =====================================

def leer_voz():

    for linea in proceso.stdout:

        mensajes.put(linea.strip())

    mensajes.put(None)


# =====================================
# INTERPRETAR INSTRUCCIONES
# =====================================

def procesar_orden(texto):

    accion, objetivo = interpretar(texto)

    if accion == "DETENER":

        detener()

    elif accion == "AVANZAR":

        iniciar_movimiento((1, 1, 1, 1))

    elif accion == "RETROCEDER":

        iniciar_movimiento((-1, -1, -1, -1))

    elif accion == "AUMENTAR_VELOCIDAD":

        velocidad.aumentar()

    elif accion == "DISMINUIR_VELOCIDAD":

        velocidad.disminuir()

    elif accion == "VELOCIDAD_NORMAL":

        velocidad.normal()

    elif accion == "SALUDAR":

        detener()
        print(esp32.saludar())

    elif accion == "LADRAR":

        detener()
        print(esp32.ladrar())

    elif accion == "DESCANSAR":

        detener()

    elif accion == "GIRAR":

        if objetivo == -90:
            iniciar_movimiento((1, -1, -1, 1))

        elif objetivo == 90:
            iniciar_movimiento((-1, 1, 1, -1))

        else:
            detener()
            print("GIRO ANGULAR PENDIENTE DE CALIBRACION")

    print("VELOCIDAD:", velocidad.consultar(), "%")


# =====================================
# PROGRAMA PRINCIPAL
# =====================================

try:

    if not esp32.conectar():

        raise RuntimeError("ESP32 no conectada")

    print("ESP32 CONECTADA")

    # Limitar tiempos de espera serial
    esp32.conexion.timeout = 0.1
    esp32.conexion.write_timeout = 0.1

    detener()

    lidar.iniciar()

    print("INICIANDO LIDAR...")

    ruta = os.path.dirname(os.path.abspath(__file__))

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

    hilo = threading.Thread(
        target=leer_voz,
        daemon=True
    )

    hilo.start()

    print("--------------------------------")
    print("YORK - PRUEBA REAL DE MOTORES")
    print("PWM INICIAL: 15%")
    print("LIDAR ACTIVO COMO INTERBLOQUEO")
    print("--------------------------------")

    ultimo_estado = None

    while True:

        estado, distancia = lidar.consultar()

        if estado != ultimo_estado:

            print("LIDAR:", estado, distancia)

            ultimo_estado = estado

        if proceso.poll() is not None:

            detener()
            break

        try:

            linea = mensajes.get(timeout=0.02)

            if linea is None:

                detener()
                break

            print(linea)

            if linea.startswith("YORK escucho:"):

                texto = linea.split(":", 1)[1].strip()

                procesar_orden(texto)

        except queue.Empty:

            pass

        actualizar_motores()


except KeyboardInterrupt:

    print("PARADA MANUAL")


finally:

    try:

        esp32.cerrar()

    finally:

        try:

            lidar.detener()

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
