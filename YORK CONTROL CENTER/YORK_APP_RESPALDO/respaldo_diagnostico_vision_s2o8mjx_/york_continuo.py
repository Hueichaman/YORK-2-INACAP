# -*- coding: utf-8 -*-

import os
import sys
import time
import signal
import subprocess
import threading
import math
import re
import json

from usuarios_york import buscar_usuario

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
identidad_objetivo = None
identidad_confirmada = False
identidad_perdida = False

WATCHDOG_VISION = 0.50
vision_activada = False

MODO_AUTONOMO = "--autonomo" in sys.argv

PRUEBA_SEGUIMIENTO = (
    "--prueba-seguimiento" in sys.argv
    or MODO_AUTONOMO
)

seguimiento_en_reposo = threading.Event()
seguimiento_en_reposo.set()

PWM_SEGUIMIENTO = 15
LIMITE_PRUEBA = 10.0

datos_vision = None
inicio_seguimiento = 0.0

bloqueo_datos = threading.RLock()


def recibir_estado_vision(texto):

    global datos_vision, vision_activada
    global identidad_objetivo, identidad_confirmada, identidad_perdida

    with bloqueo_datos:

        if not seguimiento_activo:

            vision_activada = False
            return

        if texto == "[VISION] BUSCANDO OBJETIVO":

            vision_activada = True
            datos_vision = None
            return

        if texto.startswith("[VISION] ERROR"):
            datos_vision = None
            identidad_perdida = True
            return

        if not vision_activada:
            return

        if texto.startswith("[VISION] STOP"):
            datos_vision = None
            identidad_perdida = identidad_confirmada
            return

        resultado = re.fullmatch(
            r"\[VISION\] Persona: (.*?) \| ACCION: (.*?) \| TIEMPO: ([0-9.]+)",
            texto
        )

        if resultado is None:
            return

        persona, accion, tiempo = resultado.groups()

        try:
            tiempo = float(tiempo)
        except ValueError:
            datos_vision = None
            identidad_perdida = identidad_confirmada
            return
        ahora = time.monotonic()

        if not math.isfinite(tiempo):
            datos_vision = None
            return

        if tiempo < inicio_seguimiento:
            return

        if not 0 <= ahora - tiempo <= WATCHDOG_VISION:
            datos_vision = None
            identidad_perdida = identidad_confirmada
            return

        if (
            identidad_confirmada and datos_vision is not None
            and ahora - datos_vision[2] > WATCHDOG_VISION
        ):
            identidad_perdida = True

        try:
            persona = json.loads(persona)
        except ValueError:
            persona = None

        if not isinstance(persona, str):
            persona = None

        if not identidad_confirmada and persona is not None:
            if identidad_objetivo is None and buscar_usuario(persona) == persona:
                identidad_objetivo = persona
            identidad_confirmada = persona == identidad_objetivo

        if identidad_confirmada and persona != identidad_objetivo:
            identidad_perdida = True

        datos_vision = (persona, accion, tiempo)


hilo_supervisor = None


def supervisor_seguimiento():

    if not PRUEBA_SEGUIMIENTO:

        supervisor_simulado()
        return

    supervisor_motorizado()


