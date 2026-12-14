# -*- coding: utf-8 -*-

import os
import sys
import time
import math
import signal
import subprocess

from cerebro_york import CerebroYork
from controlador_lidar import ControladorLidar
from controlador_esp32 import ControladorESP32
from interprete_voz import interpretar
from movimiento_fisico import MovimientoFisico


RUTA = os.path.dirname(os.path.abspath(__file__))

RADIO_SEGURIDAD = 0.39

york = CerebroYork()
lidar = ControladorLidar()
esp32 = ControladorESP32()

movimiento = MovimientoFisico(esp32, lidar)

modo_banco = "--prueba-motores" in sys.argv

proceso_voz = None


def mostrar(texto):

    print("[YORK] " + str(texto), flush=True)


def seguridad():

    estado, distancia = lidar.consultar()

    permitido = (
        estado == "DESPEJADO"
        and distancia is not None
        and math.isfinite(distancia)
        and distancia > RADIO_SEGURIDAD
    )

    return permitido, estado, distancia


def procesar_orden(texto):

    accion, objetivo = interpretar(texto)

    mostrar("INSTRUCCION: " + texto)
    mostrar("ACCION: " + str(accion))

    if accion in ("DETENER", "DESCANSAR"):

        movimiento.autorizado = False

        mostrar(esp32.detener())
        york.recibir_orden("DETENER")
        return

    if accion == "SALUDAR":

        mostrar(esp32.saludar())
        return

    if accion == "LADRAR":

        mostrar(esp32.ladrar())
        return

    if accion in (
        "AVANZAR",
        "RETROCEDER",
        "GIRAR",
        "SEGUIR",
        "SEGUIR_USUARIO",
        "VENIR",
        "EXPLORAR",
        "CONTINUAR"
    ):

        permitido, estado, distancia = seguridad()

        mostrar("LIDAR: " + estado)
        mostrar("DISTANCIA: " + str(distancia))

        if not permitido:

            mostrar(esp32.detener())
            mostrar("MOVIMIENTO BLOQUEADO")
            return

        ordenes = {
            "AVANZAR": "AVANZAR",
            "RETROCEDER": "RETROCEDER"
        }

        orden_motor = ordenes.get(accion)

        if accion == "GIRAR":

            if objetivo == -90:
                orden_motor = "DERECHA"

            elif objetivo == 90:
                orden_motor = "IZQUIERDA"

        if orden_motor is None:

            mostrar("FUNCION PENDIENTE DE INTEGRACION")
            return

        if not modo_banco:

            mostrar("MOTORES DESHABILITADOS")
            return

        mostrar("MOVIMIENTO SOLICITADO: " + orden_motor)

        confirmacion = input(
            "Escribe SI para ejecutar un pulso de prueba: "
        )

        if confirmacion != "SI":
            mostrar("MOVIMIENTO CANCELADO")
            return

        if movimiento.autorizar():

            mostrar(movimiento.ejecutar(orden_motor))

        else:

            mostrar("AUTORIZACION RECHAZADA")

        return

    if accion in (
        "DESCANSAR",
        "DESPERTAR",
        "MAPEAR",
        "GUARDAR_MAPA"
    ):

        estado, objetivo = york.recibir_orden(
            accion,
            objetivo
        )

        mostrar("ESTADO: " + str(estado))


def iniciar_voz():

    entorno = os.environ.copy()

    biblioteca = os.path.join(
        RUTA,
        "librerias",
        "voz",
        "usr",
        "lib",
        "aarch64-linux-gnu"
    )

    anterior = entorno.get("LD_LIBRARY_PATH", "")

    entorno["LD_LIBRARY_PATH"] = biblioteca

    if anterior:

        entorno["LD_LIBRARY_PATH"] += ":" + anterior

    return subprocess.Popen(
        [
            sys.executable,
            "-u",
            os.path.join(RUTA, "prueba_voz.py")
        ],
        cwd=RUTA,
        env=entorno,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        universal_newlines=True,
        start_new_session=True
    )


def cerrar():

    mostrar("DETENIENDO YORK")

    try:

        esp32.cerrar()

    except Exception as error:

        mostrar(error)

    if proceso_voz is not None:

        try:

            os.killpg(
                proceso_voz.pid,
                signal.SIGINT
            )

            proceso_voz.wait(timeout=2)

        except subprocess.TimeoutExpired:

            os.killpg(
                proceso_voz.pid,
                signal.SIGKILL
            )

            proceso_voz.wait()

        except ProcessLookupError:

            pass

    lidar.detener()

    mostrar("YORK APAGADO")


def finalizar(signum, frame):

    raise KeyboardInterrupt


def main():

    global proceso_voz

    signal.signal(signal.SIGTERM, finalizar)

    try:

        mostrar("INICIANDO SISTEMA AUTONOMO")

        if not esp32.conectar():

            raise RuntimeError("ESP32 NO DISPONIBLE")

        esp32.conexion.timeout = 0.1
        esp32.conexion.write_timeout = 0.1

        mostrar("ESP32 CONECTADA")

        lidar.iniciar()

        mostrar("INICIANDO LIDAR")

        proceso_voz = iniciar_voz()

        mostrar("INICIANDO RECONOCIMIENTO DE VOZ")

        for linea in proceso_voz.stdout:

            texto = linea.strip()

            if "Escuchando instrucciones" in texto:

                mostrar("YORK LISTO")
                mostrar(esp32.saludar())

            elif texto.startswith("YORK escucho:"):

                orden = texto.split(":", 1)[1].strip()

                procesar_orden(orden)

            else:

                mostrar(texto)

    except KeyboardInterrupt:

        mostrar("CIERRE SOLICITADO")

    except Exception as error:

        mostrar("ERROR: " + str(error))

    finally:

        cerrar()


if __name__ == "__main__":

    main()
