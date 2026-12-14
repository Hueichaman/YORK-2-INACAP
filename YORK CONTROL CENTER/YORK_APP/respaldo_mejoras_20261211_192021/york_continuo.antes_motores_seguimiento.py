# -*- coding: utf-8 -*-

import os
import sys
import time
import signal
import subprocess
import threading
import math
import re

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


vision_lista = threading.Event()
seguimiento_activo = False

WATCHDOG_VISION = 0.50

datos_vision = None
inicio_seguimiento = 0.0

bloqueo_datos = threading.RLock()


def recibir_estado_vision(texto):

    global datos_vision

    with bloqueo_datos:

        if not seguimiento_activo:
            return

        if texto.startswith("[VISION] STOP") or texto.startswith("[VISION] ERROR"):

            datos_vision = None
            return

        resultado = re.fullmatch(
            r"\[VISION\] Persona: (.*?) \| ACCION: (.*?) \| TIEMPO: ([0-9.]+)",
            texto
        )

        if resultado is None:
            return

        persona, accion, tiempo = resultado.groups()

        tiempo = float(tiempo)

        ahora = time.monotonic()

        if not math.isfinite(tiempo):
            datos_vision = None
            return

        if tiempo < inicio_seguimiento:
            return

        if not 0 <= ahora - tiempo <= WATCHDOG_VISION:

            datos_vision = None
            return

        datos_vision = (persona, accion, tiempo)


def supervisor_seguimiento():

    anterior = None

    while not cerrando.wait(0.025):

        with bloqueo_datos:

            accion = "STOP"
            motivo = "SEGUIMIENTO INACTIVO"

            if seguimiento_activo:

                if not vision_lista.is_set():

                    motivo = "VISION NO DISPONIBLE"

                elif proceso_voz is None or proceso_voz.poll() is not None:

                    motivo = "VOZ NO DISPONIBLE"

                elif datos_vision is None:

                    motivo = "SIN DATOS DE VISION"

                else:

                    persona, orden, tiempo = datos_vision

                    edad = time.monotonic() - tiempo

                    if not 0 <= edad <= WATCHDOG_VISION:

                        motivo = "WATCHDOG VISION"

                    elif persona != "hueicha v2-1":

                        motivo = "PERSONA NO IDENTIFICADA"

                    elif orden not in (
                        "AVANZAR",
                        "GIRAR DERECHA",
                        "GIRAR IZQUIERDA"
                    ):

                        motivo = orden

                    else:

                        try:

                            seguro = motor.seguridad()

                        except Exception:

                            seguro = False

                        if not seguro:

                            motivo = "BLOQUEADO POR LIDAR"

                        else:

                            accion = orden
                            motivo = "AUTORIZADO"

            estado = (accion, motivo)

            if estado != anterior:

                print(
                    "[SUPERVISOR] {} | {}".format(
                        accion, motivo
                    ),
                    flush=True
                )

                anterior = estado


def leer_vision(proceso):

    reconocido = False

    try:

        for linea in proceso.stdout:

            texto = linea.strip()

            recibir_estado_vision(texto)

            if texto and not texto.startswith("[VISION] Persona:"):
                mostrar("[CAMARA] " + texto)

            if texto == "[VISION] SEGUIMIENTO LISTO":
                vision_lista.set()

            if not seguimiento_activo:
                reconocido = False
                continue

            if "[VISION] BUSCANDO PERSONA" in texto:
                reconocido = False

            if "[VISION] Persona: None" in texto:
                reconocido = False

            elif "[VISION] Persona: hueicha v2-1 |" in texto:

                if not reconocido:

                    reconocido = True

                    mostrar("PERSONA 1 IDENTIFICADA")

                    with motor.bloqueo_usb:

                        if seguimiento_activo and not habilitado:
                            mostrar(esp32.saludar())

    finally:

        vision_lista.clear()

        mostrar("PROCESO DE VISION FINALIZADO")


def precargar_vision():

    global proceso_vision

    vision_lista.clear()

    mostrar("PRECARGANDO INTELIGENCIA ARTIFICIAL")

    proceso_vision = subprocess.Popen(
        [
            sys.executable,
            "-u",
            os.path.join(
                RUTA,
                "reconocimiento_facial.py"
            ),
            "--precargar"
        ],
        cwd=RUTA,
        stdin=subprocess.PIPE,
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

    limite = time.monotonic() + 180

    while not vision_lista.wait(0.1):

        if proceso_vision.poll() is not None:

            raise RuntimeError("ERROR AL CARGAR VISION")

        if time.monotonic() > limite:

            raise RuntimeError("TIEMPO DE CARGA AGOTADO")

    mostrar("INTELIGENCIA ARTIFICIAL LISTA")


def enviar_vision(comando):

    with bloqueo_vision:

        if proceso_vision is None:
            return False

        if proceso_vision.poll() is not None:
            return False

        try:

            proceso_vision.stdin.write(comando + chr(10))
            proceso_vision.stdin.flush()

            return True

        except (OSError, ValueError):

            return False


def iniciar_seguimiento():

    global seguimiento_activo

    if habilitado:

        mostrar("SEGUIMIENTO SOLO EN SIMULACION")
        return

    if not vision_lista.is_set():

        mostrar("VISION NO DISPONIBLE")
        return

    if seguimiento_activo:

        mostrar("SEGUIMIENTO YA ACTIVO")
        return

    global inicio_seguimiento, datos_vision

    with bloqueo_datos:

        inicio_seguimiento = time.monotonic()
        datos_vision = None
        seguimiento_activo = True

        enviado = enviar_vision("ACTIVAR")

        if not enviado:
            seguimiento_activo = False

    if enviado:

        mostrar("SIGUIENDO A PERSONA 1")

    else:

        mostrar("ERROR DE COMUNICACION CON VISION")


def detener_seguimiento():

    global seguimiento_activo, datos_vision

    with bloqueo_datos:

        seguimiento_activo = False
        datos_vision = None

    enviar_vision("PAUSAR")

    mostrar("SEGUIMIENTO CANCELADO - IA PREPARADA")


def cerrar_vision():

    global proceso_vision

    if proceso_vision is None:
        return

    enviar_vision("SALIR")

    try:

        proceso_vision.wait(timeout=2)

    except subprocess.TimeoutExpired:

        try:
            os.killpg(
                proceso_vision.pid,
                signal.SIGKILL
            )
        except ProcessLookupError:
            pass

        proceso_vision.wait(timeout=2)

    proceso_vision = None

    vision_lista.clear()

    mostrar("VISION APAGADA")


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

    cerrar_vision()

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

        if not habilitado:

            precargar_vision()


        proceso_voz = iniciar_voz()

        vigilancia = threading.Thread(
            target=vigilar_voz,
            daemon=True
        )

        vigilancia.start()

        supervisor = threading.Thread(
            target=supervisor_seguimiento,
            daemon=True
        )

        supervisor.start()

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