def supervisor_motorizado():

    global seguimiento_activo, datos_vision

    v = PWM_SEGUIMIENTO

    movimientos = {
        "AVANZAR": (v, v, v, v),
        "GIRAR DERECHA": (v, -v, -v, v),
        "GIRAR IZQUIERDA": (-v, v, v, -v)
    }

    armado = False
    anterior = None
    esperar_imagen = 0.0
    persona_detectada = False
    ultima_orden = None
    ultima_renovacion = 0
    inicio = None

    def evaluar():

        if cerrando.is_set():
            return "STOP", "CIERRE"

        if not seguimiento_activo:
            return "STOP", "INACTIVO"

        if motor.fallo:
            return "STOP", "FALLO MOTOR"

        if not vision_lista.is_set():
            return "STOP", "VISION DESCONECTADA"

        if proceso_voz is None or proceso_voz.poll() is not None:
            return "STOP", "VOZ DESCONECTADA"

        if identidad_perdida:
            return "STOP", "PERSONA NO IDENTIFICADA"

        if datos_vision is None:
            return "STOP", "SIN DATOS"

        persona, orden, tiempo = datos_vision

        edad = time.monotonic() - tiempo

        if not 0 <= edad <= WATCHDOG_VISION:
            return "STOP", "WATCHDOG VISION"

        if tiempo <= esperar_imagen:

            return "STOP", "ESPERANDO NUEVA IMAGEN"

        if (identidad_objetivo is None or persona != identidad_objetivo):
            return "STOP", "PERSONA NO IDENTIFICADA"

        if not motor.seguridad():
            return "STOP", "BLOQUEADO POR LIDAR"

        if orden not in movimientos:
            return "STOP", orden

        return orden, "AUTORIZADO"

    try:

        while not cerrando.wait(0.025):

            with bloqueo_datos:

                accion, motivo = evaluar()

                ahora = time.monotonic()

                if inicio is not None:

                    if ahora - inicio >= LIMITE_PRUEBA:

                        accion = "STOP"
                        motivo = "LIMITE DE PRUEBA"

                with motor.bloqueo_usb:

                    identificada = (
                        seguimiento_activo
                        and vision_lista.is_set()
                        and datos_vision is not None
                        and not identidad_perdida
                        and identidad_objetivo is not None
                        and datos_vision[0] == identidad_objetivo
                        and 0 <= time.monotonic() - datos_vision[2]
                        <= WATCHDOG_VISION
                    )

                    sonido = None

                    if identificada and not persona_detectada:

                        persona_detectada = True
                        sonido = "IDENTIFICADA"

                    elif not seguimiento_activo:

                        persona_detectada = False
                        esperar_imagen = 0.0

                    elif (
                        persona_detectada
                        and identidad_perdida
                    ):

                        persona_detectada = False
                        sonido = "PERDIDA"

                    if sonido is not None:

                        if motor.enviar("STOP") != "OK STOP":
                            raise RuntimeError("ERROR STOP")

                        armado = False
                        ultima_orden = None
                        ultima_renovacion = 0

                        if sonido == "IDENTIFICADA":

                            mostrar("PERSONA IDENTIFICADA: " + identidad_objetivo)
                            mostrar(esp32.saludar())

                        else:

                            mostrar("PERSONA PERDIDA DE VISTA")
                            mostrar(esp32.ladrar())

                        esperar_imagen = time.monotonic()

                        accion = "STOP"

                        if sonido == "IDENTIFICADA":

                            motivo = "ESPERANDO NUEVA IMAGEN"

                        else:

                            motivo = "PERSONA NO IDENTIFICADA"

                    if accion in movimientos:

                        if armado and accion != ultima_orden:

                            if motor.enviar("STOP") != "OK STOP":
                                raise RuntimeError("ERROR STOP")

                            armado = False

                        if evaluar()[0] != accion:

                            accion = "STOP"
                            motivo = "SEGURIDAD"

                        elif not armado:

                            if motor.enviar("ARM") != "OK ARM":
                                raise RuntimeError("ERROR ARM")

                            armado = True
                            ultima_renovacion = 0

                    if accion in movimientos:

                        if evaluar()[0] != accion:

                            accion = "STOP"
                            motivo = "SEGURIDAD"

                        elif time.monotonic() - ultima_renovacion >= 0.10:

                            if inicio is None:
                                inicio = time.monotonic()

                            comando = "M,{},{},{},{}".format(
                                *movimientos[accion]
                            )

                            respuesta = motor.enviar(comando)

                            if respuesta != "OK USB":
                                raise RuntimeError("ERROR ESP32")

                            if accion != ultima_orden:

                                mostrar(
                                    comando + " -> " + respuesta
                                )

                            ultima_orden = accion
                            ultima_renovacion = time.monotonic()

                    if accion == "STOP":

                        if armado:

                            motor.detener()
                            armado = False

                        ultima_orden = None

                        cancelar = motivo in (
                            "WATCHDOG VISION",
                            "VISION DESCONECTADA",
                            "VOZ DESCONECTADA",
                            "BLOQUEADO POR LIDAR",
                            "LIMITE DE PRUEBA",
                            "FALLO MOTOR",
                            "SEGURIDAD"
                        )

                        if inicio is not None:

                            if motivo in (
                                "SIN DATOS",
                                "PERSONA NO IDENTIFICADA",
                                "STOP"
                            ):
                                cancelar = True

                        if seguimiento_activo and (cancelar or identidad_perdida):

                            seguimiento_activo = False
                            datos_vision = None

                            enviar_vision("PAUSAR")

                            mostrar(
                                "PRUEBA CANCELADA: " + motivo
                            )

                        if not seguimiento_activo:
                            inicio = None

                if not seguimiento_activo and not armado:

                    seguimiento_en_reposo.set()

                estado = (accion, motivo)

                if estado != anterior:

                    print(
                        "[SUPERVISOR FISICO] {} | {}".format(
                            accion, motivo
                        ),
                        flush=True
                    )

                    anterior = estado

    except Exception as error:

        motor.fallo = True

        with bloqueo_datos:

            seguimiento_activo = False
            datos_vision = None

        mostrar("ERROR SUPERVISOR: " + str(error))

    finally:

        motor.detener()

        mostrar("SUPERVISOR MOTORIZADO DETENIDO")


