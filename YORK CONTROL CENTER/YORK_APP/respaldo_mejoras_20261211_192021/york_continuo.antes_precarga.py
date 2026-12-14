# -*- coding: utf-8 -*-

import os
import sys
import time
import signal
import subprocess
import threading

from controlador_lidar import ControladorLidar
from controlador_esp32 import ControladorESP32
from movimiento_continuo import MovimientoContinuo
from interprete_voz import interpretar
from controlador_angular import ControladorAngular


RUTA = os.path.dirname(os.path.abspath(__file__))

esp32 = ControladorESP32()
lidar = ControladorLidar()

angular = ControladorAngular()

motor = MovimientoContinuo(
    esp32,
    lidar,
    angular
)

proceso_voz = None
proceso_vision = None
bloqueo_vision = threading.RLock()
habilitado = False
descansando = False
cerrando = threading.Event()


def mostrar(texto):

    print("[YORK] " + str(texto), flush=True)


def leer_vision(proceso):

    try:

        for linea in proceso.stdout:

            with bloqueo_vision:

                if proceso is not proceso_vision:
                    return

                texto = linea.strip()

                if texto:
                    mostrar("[CAMARA] " + texto)

    finally:

        with bloqueo_vision:

            if proceso is proceso_vision:
                mostrar("VISION FINALIZADA")


def iniciar_seguimiento():

    global proceso_vision

    with bloqueo_vision:

        if cerrando.is_set():
            return

        if habilitado:

            mostrar("SEGUIMIENTO SOLO EN MODO SIMULADO")
            return

        if proceso_vision is not None:

            if proceso_vision.poll() is None:

                mostrar("SEGUIMIENTO YA ACTIVO")
                return

        mostrar("BUSCANDO A HUEICHA")

        proceso_vision = subprocess.Popen(
            [
                sys.executable,
                "-u",
                os.path.join(
                    RUTA,
                    "reconocimiento_facial.py"
                )
            ],
            cwd=RUTA,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            start_new_session=True
        )

        hilo = threading.Thread(
            target=leer_vision,
            args=(proceso_vision,),
            daemon=True
        )

        hilo.start()


def detener_seguimiento():

    global proceso_vision

    with bloqueo_vision:

        proceso = proceso_vision
        proceso_vision = None

        if proceso is None:
            return

        if proceso.poll() is None:

            try:

                os.killpg(proceso.pid, signal.SIGINT)

                proceso.wait(timeout=1)

            except subprocess.TimeoutExpired:

                try:
                    os.killpg(proceso.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

                proceso.wait()

            except ProcessLookupError:

                pass

        mostrar("SEGUIMIENTO CANCELADO")


def procesar_orden(texto):

    global descansando

    accion, objetivo = interpretar(texto)

    mostrar("INSTRUCCION: " + texto)

    if accion == "DETENER":

        motor.detener()
        detener_seguimiento()
        return

    if accion == "DESCANSAR":

        motor.detener()
        detener_seguimiento()
        descansando = True

        mostrar("DESCANSANDO")
        return

    if accion == "DESPERTAR":

        descansando = False

        mostrar("ESPERANDO INSTRUCCIONES")
        return

    if descansando:

        mostrar("YORK ESTA DESCANSANDO")
        return

    if accion in ("SEGUIR", "SEGUIR_USUARIO"):

        motor.detener()

        iniciar_seguimiento()
        return

    if accion in (
        "AVANZAR", "RETROCEDER", "GIRAR",
        "SALUDAR", "LADRAR"
    ):

        detener_seguimiento()

    if accion == "SALUDAR":

        motor.detener()

        with motor.bloqueo_usb:
            mostrar(esp32.saludar())

        return

    if accion == "LADRAR":

        motor.detener()

        with motor.bloqueo_usb:
            mostrar(esp32.ladrar())

        return

    orden = None

    if accion == "AVANZAR":

        orden = "AVANZAR"

    elif accion == "RETROCEDER":

        orden = "RETROCEDER"

    elif accion == "GIRAR":

        orden = "GIRAR"

        if objetivo == 180:
            objetivo = -180

        mostrar(
            "GIRO SOLICITADO: {} grados".format(objetivo)
        )

    if orden is not None:

        if not habilitado:

            mostrar("MOTORES DESHABILITADOS")
            return

        mostrar(motor.iniciar(orden, objetivo))

    else:

        mostrar("FUNCION NO DISPONIBLE")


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


def vigilar_voz():

    while not cerrando.wait(0.05):

        if proceso_voz.poll() is not None:

            motor.detener()

            detener_seguimiento()

            mostrar("RECONOCIMIENTO DE VOZ DESCONECTADO")

            return


def cerrar():

    cerrando.set()

    mostrar("DETENIENDO YORK")

    detener_seguimiento()

    try:

        if esp32.conexion is not None:

            motor.cerrar()

    finally:

        try:

            esp32.cerrar()

        finally:

            try:

                if proceso_voz is not None:

                    os.killpg(
                        proceso_voz.pid,
                        signal.SIGINT
                    )

                    try:

                        proceso_voz.wait(timeout=2)

                    except subprocess.TimeoutExpired:

                        os.killpg(
                            proceso_voz.pid,
                            signal.SIGKILL
                        )

                        proceso_voz.wait()

            except ProcessLookupError:

                pass

            finally:

                try:
                    angular.detener()

                finally:
                    lidar.detener()

    mostrar("YORK APAGADO")


def finalizar(signum, frame):

    raise KeyboardInterrupt


def main():

    global proceso_voz, habilitado

    signal.signal(signal.SIGTERM, finalizar)

    try:

        if "--prueba-motores" in sys.argv:

            permiso = input(
                "Ruedas levantadas. Escribe SI para habilitar: "
            )

            if permiso != "SI":
                return

            habilitado = True

        mostrar("INICIANDO YORK CONTINUO")

        if not esp32.conectar():

            raise RuntimeError("ESP32 NO DISPONIBLE")

        esp32.conexion.timeout = 0.1
        esp32.conexion.write_timeout = 0.1

        mostrar("ESP32 CONECTADA")

        lidar.iniciar()

        mostrar("INICIANDO LIDAR Y HECTOR SLAM")

        angular.iniciar()

        mostrar("ESPERANDO ORIENTACION")

        limite = time.monotonic() + 20

        while angular.consultar() is None:

            if time.monotonic() > limite:
                raise RuntimeError("SLAM SIN ORIENTACION")

            time.sleep(0.1)

        mostrar("CONTROL ANGULAR LISTO")

        proceso_voz = iniciar_voz()

        vigilancia = threading.Thread(
            target=vigilar_voz,
            daemon=True
        )

        vigilancia.start()

        for linea in proceso_voz.stdout:

            texto = linea.strip()

            if "Escuchando instrucciones" in texto:

                mostrar("YORK LISTO")

                with motor.bloqueo_usb:
                    mostrar(esp32.saludar())

            elif texto.startswith("YORK escucho:"):

                orden = texto.split(":", 1)[1].strip()

                procesar_orden(orden)

    except KeyboardInterrupt:

        mostrar("CIERRE SOLICITADO")

    except Exception as error:

        mostrar("ERROR: " + str(error))

    finally:

        cerrar()


if __name__ == "__main__":

    main()