def supervisor_simulado():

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

                elif identidad_perdida:

                    motivo = "PERSONA NO IDENTIFICADA"
                    detener_seguimiento()

                elif datos_vision is None:

                    motivo = "SIN DATOS DE VISION"

                else:

                    persona, orden, tiempo = datos_vision

                    edad = time.monotonic() - tiempo

                    if not 0 <= edad <= WATCHDOG_VISION:

                        motivo = "WATCHDOG VISION"

                    elif (identidad_objetivo is None or persona != identidad_objetivo):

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

            if PRUEBA_SEGUIMIENTO:
                continue

            with bloqueo_datos:
                identificada = (
                    seguimiento_activo and identidad_confirmada
                    and not identidad_perdida
                )
                if identificada == reconocido:
                    continue
                reconocido = identificada

                if not seguimiento_activo:
                    continue

                if reconocido:
                    mostrar("PERSONA IDENTIFICADA: " + identidad_objetivo)
                else:
                    mostrar("PERSONA PERDIDA DE VISTA")

                with motor.bloqueo_usb:
                    if reconocido and not habilitado:
                        mostrar(esp32.saludar())
                    elif not reconocido:
                        mostrar(esp32.ladrar())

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


def iniciar_seguimiento(objetivo=None):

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

    global inicio_seguimiento, datos_vision, vision_activada
    global identidad_objetivo, identidad_confirmada, identidad_perdida

    with bloqueo_datos:

        identidad_objetivo = objetivo
        identidad_confirmada = False
        identidad_perdida = False
        vision_activada = False
        inicio_seguimiento = time.monotonic()
        datos_vision = None
        seguimiento_en_reposo.clear()
        seguimiento_activo = True

        with motor.bloqueo_usb:

            mostrar("ORDEN DE SEGUIMIENTO RECIBIDA")

            mostrar(esp32.saludar())

        inicio_seguimiento = time.monotonic()

        enviado = enviar_vision("ACTIVAR " + json.dumps(objetivo))

        if not enviado:
            seguimiento_activo = False

    if enviado:

        mostrar("BUSCANDO: " + (objetivo or "PERSONA REGISTRADA"))

    else:

        mostrar("ERROR DE COMUNICACION CON VISION")


def detener_seguimiento():

    global seguimiento_activo, datos_vision, vision_activada

    with bloqueo_datos:

        seguimiento_activo = False
        datos_vision = None
        vision_activada = False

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


def esperar_motor_manual():

    motor.detener()

    if motor.hilo is not None:

        motor.hilo.join(timeout=1)

        if motor.hilo.is_alive():

            mostrar("CONTROLADOR MANUAL NO FINALIZADO")
            motor.fallo = True
            return False

    return not motor.fallo


def procesar_orden(texto):

    global descansando

    accion, objetivo = interpretar(texto)

    mostrar("INSTRUCCION: " + texto)

    if accion == "DETENER":

        detener_seguimiento()
        motor.detener()
        return

    if accion == "DESCANSAR":

        detener_seguimiento()
        motor.detener()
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

        if seguimiento_activo:

            mostrar("SEGUIMIENTO YA ACTIVO")
            return

        if not esperar_motor_manual():
            return

        iniciar_seguimiento(objetivo)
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

        if MODO_AUTONOMO:

            if not seguimiento_en_reposo.wait(1):

                motor.detener()
                mostrar("SEGUIMIENTO NO FINALIZADO")
                return

            if not esperar_motor_manual():
                return

            if cerrando.is_set():
                return

            if proceso_voz is None or proceso_voz.poll() is not None:
                return

        if not (habilitado or MODO_AUTONOMO):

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

            detener_seguimiento()

            motor.detener()

            mostrar("RECONOCIMIENTO DE VOZ DESCONECTADO")

            return


def cerrar():

    cerrando.set()

    detener_seguimiento()

    if hilo_supervisor is not None:

        hilo_supervisor.join(timeout=2)

        if hilo_supervisor.is_alive():

            mostrar("ERROR: SUPERVISOR NO FINALIZADO")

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

    global proceso_voz, habilitado, hilo_supervisor

    signal.signal(signal.SIGTERM, finalizar)

    try:

        if PRUEBA_SEGUIMIENTO:

            if "--prueba-motores" in sys.argv:
                raise RuntimeError("MODOS INCOMPATIBLES")

            permiso = input(
                "Cuatro ruedas levantadas y corte accesible. Escribe SI: "
            )

            if permiso != "SI":
                return

            mostrar("PRUEBA FISICA DE SEGUIMIENTO")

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

        hilo_supervisor = threading.Thread(
            target=supervisor_seguimiento,
            daemon=True
        )

        hilo_supervisor.start()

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
