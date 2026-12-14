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
import queue
import fcntl
import uuid
from contextlib import contextmanager

from usuarios_york import usuarios_por_nombre

from controlador_lidar import ControladorLidar
from controlador_esp32 import ControladorESP32
from movimiento_continuo import MovimientoContinuo
from interprete_voz import interpretar, efecto_sonoro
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

bloqueo_slam = threading.RLock()
modo_slam = None
limite_slam = None
orientacion_lista = False
hilo_giro_slam = None

proceso_voz = None
voz_lista = threading.Event()
proceso_vision = None
bloqueo_vision = threading.RLock()
habilitado = False
descansando = False
cerrando = threading.Event()
mantenimiento = threading.Event()
fallo_critico = threading.Event()
bloqueo_ordenes = threading.RLock()
bloqueo_recarga = threading.Lock()


def mostrar(texto):

    print("[YORK] " + str(texto), flush=True)


vision_lista = threading.Event()
seguimiento_activo = False
sesion_vision = None
identidad_objetivo = None
identidad_confirmada = False
identidad_perdida = False
fallos_identidad = 0
interrupciones_vision = 0
motivo_interrupcion = None
ultimo_tiempo_vision = None
error_vision = None
reconfirmacion = False

WATCHDOG_VISION = 0.50

LIMITE_CONTINUIDAD_FISICA = 0.60
ESTADO_CONTINUIDAD_FISICA = {}
vision_corporal_simulada = False

BUSQUEDA_FISICA = False
inicio_busqueda = None
ultima_direccion = "GIRAR DERECHA"
TIEMPO_GIRO = 0.5
TIEMPO_PAUSA = 0.7
MAX_GIROS_BUSQUEDA = 3
vision_activada = False

MODO_AUTONOMO = "--autonomo" in sys.argv

PRUEBA_SEGUIMIENTO = (
    "--prueba-seguimiento" in sys.argv
    or MODO_AUTONOMO
)

seguimiento_en_reposo = threading.Event()
seguimiento_en_reposo.set()

PWM_SEGUIMIENTO = 15
LIMITE_PRUEBA = (
    float("inf")
    if MODO_AUTONOMO
    else 10.0
)

datos_vision = None
inicio_seguimiento = 0.0

bloqueo_datos = threading.RLock()


avisos = queue.Queue(maxsize=4)
parada_confirmada_aviso = threading.Event()
fin_aviso = 0.0
mediciones = queue.Queue(maxsize=256)
bloqueos_lidar = queue.Queue(maxsize=64)
MOVIMIENTOS = {
    "AVANZAR": (1, 1, 1, 1),
    "RETROCEDER": (-1, -1, -1, -1),
    "GIRAR DERECHA": (1, -1, -1, 1),
    "GIRAR IZQUIERDA": (-1, 1, 1, -1)
}
CANCELACIONES = (
    "VISION DESCONECTADA", "VOZ DESCONECTADA", "ERROR DE VISION",
    "BLOQUEADO POR LIDAR",
    "LIMITE DE PRUEBA", "FALLO MOTOR", "STOP"
)


def registrar_tiempo(nombre, segundos):
    if not seguimiento_activo:
        return
    try:
        mediciones.put_nowait((nombre, segundos * 1000))
    except queue.Full:
        pass


@contextmanager
def bloqueo_medido(bloqueo, nombre):
    antes = time.monotonic()
    with bloqueo:
        espera = time.monotonic() - antes
        yield
    registrar_tiempo(nombre, espera)


def informar_tiempos():
    while not cerrando.wait(2):
        grupos = {}
        while True:
            try:
                nombre, valor = mediciones.get_nowait()
            except queue.Empty:
                break
            grupos.setdefault(nombre, []).append(valor)
        if grupos and seguimiento_activo:
            mostrar("[TIEMPOS ms mediana/max] " + " | ".join(
                "{}={:.1f}/{:.1f}".format(nombre, sorted(valores)[len(valores)//2], max(valores))
                for nombre, valores in sorted(grupos.items())
            ))



# YORK_AVISOS_CONTROL_GENERAL_V1

avisos_generales = queue.Queue(maxsize=4)

def aviso_general(repeticiones):
    if not MODO_AUTONOMO:
        return
    if "--panel-seguimiento" in sys.argv:
        return
    if "--panel-voz" in sys.argv:
        return
    try:
        avisos_generales.put_nowait(
            (repeticiones, time.monotonic())
        )
    except queue.Full:
        pass


def reproducir_avisos_generales():
    while not cerrando.is_set():
        try:
            cantidad, marca = avisos_generales.get(timeout=0.1)
        except queue.Empty:
            continue

        for indice in range(cantidad):

            if indice and cerrando.wait(0.30):
                break

            if (
                cerrando.is_set()
                or mantenimiento.is_set()
                or fallo_critico.is_set()
                or motor.fallo
                or time.monotonic()-marca > 1.5
            ):
                break

            if not motor.bloqueo_usb.acquire(False):
                break

            try:
                respuesta = enviar_camara_rapido("BEEP")

                if respuesta != "OK BEEP":
                    raise RuntimeError("BEEP SIN CONFIRMACION")

            except Exception as error:
                motor.fallo = True
                motor.cancelar.set()
                mostrar("ERROR BUZZER: " + str(error))
                motor.detener()
                break

            finally:
                motor.bloqueo_usb.release()


def avisar(repeticiones):
    try:
        avisos.put_nowait(repeticiones)
    except queue.Full:
        pass


def parada_prioritaria():
    motor.cancelar.set()
    inicio = time.monotonic()
    while not parada_confirmada_aviso.is_set():
        if not motor.bloqueo_usb.acquire(timeout=0.01):
            continue
        try:
            motor.detener()
            return
        finally:
            motor.bloqueo_usb.release()
            registrar_tiempo("usb_stop", time.monotonic() - inicio)
    # El hilo de audio ya recibio OK STOP y mantiene inhibida la
    # admision de cualquier movimiento hasta que termina el aviso.


# EMOCIONES YORK
# Cada pareja contiene duracion y pausa en ms.

EFECTOS_YORK = {

    "FELIZ": (
        (80,100), (80,100), (80,100),
        (80,100), (150,0)
    ),

    "TRISTE": (
        (450,600), (600,0)
    ),

    "ENOJADO": (
        (300,100), (300,100),
        (300,100), (300,0)
    ),

    "ASUSTADO": (
        (100,80), (100,80), (100,80),
        (100,80), (100,80), (100,0)
    ),

    "CANSADO": (
        (600,600), (400,800), (200,0)
    ),

    "INSULTA": (
        (1500,0),
    ),

    "AUTODESTRUCCION": (
        (50,330),
        (50,270),
        (50,230),
        (50,190),
        (50,160),
        (50,130),
        (50,110),
        (50,90),
        (50,70),
        (50,50),
        (50,30),
        (50,0)
    )
}


def reproducir_efecto_york(tipo, token):

    # Activar solamente con firmware nuevo validado.
    duracion_variable = (
        os.environ.get("YORK_BEEP_DURACION") == "1"
    )

    def vigente():

        return (
            token == canto_token_york
            and not cerrando.is_set()
            and not fallo_critico.is_set()
            and not mantenimiento.is_set()
            and not motor.fallo
            and not seguimiento_activo
        )

    def esperar(segundos):

        limite = time.monotonic() + segundos

        while vigente():

            restante = limite - time.monotonic()

            if restante <= 0:
                return True

            cerrando.wait(min(restante, 0.02))

        return False

    patron = EFECTOS_YORK[tipo]

    # Compatibilidad con firmware original.
    if not duracion_variable:

        if tipo == "INSULTA":
            patron = ((50,100),) * 9
        else:
            patron = tuple(
                (50, pausa)
                for duracion, pausa in patron
            )

    try:

        for duracion, pausa in patron:

            if not vigente():
                break

            duracion = max(50, min(2000, duracion))

            comando = (
                "BEEP,{}".format(duracion)
                if duracion_variable else "BEEP"
            )

            if motor.enviar(comando) != "OK BEEP":
                raise RuntimeError("ERROR BUZZER")

            if not esperar(duracion / 1000.0):
                break

            if not esperar(pausa / 1000.0):
                break

    finally:

        if duracion_variable:

            if motor.enviar("BEEP_OFF") != "OK BEEP":
                raise RuntimeError(
                    "APAGADO BUZZER NO CONFIRMADO"
                )


def emitir_aviso(repeticiones, token_canto=None):
    global fin_aviso
    con_error = False
    with bloqueo_medido(motor.bloqueo_usb, "usb_aviso"):
        if cerrando.is_set() or motor.fallo:
            return
        if motor.hilo is not None and motor.hilo.is_alive():
            return
        try:
            if motor.enviar("STOP") != "OK STOP":
                raise RuntimeError("STOP SIN CONFIRMACION")
            parada_confirmada_aviso.set()

            if repeticiones in EFECTOS_YORK:

                reproducir_efecto_york(
                    repeticiones,
                    token_canto
                )

                return
            # CANTO_ORIGINAL_7_PITIDOS

            if repeticiones == "CANTO":

                pausas = (
                    0.00,
                    0.20,
                    0.06,
                    0.06,
                    0.20,
                    0.45,
                    0.20
                )

            elif repeticiones == "INSULTA":

                pausas = (0.0,) + (0.10,) * 8

            elif repeticiones == "AUTODESTRUCCION":

                pausas = (0.00, 0.33, 0.27, 0.23, 0.19, 0.16, 0.13, 0.11, 0.09, 0.07, 0.05, 0.03)

            else:

                pausas = [0.0] + [0.2] * (repeticiones - 1) if repeticiones > 0 else []

            reloj_canto = time.monotonic()
            indice_canto = 0

            for pausa in pausas:

                if repeticiones == "CANTO":

                    if indice_canto > 0:
                        reloj_canto += 0.060 + pausa

                    pausa = max(
                        0.0,
                        reloj_canto - time.monotonic()
                    )

                    indice_canto += 1

                if cerrando.is_set():
                    break

                if repeticiones in ("CANTO", "INSULTA", "AUTODESTRUCCION") and (
                    token_canto != canto_token_york
                    or fallo_critico.is_set()
                    or mantenimiento.is_set()
                    or motor.fallo
                    or seguimiento_activo
                ):
                    break

                if pausa and cerrando.wait(pausa):
                    break

                if repeticiones in ("CANTO", "INSULTA", "AUTODESTRUCCION") and (
                    token_canto != canto_token_york
                    or fallo_critico.is_set()
                    or mantenimiento.is_set()
                    or motor.fallo
                    or seguimiento_activo
                ):
                    break
                inicio_bip = time.monotonic()
                respuesta = motor.enviar("BEEP")
                mostrar("BUZZER CFV2: t={:.3f} serie={:.1f} ms".format(
                    inicio_bip, (time.monotonic() - inicio_bip) * 1000
                ))
                if respuesta != "OK BEEP":
                    raise RuntimeError("BEEP SIN CONFIRMACION: {}".format(respuesta))
            # Cubrir la cola del aviso mientras se desconoce si el ACK
            # corresponde al inicio o al final del pulso.
            cerrando.wait(0.3)
        except Exception as error:
            motor.fallo = True
            con_error = True
            mostrar("ERROR AVISO ESP32: " + str(error))
            motor.detener()
        finally:
            fin_aviso = time.monotonic()
            parada_confirmada_aviso.clear()
    if con_error:
        detener_seguimiento("FALLO DE COMUNICACION CON BUZZER")


def reproducir_avisos():
    while not cerrando.is_set():
        try:
            repeticiones = avisos.get(timeout=0.1)
        except queue.Empty:
            continue
        if isinstance(repeticiones, tuple):

            tipo, token = repeticiones

            if tipo != "CANTO" and tipo not in EFECTOS_YORK:
                continue

            if token != canto_token_york:
                continue

            emitir_aviso(tipo, token)

            mostrar(
                "CANTO FINALIZADO" if tipo == "CANTO"
                else "EFECTO SONORO TERMINADO"
            )

            continue

        emitir_aviso(repeticiones)


def interrumpir_vision(motivo):
    global interrupciones_vision, motivo_interrupcion
    interrupciones_vision += 1
    motivo_interrupcion = motivo


def _recibir_estado_vision(texto):
    peticion_reinicio = None

    global datos_vision, vision_activada, ultimo_tiempo_vision, error_vision, reconfirmacion
    global identidad_objetivo, identidad_confirmada, identidad_perdida, fallos_identidad
    global vision_corporal_simulada
    global inicio_busqueda, ultima_direccion

    if texto.startswith("[VISION] BUSCANDO OBJETIVO "):
        token = texto.rsplit(" ", 1)[1]
        with bloqueo_datos:
            if seguimiento_activo and token == sesion_vision:
                vision_activada = True
        return
    if texto.startswith("[VISION] STOP - IA EN ESPERA "):
        return
    if texto.startswith(("[VISION] ERROR ", "[VISION] STOP ")):
        mensaje = texto.split(" ", 3)
        with bloqueo_datos:
            if seguimiento_activo and mensaje[2] == sesion_vision:
                datos_vision = None
                error_vision = mensaje[3] if len(mensaje) == 4 else "VISION FINALIZADA"
                interrumpir_vision("ERROR DE VISION")
        return

    resultado = re.fullmatch(
        r"\[VISION\] Persona: (.*?) \| ACCION: (.*?) \| TIEMPO: ([0-9]+\.[0-9]+)"
        r" \| SESION: ([^ ]+) \| CALIDAD: (CONFIRMADA|SEGUIMIENTO_CORPORAL|PAUSA_CORPORAL|CONTINUIDAD_FISICA|RECONFIRMANDO|SIN IDENTIDAD)",
        texto
    )
    if resultado is None:
        return
    persona_json, accion, marca, token, calidad = resultado.groups()
    tiempo = float(marca)
    if not math.isfinite(tiempo):
        return
    try:
        persona = json.loads(persona_json)
    except ValueError:
        persona = None
    if calidad not in ("CONFIRMADA", "SEGUIMIENTO_CORPORAL", "PAUSA_CORPORAL") or not isinstance(persona, str):
        persona = None

    llegada = time.monotonic()
    with bloqueo_medido(bloqueo_datos, "datos_lector"):
        if (
            not seguimiento_activo or token != sesion_vision
            or not vision_activada or tiempo < inicio_seguimiento
        ):
            return
        registrar_tiempo("vision_recepcion", llegada - tiempo)
        anterior = ultimo_tiempo_vision
        if anterior is not None:
            if tiempo <= anterior:
                return
            registrar_tiempo("intervalo_capturas", tiempo - anterior)
        ultimo_tiempo_vision = tiempo

        ahora = time.monotonic()
        if not 0 <= ahora - tiempo <= WATCHDOG_VISION:
            registrar_tiempo("vision_imagen_vencida", ahora - tiempo)
            datos_vision = None
            fallos_identidad = 0
            interrumpir_vision("WATCHDOG VISION")
            return

        if anterior is not None and ahora - anterior > WATCHDOG_VISION:
            registrar_tiempo("vision_intervalo_vencido", ahora - anterior)
            fallos_identidad = 0
            interrumpir_vision("WATCHDOG VISION")

        if datos_vision is not None:
            registrar_tiempo("edad_anterior_al_reemplazo", ahora - datos_vision[2])

        vision_corporal_simulada = False

        if calidad == "CONTINUIDAD_FISICA":

            ultima = ESTADO_CONTINUIDAD_FISICA.get("facial")

            segura = (
                MODO_AUTONOMO
                and PRUEBA_SEGUIMIENTO
                and os.environ.get("YORK_CONTINUIDAD_FISICA") == "1"
                and identidad_confirmada
                and not identidad_perdida
                and not reconfirmacion
                and persona is not None
                and persona == identidad_objetivo
                and ultima is not None
                and ultima[:2] == (token, persona)
                and 0 <= ahora - ultima[2] <= LIMITE_CONTINUIDAD_FISICA
                and anterior is not None
                and datos_vision is not None
                and datos_vision[0] == persona
                and datos_vision[2] == anterior
                and 0 < tiempo-anterior <= 0.30
                and 0 <= ahora-anterior <= WATCHDOG_VISION
                and 0 <= ahora-tiempo <= WATCHDOG_VISION
            )

            if segura:

                if "corporal" not in ESTADO_CONTINUIDAD_FISICA:
                    print(
                        "[TRACKING] CONTINUIDAD FISICA ACEPTADA",
                        flush=True
                    )

                ESTADO_CONTINUIDAD_FISICA["corporal"] = (
                    token, persona, tiempo
                )

                reconfirmacion = False
                fallos_identidad = 0
                datos_vision = (persona, accion, tiempo)
                return

            persona = None
            accion = "STOP"
            calidad = "RECONFIRMANDO"

        if calidad in ("SEGUIMIENTO_CORPORAL", "PAUSA_CORPORAL"):

            if calidad == "PAUSA_CORPORAL":
                accion = "STOP"

            continuidad_capturas = (
                not PRUEBA_SEGUIMIENTO
                and not habilitado
                and not MODO_AUTONOMO
                and identidad_confirmada
                and not identidad_perdida
                and persona is not None
                and persona == identidad_objetivo
                and anterior is not None
                and datos_vision is not None
                and datos_vision[0] == persona
                and datos_vision[2] == anterior
                and 0 < tiempo-anterior <= 0.30
                and 0 <= ahora-tiempo <= WATCHDOG_VISION
            )

            continuidad_segura = (
                not PRUEBA_SEGUIMIENTO
                and not habilitado
                and identidad_confirmada
                and not identidad_perdida
                and persona is not None
                and persona == identidad_objetivo
                and anterior is not None
                and (
                    ahora-anterior <= WATCHDOG_VISION
                    or continuidad_capturas
                )
                and datos_vision is not None
                and datos_vision[0] == persona
            )

            if continuidad_segura:

                if (
                    continuidad_capturas
                    and ahora-anterior > WATCHDOG_VISION
                ):

                    print(
                        "[TRACKING] CONTINUIDAD RECUPERADA | "
                        "objetivo={} | "
                        "intervalo={:.1f}ms | "
                        "imagen_actual={:.1f}ms".format(
                            persona,
                            (tiempo-anterior)*1000,
                            (ahora-tiempo)*1000
                        ),
                        flush=True
                    )

                vision_corporal_simulada = True
                reconfirmacion = False
                fallos_identidad = 0
                datos_vision = (persona, accion, tiempo)
                return

            print(
                "[TRACKING] SUPERVISOR RECHAZA | prueba_fisica={} | "
                "habilitado={} | confirmada={} | perdida={} | "
                "objetivo_coincide={} | anterior_valido={} | "
                "datos_validos={}".format(
                    PRUEBA_SEGUIMIENTO,
                    habilitado,
                    identidad_confirmada,
                    identidad_perdida,
                    persona == identidad_objetivo,
                    anterior is not None and ahora - anterior <= WATCHDOG_VISION,
                    datos_vision is not None and datos_vision[0] == persona
                ),
                flush=True
            )

            if (
                not PRUEBA_SEGUIMIENTO
                and not habilitado
                and not MODO_AUTONOMO
                and identidad_confirmada
                and not identidad_perdida
                and persona is not None
                and persona == identidad_objetivo
            ):
                peticion_reinicio = (token, persona)

            persona = None
            accion = "STOP"
            calidad = "RECONFIRMANDO"

        if identidad_objetivo is None and persona is not None:
            # Vision solo publica identidades entrenadas. La comprobacion de
            # registros para "sigueme" se hace fuera del bloqueo en el lector.
            if persona in usuarios_admitidos:
                identidad_objetivo = persona

        reconfirmacion = calidad == "RECONFIRMANDO" and identidad_confirmada
        if persona is not None and persona == identidad_objetivo:
            identidad_confirmada = True
            identidad_perdida = False
            inicio_busqueda = None
            fallos_identidad = 0
            if accion in ("GIRAR DERECHA", "GIRAR IZQUIERDA"):
                ultima_direccion = accion
        elif reconfirmacion:
            fallos_identidad = 0
            interrumpir_vision("RECONFIRMANDO OBJETIVO")
        else:
            interrumpir_vision("PERSONA NO IDENTIFICADA")
            if identidad_confirmada:
                fallos_identidad += 1
                if fallos_identidad >= 8:
                    if not identidad_perdida:
                        inicio_busqueda = time.monotonic()
                    identidad_perdida = True

        ESTADO_CONTINUIDAD_FISICA.clear()

        if (
            MODO_AUTONOMO
            and calidad == "CONFIRMADA"
            and identidad_confirmada
            and not identidad_perdida
            and persona is not None
            and persona == identidad_objetivo
            and 0 <= ahora-tiempo <= WATCHDOG_VISION
        ):
            ESTADO_CONTINUIDAD_FISICA["facial"] = (
                token, persona, tiempo
            )

        datos_vision = (persona, accion, tiempo)
        return peticion_reinicio


def reiniciar_identidad_vision(token, persona):

    global sesion_vision, datos_vision, vision_activada
    global identidad_confirmada, identidad_perdida
    global ultimo_tiempo_vision, inicio_seguimiento
    global fallos_identidad, reconfirmacion, error_vision
    global vision_corporal_simulada, inicio_busqueda
    global cuerpos_visibles, sin_cuerpo_desde

    with bloqueo_vision:

        with bloqueo_datos:

            if (
                not seguimiento_activo
                or token != sesion_vision
                or persona != identidad_objetivo
                or not reconfirmacion
                or PRUEBA_SEGUIMIENTO
                or habilitado
                or MODO_AUTONOMO
                or error_vision
                or fallo_critico.is_set()
                or mantenimiento.is_set()
                or cerrando.is_set()
                or not vision_lista.is_set()
            ):
                return

            nuevo_token = uuid.uuid4().hex

            sesion_vision = nuevo_token
            inicio_seguimiento = time.monotonic()

            datos_vision = None
            ultimo_tiempo_vision = None
            vision_activada = False

            identidad_confirmada = False
            identidad_perdida = False
            vision_corporal_simulada = False

            reconfirmacion = True
            fallos_identidad = 0
            inicio_busqueda = None

            cuerpos_visibles = None
            sin_cuerpo_desde = None

        try:
            enviado = enviar_vision(
                "ACTIVAR {} {}".format(
                    nuevo_token, json.dumps(persona)
                )
            )
        except Exception:
            enviado = False

        if not enviado:
            with bloqueo_datos:
                if sesion_vision == nuevo_token:
                    datos_vision = None
                    error_vision = "ERROR DE RESINCRONIZACION"

    if enviado:
        print(
            "[TRACKING] RESINCRONIZACION | "
            "objetivo={} | RECONFIRMACION FACIAL".format(
                persona
            ),
            flush=True
        )



ancla_trackid_real = None
ultimo_trackid_real = None

# MEMORIA TRACKID V2

MEMORIA_CONTINUIDAD_TRACKID = 1.0
memoria_trackid_real = None



sesion_manual_bloqueada = None



MEMORIA_TRACKID_MANUAL = 1.0
manual_ultima_valida = None
manual_ultimo_frame = None


def recibir_trackid_manual(texto):

    global sesion_manual_bloqueada
    global ancla_trackid_real, datos_vision
    global ultimo_trackid_real
    global identidad_confirmada, identidad_perdida
    global reconfirmacion
    global manual_ultima_valida
    global manual_ultimo_frame

    with bloqueo_datos:

        if not seguimiento_activo or not vision_activada:
            return

        def pausar(definitiva=False):

            global sesion_manual_bloqueada
            global ancla_trackid_real, datos_vision
            global identidad_confirmada
            global identidad_perdida, reconfirmacion

            if datos_vision is not None:

                interrumpir_vision(
                    "RESELECCIONAR OBJETIVO"
                    if definitiva else
                    "PAUSA MANUAL TRACKID"
                )

            datos_vision = None
            ancla_trackid_real = None

            identidad_confirmada = False
            identidad_perdida = definitiva
            reconfirmacion = True

            if definitiva:
                sesion_manual_bloqueada = sesion_vision

        try:

            d = json.loads(
                texto.split("TRACKID_REAL ",1)[1]
            )

            if d["sesion"] != sesion_vision:
                return

            if sesion_manual_bloqueada == sesion_vision:
                return

            ahora = time.monotonic()
            t = float(d["tiempo"])

            if not math.isfinite(t):
                pausar(True)
                return

            if t < inicio_seguimiento:
                return

            if t > ahora:
                pausar(True)
                return

            if (
                manual_ultimo_frame is not None
                and manual_ultimo_frame[0]==sesion_vision
                and t<=manual_ultimo_frame[1]
            ):
                return

            manual_ultimo_frame = (sesion_vision,t)

            anterior = None

            if (
                manual_ultima_valida is not None
                and manual_ultima_valida[0]==sesion_vision
            ):
                anterior = manual_ultima_valida[1]

            if (
                anterior is not None
                and ahora-anterior>MEMORIA_TRACKID_MANUAL
            ):
                pausar(True)
                return

            estado = d.get("estado_manual")

            if estado == "PERDIDO":
                pausar(True)
                return

            if estado == "PAUSA":

                pausar(anterior is None)
                return

            if ahora-t>WATCHDOG_VISION:

                pausar(anterior is None)
                return

            nombre = d["nombre"]
            tid = d["id"]
            accion = d["accion"]

            valido = (
                estado == "ACTIVO"
                and d.get("manual") is True
                and nombre == identidad_objetivo
                and isinstance(tid,int)
                and isinstance(nombre,str)
                and nombre.startswith("MANUAL:"+str(tid)+":")
                and accion in (
                    "STOP",
                    "AVANZAR",
                    "RETROCEDER",
                    "GIRAR IZQUIERDA",
                    "GIRAR DERECHA",
                    "CENTRADO TORSO",
                    "CENTRADO TORSO CERCA",
                    "CENTRADO TORSO LEJOS"
                )
            )

            if not valido:
                pausar(True)
                return

            recuperado = (
                anterior is not None
                and datos_vision is None
            )

            if (
                anterior is not None
                and t-anterior>WATCHDOG_VISION
            ):

                interrumpir_vision(
                    "PAUSA MANUAL TRACKID"
                )

            manual_ultima_valida = (sesion_vision,t)
            ultimo_trackid_real = (sesion_vision,t)

            ancla_trackid_real = (
                sesion_vision,nombre,tid,t
            )

            identidad_confirmada = True
            identidad_perdida = False
            reconfirmacion = False

            datos_vision = (nombre,accion,t)

            if recuperado:

                mostrar(
                    "TRACKID MANUAL RECUPERADO: ID "
                    + str(tid)
                )

        except Exception:

            pausar(True)


# YORK_CAMARA_AUTO_V1

camara_auto_muestra = None

def enviar_camara_rapido(comando):

    conexion = motor.esp32.conexion

    if conexion is None:
        raise RuntimeError("CFV2 DESCONECTADA")

    lectura = conexion.timeout
    escritura = conexion.write_timeout

    try:
        conexion.timeout = 0.06
        conexion.write_timeout = 0.06

        return motor.enviar(comando)

    finally:
        conexion.timeout = lectura
        conexion.write_timeout = escritura


def actualizar_camara_auto(estado):

    ahora = time.monotonic()

    if "--panel-seguimiento" in sys.argv:
        return

    if aux_modo != "off":
        return

    if (
        cerrando.is_set()
        or mantenimiento.is_set()
        or fallo_critico.is_set()
        or motor.fallo
    ):
        return

    with bloqueo_datos:

        muestra = camara_auto_muestra

        valida = (
            seguimiento_activo
            and vision_activada
            and vision_lista.is_set()
            and identidad_confirmada
            and not identidad_perdida
            and not reconfirmacion
            and muestra is not None
            and ancla_trackid_real is not None
            and muestra[:4] == ancla_trackid_real
            and 0 <= ahora-muestra[3] <= min(
                WATCHDOG_VISION, 0.35
            )
            and muestra[4] is not None
        )

        y = muestra[4] if valida else None

    if y is None or abs(y-0.50) <= 0.10:

        if estado["moviendo"]:
            if enviar_camara_rapido("SERVO_STOP") != "OK SERVO STOP":
                raise RuntimeError("ERROR SERVO STOP")

            estado["moviendo"] = False
            mostrar("CAMARA AUTO: MANTENER POSICION")

        return

    if ahora-estado["ultima"] < 0.20:
        return

    if muestra[3] == estado["frame"]:
        return

    estado["ultima"] = ahora
    estado["frame"] = muestra[3]

    respuesta = enviar_camara_rapido("SERVO_STATUS")
    partes = respuesta.split(",") if respuesta else []

    if len(partes) != 5 or partes[0] != "SERVO_STATUS":
        raise RuntimeError("ERROR ESTADO SERVO")

    actual = int(partes[1])

    if not 0 <= actual <= 105:
        raise RuntimeError("POSICION SERVO INVALIDA")

    # Correccion pequena desde la posicion actual.
    paso = max(2, min(6, int(abs(y-0.50)*20)))

    destino = actual + paso if y < 0.50 else actual - paso
    destino = max(0, min(105, destino))

    with bloqueo_datos:
        vigente = (
            seguimiento_activo
            and camara_auto_muestra == muestra
            and ancla_trackid_real == muestra[:4]
            and 0 <= time.monotonic()-muestra[3] <= 0.35
        )

    if not vigente:
        return

    if destino == actual:
        return

    if enviar_camara_rapido("SERVO,{}".format(destino)) != (
        "OK SERVO,{}".format(destino)
    ):
        raise RuntimeError("ERROR CAMARA AUTOMATICA")

    estado["moviendo"] = True

    mostrar("CAMARA AUTO: {} -> {}".format(actual, destino))


def recibir_trackid_real(texto):

    if "--panel-seguimiento" in sys.argv:
        return recibir_trackid_manual(texto)


    global ancla_trackid_real, datos_vision
    global camara_auto_muestra
    global ultimo_trackid_real, memoria_trackid_real
    global identidad_objetivo, identidad_confirmada
    global identidad_perdida, reconfirmacion

    with bloqueo_datos:

        if not seguimiento_activo or not vision_activada:
            memoria_trackid_real = None
            return

        conservar = False

        try:

            d = json.loads(
                texto.split("TRACKID_REAL ", 1)[1]
            )

            if d["sesion"] != sesion_vision:
                return

            nombre = d["nombre"]
            tid = d["id"]
            t = float(d["tiempo"])
            accion = d["accion"]

            ahora = time.monotonic()
            prueba = d.get("ancla_facial")

            if isinstance(prueba, list) and len(prueba) == 4:

                prueba = tuple(prueba)

                if (
                    prueba[0] != sesion_vision
                    or not isinstance(prueba[1], str)
                    or not isinstance(prueba[2], int)
                    or prueba[2] < 0
                    or not inicio_seguimiento <= float(prueba[3]) <= t
                ):
                    prueba = None

            else:
                prueba = None

            # Conservar solo una identidad previamente
            # autorizada y respaldada por la camara.

            conservar = (
                prueba is not None
                and memoria_trackid_real is not None
                and memoria_trackid_real[:4] == prueba
                and 0 <= ahora-memoria_trackid_real[4]
                    <= MEMORIA_CONTINUIDAD_TRACKID
                and (
                    (nombre, tid) == prueba[1:3]
                    or (
                        nombre is None
                        and tid is None
                        and accion == "STOP"
                    )
                )
            )

            # La memoria NO autoriza movimientos
            # con imagenes vencidas.

            if (
                not 0 <= ahora-t <= WATCHDOG_VISION
                or t < inicio_seguimiento
            ):
                raise ValueError("FRAME VENCIDO")

            if (
                ultimo_trackid_real is not None
                and ultimo_trackid_real[0] == sesion_vision
                and t <= ultimo_trackid_real[1]
            ):
                raise ValueError("FRAME REPETIDO")

            ultimo_trackid_real = (sesion_vision, t)

            clave = (sesion_vision, nombre, tid)

            valido = (
                prueba is not None
                and prueba[:3] == clave
                and isinstance(nombre, str)
                and isinstance(tid, int)
                and tid >= 0
                and (
                    nombre == identidad_objetivo
                    or (
                        identidad_objetivo is None
                        and nombre in usuarios_admitidos
                    )
                )
                and (
                    conservar
                    or d["facial"] is True
                )
            )

            if valido:

                if ancla_trackid_real is None:

                    mostrar(
                        "TRACKID RECUPERADO: {} | ID {}".format(
                            nombre, tid
                        ) if conservar else
                        "TRACKID CONFIRMADO: {} | ID {}".format(
                            nombre, tid
                        )
                    )

                identidad_objetivo = nombre
                identidad_confirmada = True
                identidad_perdida = False
                reconfirmacion = False

                memoria_trackid_real = prueba + (t,)
                ancla_trackid_real = clave + (t,)
                datos_vision = (nombre, accion, t)

                y = d.get("rostro_y")

                if (
                    d.get("facial") is not True
                    or not isinstance(y, (int, float))
                    or not math.isfinite(y)
                    or not 0 <= y <= 1
                ):
                    y = None

                camara_auto_muestra = clave + (t, y)


                return

        except Exception:
            pass

        if datos_vision is not None:

            interrumpir_vision("TRACKID PERDIDO")

            mostrar(
                "TRACKID EN PAUSA" if conservar
                else "TRACKID REQUIERE RECONFIRMACION"
            )

        if not conservar:
            memoria_trackid_real = None

        # Detener siempre ante datos invalidos.
        # La memoria no sustituye una imagen nueva.

        ancla_trackid_real = None
        datos_vision = None
        reconfirmacion = True


def recibir_estado_vision(texto):

    if texto.startswith("[VISION] Persona: TRACKID_REAL "):
        return recibir_trackid_real(texto)

    if texto.startswith("[VISION] Persona:"):
        return



    peticion = _recibir_estado_vision(texto)

    if peticion is not None:
        reiniciar_identidad_vision(*peticion)



hilo_supervisor = None
usuarios_admitidos = set()


def accion_busqueda():
    if inicio_busqueda is None:
        return "STOP", "BUSCANDO PERSONA"

    if PRUEBA_SEGUIMIENTO:
        return "STOP", "BUSQUEDA VISUAL ACTIVA"

    transcurrido = time.monotonic() - inicio_busqueda - 1.5

    if transcurrido < 0:
        return "STOP", "INICIANDO BUSQUEDA"

    ciclo = TIEMPO_GIRO + TIEMPO_PAUSA
    etapa = int(transcurrido / ciclo)

    if etapa >= MAX_GIROS_BUSQUEDA:
        return "STOP", "ESPERANDO PERSONA"

    if transcurrido % ciclo >= TIEMPO_GIRO:
        return "STOP", "ANALIZANDO IMAGEN"

    contrario = (
        "GIRAR IZQUIERDA"
        if ultima_direccion == "GIRAR DERECHA"
        else "GIRAR DERECHA"
    )

    direccion = ultima_direccion if etapa == 0 else contrario

    return direccion, "BUSQUEDA ACTIVA"


def estado_visual():

    if (
        "--panel-seguimiento" in sys.argv
        and seguimiento_activo
        and vision_lista.is_set()
        and not error_vision
    ):

        if sesion_manual_bloqueada == sesion_vision:
            return "STOP", "RESELECCIONAR OBJETIVO"

        if (
            manual_ultima_valida is not None
            and manual_ultima_valida[0]==sesion_vision
        ):

            edad_manual = (
                time.monotonic()-manual_ultima_valida[1]
            )

            if edad_manual > MEMORIA_TRACKID_MANUAL:
                return "STOP", "RESELECCIONAR OBJETIVO"

            if (
                datos_vision is None
                or edad_manual > WATCHDOG_VISION
            ):

                return "STOP", "PAUSA MANUAL TRACKID"

        elif time.monotonic()-inicio_seguimiento>2.0:

            return "STOP", "RESELECCIONAR OBJETIVO"


    if not seguimiento_activo:
        return "STOP", "SEGUIMIENTO INACTIVO"

    if not vision_lista.is_set() or error_vision:
        return "STOP", "VISION NO DISPONIBLE"

    if not vision_activada or datos_vision is None:
        return "STOP", "BUSCANDO TRACKID"

    nombre, accion, t = datos_vision

    if not 0 <= time.monotonic()-t <= WATCHDOG_VISION:
        return "STOP", "FRAME VENCIDO"

    if (
        nombre != identidad_objetivo
        or not identidad_confirmada
        or reconfirmacion
        or ancla_trackid_real is None
        or ancla_trackid_real[0] != sesion_vision
        or ancla_trackid_real[3] != t
    ):
        return "STOP", "TRACKID PERDIDO"

    if t <= fin_aviso:
        return "STOP", "ESPERANDO IMAGEN TRAS AVISO"

    if accion == "STOP":
        return "STOP", "PAUSA TEMPORAL TRACKID"

    if accion == "STOP":
        return "STOP", "PAUSA TEMPORAL TRACKID"

    if (
        accion in (
            "CENTRADO TORSO",
            "CENTRADO TORSO CERCA",
            "CENTRADO TORSO LEJOS"
        )
        and os.environ.get("YORK_TORSO_ACTIVO") == "1"
    ):
        return accion, "TRACKID TORSO CONFIRMADO"

    if accion not in MOVIMIENTOS:
        return "STOP", accion

    return accion, "TRACKID AUTORIZADO"


    """Consultar bajo bloqueo_datos, sin acceder a hardware."""
    if not seguimiento_activo:
        return "STOP", "SEGUIMIENTO INACTIVO"
    if not vision_lista.is_set():
        return "STOP", "VISION DESCONECTADA"
    if error_vision:
        return "STOP", "ERROR DE VISION"
    if datos_vision is None:
        if motivo_interrupcion == "WATCHDOG VISION":
            return "STOP", "WATCHDOG VISION"
        return "STOP", "SIN DATOS DE VISION"
    persona, orden, tiempo = datos_vision
    if not 0 <= time.monotonic() - tiempo <= WATCHDOG_VISION:
        return "STOP", "WATCHDOG VISION"
    if ESTADO_CONTINUIDAD_FISICA.get("corporal") == (
        sesion_vision, persona, tiempo
    ):
        ultima = ESTADO_CONTINUIDAD_FISICA.get("facial")

        if (
            ultima is None
            or ultima[:2] != (sesion_vision, persona)
            or not 0 <= time.monotonic()-ultima[2] <= LIMITE_CONTINUIDAD_FISICA
        ):
            return "STOP", "RECONFIRMANDO OBJETIVO"

    if vision_corporal_simulada and (PRUEBA_SEGUIMIENTO or habilitado):
        return "STOP", "RECONFIRMACION FACIAL REQUERIDA"

    if reconfirmacion:
        return "STOP", "RECONFIRMANDO OBJETIVO"

    if identidad_perdida:
        return accion_busqueda()
    if identidad_objetivo is None or persona != identidad_objetivo:
        return "STOP", "PERSONA NO IDENTIFICADA"
    if PRUEBA_SEGUIMIENTO and tiempo <= fin_aviso:
        return "STOP", "ESPERANDO IMAGEN TRAS AVISO"
    return orden, "AUTORIZADO" if orden in MOVIMIENTOS else orden


def supervisor_seguimiento():
    if PRUEBA_SEGUIMIENTO:
        supervisor_motorizado()
    else:
        supervisor_simulado()


def evaluar_torso(accion):

    with lidar.bloqueo:
        estado, minima = lidar.consultar()
        frente, atras, edad = lidar.sectores
        ultima = lidar.ultima

    if estado != "DESPEJADO" or minima is None:
        return "STOP - SEGURIDAD LIDAR: {}".format(minima)

    if not math.isfinite(minima) or minima <= 0.39:
        return "STOP - RADIO DE SEGURIDAD"

    if edad is None or ultima is None:
        return "STOP - SIN DATOS LIDAR"

    edad += time.monotonic() - ultima

    if not 0 <= edad <= 0.25:
        return "STOP - LIDAR VENCIDO"

    # Girar exclusivamente sobre su propio eje.

    if accion in ("GIRAR IZQUIERDA", "GIRAR DERECHA"):
        return accion

    if accion not in (
        "CENTRADO TORSO",
        "CENTRADO TORSO CERCA",
        "CENTRADO TORSO LEJOS"
    ):
        return "STOP - SIN OBJETIVO"

    if frente is None or not math.isfinite(frente):
        return "STOP - DISTANCIA FRONTAL INCIERTA"

    if frente <= 0.39:
        return "STOP - OBSTACULO FRONTAL"

    # Retroceder cuando la camara y el LIDAR
    # indican proximidad y existe espacio seguro.

    if accion == "CENTRADO TORSO CERCA":

        if frente <= 0.80:

            if lidar.retroceso_seguro():
                return "RETROCEDER"

            return "STOP - RETROCESO BLOQUEADO: atras={}".format(atras)

        return "MANTENER POSICION"

    # Avanzar recto cuando el objetivo parece lejano.

    if accion == "CENTRADO TORSO LEJOS":

        if frente > 0.49:
            return "AVANZAR"

        return "STOP - ESPACIO FRONTAL INSUFICIENTE"

    return "MANTENER POSICION"


def estado_control(inicio=None):

    if (
        aux_modo=="voz"
        and seguimiento_activo
        and (
            parada_auxiliar.is_set()
            or not aux_vigente()
        )
    ):

        return (
            "STOP",
            "CONSOLA AUXILIAR SIN RESPUESTA",
            (interrupciones_vision,motivo_interrupcion)
        )
    with bloqueo_medido(bloqueo_datos, "datos_supervisor"):
        accion, motivo = estado_visual()
        interrupcion = interrupciones_vision, motivo_interrupcion
    if motivo == "SEGUIMIENTO INACTIVO":
        return accion, motivo, interrupcion
    if cerrando.is_set() or fallo_critico.is_set() or mantenimiento.is_set():
        return "STOP", "CONTROL INHIBIDO", interrupcion
    if motor.fallo:
        return "STOP", "FALLO MOTOR", interrupcion
    if "--panel-seguimiento" in sys.argv:

        with bloqueo_datos:

            if not consola_manual_vigente():

                if seguimiento_activo:
                    globals()["sesion_manual_bloqueada"] = sesion_vision

                return "STOP", "CONSOLA SIN RESPUESTA", interrupcion

            if sesion_manual_bloqueada == sesion_vision:
                return "STOP", "RESELECCIONAR OBJETIVO", interrupcion

    elif proceso_voz is None or proceso_voz.poll() is not None:
        return "STOP", "VOZ DESCONECTADA", interrupcion
    if inicio is not None and time.monotonic() - inicio >= LIMITE_PRUEBA:
        return "STOP", "LIMITE DE PRUEBA", interrupcion
    if os.environ.get("YORK_TORSO_ACTIVO") == "1":

        if accion == "STOP":
            return accion, motivo, interrupcion

        propuesta = evaluar_torso(accion)

        if propuesta not in MOVIMIENTOS:
            return "STOP", propuesta, interrupcion

        if not motor.seguridad():
            return "STOP", "SEGURIDAD LIDAR", interrupcion

        if propuesta == "RETROCEDER":
            if not lidar.retroceso_seguro():
                return "STOP", "RETROCESO NO AUTORIZADO", interrupcion

        return propuesta, "SEGUIMIENTO TORSO ACTIVO", interrupcion

    if accion != "STOP" and not motor.seguridad():
        estado_lidar, distancia_lidar = lidar.consultar()
        if (
            estado_lidar == "BLOQUEADO"
            and distancia_lidar is not None
            and math.isfinite(distancia_lidar)
            and 0 < distancia_lidar <= 0.17
        ):
            return "STOP", "PAUSA LIDAR ZONA SOSPECHOSA", interrupcion
        return "STOP", "BLOQUEADO POR LIDAR", interrupcion
    if accion == "RETROCEDER":
        if os.environ.get("YORK_RETROCESO_AUTO", "1") != "1":
            return "STOP", "RETROCESO DESACTIVADO", interrupcion

        if not lidar.retroceso_seguro():
            return "STOP", "RETROCESO NO AUTORIZADO", interrupcion

        motivo = "RETROCESO SEGURO"

    return (accion if accion in MOVIMIENTOS else "STOP"), motivo, interrupcion


sesion_aviso = None
sin_cuerpo_desde = None
perdida_sonora = False
cuerpos_visibles = None

def anunciar_identidad(anunciada):
    global sesion_aviso, perdida_sonora

    with bloqueo_datos:
        if not seguimiento_activo:
            sesion_aviso = None
            perdida_sonora = False
            return None

        if sesion_aviso != sesion_vision:
            sesion_aviso = sesion_vision
            perdida_sonora = False
            anunciada = None

        nombre = identidad_objetivo
        confirmada = (
            identidad_confirmada
            and not identidad_perdida
            and datos_vision is not None
            and datos_vision[0] == nombre
            and 0 <= time.monotonic() - datos_vision[2] <= WATCHDOG_VISION
        )

        ausencia = (
            cuerpos_visibles == 0
            and sin_cuerpo_desde is not None
            and datos_vision is not None
            and 0 <= time.monotonic() - datos_vision[2] <= WATCHDOG_VISION
            and time.monotonic() - sin_cuerpo_desde >= 2.0
        )

        aviso = 0

        if ausencia and anunciada and not perdida_sonora:
            perdida_sonora = True
            mostrar("PERSONA PERDIDA DE VISTA")
            mostrar("BUSCANDO: " + anunciada)
            aviso = 2

        elif confirmada and nombre:
            if anunciada != nombre or perdida_sonora:
                mostrar("PERSONA IDENTIFICADA: " + nombre)
                aviso = 1

            anunciada = nombre
            perdida_sonora = False

    if aviso:
        avisar(aviso)

    return anunciada


def cancelar_desde_supervisor(motivo):
    if motivo == "PERSONA PERDIDA DE VISTA":
        mostrar("PERSONA PERDIDA DE VISTA")
        avisar(2)
    if motivo == "ERROR DE VISION":
        with bloqueo_datos:
            if error_vision:
                motivo += ": " + error_vision
    detener_seguimiento(motivo)



bloqueo_rescate = threading.RLock()

rescate = {
    "fase": "off",
    "orden": None,
    "vence": 0.0,
    "video": 0.0
}


def rescate_en_curso():

    with bloqueo_rescate:
        return rescate["fase"] != "off"


def actualizar_rescate(**datos):

    with bloqueo_rescate:

        if datos.get("fase") in (
            "off", "pendiente", "cerrar"
        ):
            datos["sin_lidar"] = False

        rescate.update(datos)


def rescate_seguro():

    if (
        cerrando.is_set()
        or fallo_critico.is_set()
        or mantenimiento.is_set()
        or motor.fallo
        or seguimiento_activo
        or not vision_lista.is_set()
        or proceso_vision is None
        or proceso_vision.poll() is not None
        or not consola_rescate_vigente()
    ):
        return False

    return True




def orden_rescate():

    with bloqueo_rescate:
        datos = dict(rescate)

    ahora = time.monotonic()

    # Mantener parada, comunicacion y vigilancia de camara.

    if (
        datos["fase"] != "activo"
        or datos["orden"] is None
        or ahora >= datos["vence"]
        or not 0 <= ahora-datos["video"] <= 0.5
        or not rescate_seguro()
    ):

        actualizar_rescate(orden=None)
        return None

    # El sensor sigue funcionando para el mapa.
    # Un fallo de comunicacion sigue impidiendo mover.


    # La proximidad no bloquea el rescate manual.
    # Conservar vigilancia de consola, video y fallos.

    if aux_disponible() and not aux_vigente():

        actualizar_rescate(orden=None)
        return None

    zona, distancia = lidar.consultar()

    if (
        zona not in ("DESPEJADO","BLOQUEADO")
        or distancia is None
        or not math.isfinite(distancia)
    ):

        actualizar_rescate(orden=None)
        mostrar("RESCATE BLOQUEADO: LIDAR SIN DATOS")
        return None

    # En rescate, la proximidad es informativa.
    # El operador controla exclusivamente la direccion.

    if datos["orden"] in (
        "AVANZAR",
        "RETROCEDER",
        "IZQUIERDA",
        "DERECHA"
    ):
        return datos["orden"]

    return None


def supervisor_rescate():

    armado = False
    anterior = None
    renovacion = 0.0
    mapa_rescate_iniciado = False

    movimientos = {
        "AVANZAR": (1,1,1,1),
        "RETROCEDER": (-1,-1,-1,-1),
        "DERECHA": (1,-1,-1,1),
        "IZQUIERDA": (-1,1,1,-1)
    }

    def enviar(comando, esperado):

        if motor.enviar(comando) != esperado:
            raise RuntimeError("ERROR RESCATE: "+comando)

    try:

        with motor.bloqueo_usb:
            enviar("STOP", "OK STOP")

        with bloqueo_rescate:

            if rescate["fase"] != "pendiente":
                return

        if not rescate_seguro():
            return

        # Arrancar Hector con motores detenidos.

        try:

            mapa_rescate_iniciado = True

            if solicitar_slam("mapa"):
                mostrar("MAPA RESCATE INICIANDO")
            else:
                mostrar("MAPA RESCATE NO DISPONIBLE")

        except Exception as error:

            mostrar("ERROR MAPA RESCATE: "+str(error))

        with bloqueo_rescate:

            if rescate["fase"] != "pendiente":
                return

            if not rescate_seguro():
                return

            rescate["fase"] = "activo"

        mostrar("RESCATE LISTO")

        while not cerrando.wait(0.025):

            with bloqueo_rescate:
                fase = rescate["fase"]

            if fase != "activo" or not rescate_seguro():
                break

            with motor.bloqueo_usb:

                orden = orden_rescate()

                if armado and orden != anterior:

                    enviar("STOP", "OK STOP")

                    armado = False
                    anterior = None

                if orden is None:
                    continue

                if not armado:

                    enviar("ARM", "OK ARM")

                    armado = True
                    anterior = orden
                    renovacion = 0.0

                if orden_rescate() != orden:

                    enviar("STOP", "OK STOP")

                    armado = False
                    anterior = None
                    continue

                ahora = time.monotonic()

                if ahora >= renovacion:

                    valores = tuple(
                        15*v for v in movimientos[orden]
                    )

                    enviar(
                        "M,{},{},{},{}".format(*valores),
                        "OK USB"
                    )

                    renovacion = ahora+0.10

    finally:

        actualizar_rescate(
            fase="cerrar",
            orden=None,
            vence=0.0
        )

        with motor.bloqueo_usb:
            enviar("STOP", "OK STOP")

        if mapa_rescate_iniciado:

            detener_slam("FIN DE MODO RESCATE")

        actualizar_rescate(
            fase="off",
            orden=None,
            video=0.0
        )

        mostrar("RESCATE CERRADO")


def comando_rescate(comando):

    partes = comando.split()

    if len(partes) < 2:
        return

    orden = partes[1]


    if orden == "PROTECCION":

        actualizar_rescate(
            sin_lidar=False,
            orden=None,
            vence=0.0
        )

        mostrar("RESCATE PROTECCION ACTIVA")
        return

    if orden == "INICIAR":

        if rescate_en_curso():
            return

        if (
            not PRUEBA_SEGUIMIENTO
            or habilitado
            or not vision_lista.is_set()
            or not consola_rescate_vigente()
            or motor.fallo
            or fallo_critico.is_set()
            or mantenimiento.is_set()
            or cerrando.is_set()
            or (
                motor.hilo is not None
                and motor.hilo.is_alive()
            )
        ):

            mostrar("RESCATE RECHAZADO")
            return

        detener_seguimiento(
            "ENTRADA A CONTROL MANUAL",
            parar_motor=True
        )

        if (
            not seguimiento_en_reposo.wait(1.5)
            or not rescate_seguro()
        ):
            mostrar("RESCATE RECHAZADO")
            return

        actualizar_rescate(
            fase="pendiente",
            orden=None,
            vence=0.0,
            video=0.0
        )

    elif orden == "SALIR":

        if rescate_en_curso():
            actualizar_rescate(
                fase="cerrar",
                orden=None,
                vence=0.0
            )
        else:
            mostrar("RESCATE CERRADO")

    elif orden == "STOP":

        actualizar_rescate(
            orden=None,
            vence=0.0
        )

    elif orden == "VIDEO" and len(partes)==3:

        try:

            t = float(partes[2])

            if 0 <= time.monotonic()-t <= 0.5:
                actualizar_rescate(video=t)

        except ValueError:
            pass


    elif orden == "MOVER" and len(partes) in (4,5):

        try:

            direccion = partes[2]
            t = float(partes[3])

            limite = (
                float(partes[4])
                if len(partes)==5
                else t+0.35
            )

            ahora = time.monotonic()

            if direccion not in (
                "AVANZAR", "RETROCEDER",
                "IZQUIERDA", "DERECHA"
            ):
                return

            if not 0 <= ahora-t <= 0.25:
                return

            if not ahora < limite <= t+0.350001:
                return

            with bloqueo_rescate:

                if rescate["fase"] == "activo":

                    rescate["orden"] = direccion
                    rescate["vence"] = limite

        except (ValueError,TypeError):
            pass



def supervisor_motorizado():
    armado = False
    ultima_orden = None
    ultima_renovacion = 0.0
    inicio = None
    anterior = None
    anunciada = None
    interrupcion_atendida = 0
    ultimo_aviso = fin_aviso

    DURACION_GIRO = 0.250
    ESTABILIZACION_GIRO = 0.050
    ESPERA_INVERSION = 0.600
    PWM_GIRO = 15

    GIROS = (
        "GIRAR IZQUIERDA",
        "GIRAR DERECHA"
    )

    DURACION_LINEAL = 0.450
    lineal_hasta = None
    giro_hasta = None
    esperar_frame = 0.0
    ultimo_sentido = None
    ultimo_fin_giro = 0.0

    candidato = None
    confirmaciones_giro = 0
    ultima_imagen_giro = 0.0

    estado_camara = {
        "ultima": 0.0,
        "frame": None,
        "moviendo": False
    }

    mostrar("CONTROL ANGULAR V6 ACTIVO")

    def detener():
        if motor.enviar("STOP") != "OK STOP":
            raise RuntimeError("ERROR STOP")

    try:
        while not cerrando.wait(0.025):

            if (
                (
                    "--panel-seguimiento" in sys.argv
                    or aux_disponible()
                )
                and rescate_en_curso()
            ):

                supervisor_rescate()

                armado = False
                ultima_orden = None
                inicio = None
                anunciada = None

                continue

            anunciada = anunciar_identidad(anunciada)
            with bloqueo_medido(motor.bloqueo_usb, "usb_supervisor"):
                if ultimo_aviso != fin_aviso:
                    ultimo_aviso = fin_aviso

                    if lineal_hasta is not None:
                        lineal_hasta = None
                        esperar_frame = time.monotonic() + 0.050

                    if giro_hasta is not None:
                        ultimo_fin_giro = time.monotonic()
                        esperar_frame = (
                            ultimo_fin_giro + ESTABILIZACION_GIRO
                        )

                    giro_hasta = None
                    candidato = None
                    confirmaciones_giro = 0
                    armado = False
                    ultima_orden = None
                accion, motivo, (interrupcion, causa) = estado_control(inicio)
                if interrupcion != interrupcion_atendida:
                    interrupcion_atendida = interrupcion
                    if causa is not None and accion in MOVIMIENTOS:
                        accion, motivo = "STOP", causa

                ahora = time.monotonic()

                if lineal_hasta is not None and accion in MOVIMIENTOS:
                    if ahora >= lineal_hasta or accion != ultima_orden:
                        accion = "STOP"
                        motivo = "DISTANCIA - REEVALUANDO"

                if giro_hasta is not None:

                    if accion in MOVIMIENTOS and (
                        ahora >= giro_hasta
                        or accion != ultima_orden
                    ):
                        accion = "STOP"
                        motivo = "GIRO - FRENADO"

                elif accion in MOVIMIENTOS:

                    with bloqueo_datos:
                        muestra = datos_vision
                        ancla = ancla_trackid_real

                    inversion = (
                        accion in GIROS
                        and ultimo_sentido is not None
                        and accion != ultimo_sentido
                    )

                    limite = esperar_frame

                    if inversion:
                        limite = max(
                            limite,
                            ultimo_fin_giro + ESPERA_INVERSION
                        )

                    if limite > 0 and (
                        ahora < limite
                        or muestra is None
                        or muestra[2] <= limite
                    ):
                        accion = "STOP"
                        motivo = "GIRO - ANALIZANDO"
                        candidato = None
                        confirmaciones_giro = 0

                    elif accion in GIROS:

                        if armado:
                            accion = "STOP"
                            motivo = "GIRO - FRENAR ANTES DE GIRAR"
                            candidato = None
                            confirmaciones_giro = 0

                        elif (
                            muestra is None
                            or ancla is None
                            or muestra[1] != accion
                            or muestra[2] != ancla[3]
                            or not 0 <= ahora-muestra[2] <= WATCHDOG_VISION
                        ):
                            accion = "STOP"
                            motivo = "GIRO - IMAGEN NO VALIDA"
                            candidato = None
                            confirmaciones_giro = 0

                        else:

                            clave = (accion, ancla[:3])
                            marca = muestra[2]

                            if (
                                candidato != clave
                                or marca-ultima_imagen_giro > 0.30
                            ):
                                candidato = clave
                                confirmaciones_giro = 1
                                ultima_imagen_giro = marca

                            elif marca > ultima_imagen_giro:
                                confirmaciones_giro += 1
                                ultima_imagen_giro = marca

                            necesarias = 3 if inversion else 2

                            if confirmaciones_giro < necesarias:
                                accion = "STOP"
                                motivo = "GIRO - CONFIRMANDO"

                            else:
                                candidato = None
                                confirmaciones_giro = 0
                                esperar_frame = 0.0

                    else:
                        candidato = None
                        confirmaciones_giro = 0
                        esperar_frame = 0.0

                else:
                    candidato = None
                    confirmaciones_giro = 0

                if accion in MOVIMIENTOS:
                    if armado and ultima_orden != accion:
                        detener()
                        armado = False

                    # Revalidar inmediatamente antes de cada comando, sin
                    # retener el bloqueo de vision durante una transaccion.
                    actual = estado_control(inicio)
                    if actual[0] != accion or actual[2][0] != interrupcion_atendida:
                        accion, motivo = "STOP", actual[2][1] if actual[2][0] != interrupcion_atendida else actual[1]
                    elif not armado:
                        if motor.enviar("ARM") != "OK ARM":
                            raise RuntimeError("ERROR ARM")
                        armado = True
                        ultima_renovacion = 0.0

                    if accion in MOVIMIENTOS:
                        actual = estado_control(inicio)
                        if actual[0] != accion or actual[2][0] != interrupcion_atendida:
                            accion, motivo = "STOP", actual[2][1] if actual[2][0] != interrupcion_atendida else actual[1]
                        elif (
                            giro_hasta is None
                            and time.monotonic() - ultima_renovacion >= 0.10
                        ):
                            if inicio is None:
                                inicio = time.monotonic()
                            pwm = (
                                motor.pwm if accion == "AVANZAR"
                                else PWM_SEGUIMIENTO
                            )

                            if accion in GIROS:
                                pwm = min(pwm, PWM_GIRO)

                            elif accion == "AVANZAR":
                                pwm = min(pwm, 15)

                            comando = "M,{},{},{},{}".format(
                                *(pwm * sentido for sentido in MOVIMIENTOS[accion])
                            )
                            if accion in GIROS:
                                giro_hasta = (
                                    time.monotonic() + DURACION_GIRO
                                )
                                ultimo_sentido = accion

                            elif (
                                accion in ("AVANZAR", "RETROCEDER")
                                and "--panel-seguimiento" not in sys.argv
                                and "--panel-voz" not in sys.argv
                                and aux_modo == "off"
                                and lineal_hasta is None
                            ):
                                lineal_hasta = (
                                    time.monotonic() + DURACION_LINEAL
                                )

                            if motor.enviar(comando) != "OK USB":
                                raise RuntimeError("ERROR ESP32")
                            if ultima_orden != accion:
                                print(
                                    "[TRACKING] MOTOR REAL | "
                                    "accion={} | PWM={} | comando={}".format(
                                        accion, pwm, comando
                                    ),
                                    flush=True
                                )

                            ultima_orden = accion
                            ultima_renovacion = time.monotonic()

                            if (
                                giro_hasta is not None
                                and ultima_renovacion >= giro_hasta
                            ):
                                accion = "STOP"
                                motivo = "GIRO - FRENADO"

                            elif (
                                lineal_hasta is not None
                                and ultima_renovacion >= lineal_hasta
                            ):
                                accion = "STOP"
                                motivo = "DISTANCIA - REEVALUANDO"

                if accion == "STOP" and armado:

                    parada_normal = (
                        "--panel-seguimiento" not in sys.argv
                        and aux_modo == "off"
                        and seguimiento_activo
                        and not cerrando.is_set()
                        and not fallo_critico.is_set()
                        and not mantenimiento.is_set()
                        and not motor.fallo
                        and motor.seguridad()
                        and motivo in (
                            "MANTENER POSICION",
                            "DISTANCIA - REEVALUANDO",
                            "GIRO - FRENADO",
                            "GIRO - FRENAR ANTES DE GIRAR"
                        )
                    )

                    if parada_normal:
                        if motor.enviar("MOTOR_STOP") != "OK MOTOR STOP":
                            raise RuntimeError("ERROR MOTOR STOP")
                    else:
                        detener()
                    armado = False
                    ultima_orden = None

                    if giro_hasta is not None:

                        ultimo_fin_giro = time.monotonic()
                        esperar_frame = (
                            ultimo_fin_giro + ESTABILIZACION_GIRO
                        )

                        giro_hasta = None
                        candidato = None
                        confirmaciones_giro = 0

                        mostrar("GIRO TERMINADO - ANALIZANDO")

                    elif lineal_hasta is not None:

                        lineal_hasta = None
                        esperar_frame = time.monotonic() + 0.050

                    elif motivo == "GIRO - FRENAR ANTES DE GIRAR":

                        esperar_frame = (
                            time.monotonic() + ESTABILIZACION_GIRO
                        )

            # YORK_CAMARA_SIMULTANEA_V2
            # Prioridad al supervisor de ruedas.
            if motor.bloqueo_usb.acquire(False):
                try:
                    actualizar_camara_auto(estado_camara)
                finally:
                    motor.bloqueo_usb.release()

            # RESELECCION AUTOMATICA MANUAL
            perdida_manual = (
                "--panel-seguimiento" in sys.argv
                and motivo in (
                    "RESELECCIONAR OBJETIVO",
                    "TRACKID MANUAL PERDIDO",
                    "TRACKID PERDIDO",
                    "WATCHDOG VISION",
                    "CONSOLA SIN RESPUESTA"
                )
            )

            cancelacion_manual = (
                "--panel-seguimiento" in sys.argv
                and (perdida_manual or motivo in CANCELACIONES)
            )

            if motivo in CANCELACIONES or perdida_manual:
                cancelar_desde_supervisor(motivo)
            with bloqueo_datos:
                if not seguimiento_activo and not armado:
                    inicio = None
                    seguimiento_en_reposo.set()

            if (
                cancelacion_manual
                and not armado
                and seguimiento_en_reposo.is_set()
                and not seguimiento_activo
                and not motor.fallo
                and not fallo_critico.is_set()
                and not cerrando.is_set()
            ):
                mostrar("PANEL SEGUIMIENTO DETENIDO")
                mostrar("LISTO PARA SELECCIONAR NUEVAMENTE")

            estado = accion, motivo
            if estado != anterior:
                print("[SUPERVISOR FISICO] {} | {}".format(*estado), flush=True)
                anterior = estado
    except Exception as error:
        motor.fallo = True
        detener_seguimiento("ERROR SUPERVISOR: " + str(error), parar_motor=True)
    finally:
        motor.detener()
        seguimiento_en_reposo.set()
        mostrar("SUPERVISOR MOTORIZADO DETENIDO")


def supervisor_simulado():
    anterior = None
    anunciada = None
    interrupcion_atendida = 0
    while not cerrando.wait(0.025):
        anunciada = anunciar_identidad(anunciada)
        try:
            accion, motivo, (interrupcion, causa) = estado_control()
            if interrupcion != interrupcion_atendida:
                interrupcion_atendida = interrupcion
                if causa is not None and accion in MOVIMIENTOS:
                    accion, motivo = "STOP", causa
        except Exception:
            accion, motivo = "STOP", "BLOQUEADO POR LIDAR"
        if motivo == "ERROR DE VISION":
            cancelar_desde_supervisor(motivo)
        with bloqueo_datos:
            if not seguimiento_activo:
                seguimiento_en_reposo.set()
        estado = accion, motivo
        if estado != anterior:
            print("[SUPERVISOR] {} | {}".format(*estado), flush=True)
            anterior = estado


ultimo_latido_manual = 0.0


def consola_manual_vigente():

    return (
        0 <= time.monotonic()-ultimo_latido_manual <= 0.8
    )


def leer_vision(proceso):
    global cuerpos_visibles, sin_cuerpo_desde
    try:
        for linea in proceso.stdout:
            if proceso is not proceso_vision:
                return
            texto = linea.strip()

            if "--panel-seguimiento" in sys.argv:

                if texto == "[VISION] MANUAL LISTO":
                    if not vision_lista.is_set():
                        vision_lista.set()
                        mostrar("TRACKER MANUAL PREPARADO")

                elif texto.startswith(
                    "[VISION] Persona: TRACKID_REAL "
                ):

                    recibir_trackid_manual(texto)

                elif texto.startswith(
                    "[VISION] BUSCANDO OBJETIVO "
                ):

                    recibir_estado_vision(texto)

                elif texto.startswith("MANUAL "):

                    mostrar(texto)

                elif texto and not (
                    "[tracker]" in texto.lower()
                    and "updated track" in texto.lower()
                ):

                    mostrar("[CAMARA] " + texto)

                continue
            recibir_estado_vision(texto)
            if texto.startswith(("[VISION] MOTIVO ", "[VISION] FPS ")):
                partes = texto.split(" ", 3)
                with bloqueo_datos:
                    vigente = seguimiento_activo and partes[2] == sesion_vision
                if vigente:
                    with bloqueo_datos:
                        if seguimiento_activo and partes[2] == sesion_vision:
                            if partes[1] == "MOTIVO":
                                dato = re.search(r"cuerpos=(\\d+)", partes[3])
                                if dato:
                                    cuerpos_visibles = int(dato.group(1))
                                    if cuerpos_visibles == 0:
                                        sin_cuerpo_desde = time.monotonic()
                                    else:
                                        sin_cuerpo_desde = None

                    mostrar("[CAMARA] [VISION] {} {}".format(partes[1], partes[3]))
            elif texto and not texto.startswith("[VISION] Persona:"):
                mostrar("[CAMARA] " + texto)
            if texto == "[VISION] SEGUIMIENTO LISTO":
                vision_lista.set()
    finally:
        if proceso is proceso_vision:
            vision_lista.clear()
            mostrar("PROCESO DE VISION FINALIZADO: {}".format(proceso.poll()))
            if not cerrando.is_set() and not mantenimiento.is_set():
                proteger_ante_desconexion("CAMARA O PROCESO DE VISION")



def precargar_vision():

    global proceso_vision

    vision_lista.clear()

    mostrar("PRECARGANDO INTELIGENCIA ARTIFICIAL")

    proceso_vision = subprocess.Popen(
        [
            # Reservar prioridad relativa para la parada por voz cuando
            # compiten CPU, CUDA y sus hilos auxiliares en el perfil 5 W.
            "nice", "-n", "3",
            sys.executable,
            "-u",
            os.path.join(
                RUTA,
                ("vision_demostracion_york.py" if "--panel-seguimiento" in sys.argv else '/home/robot-york/Desktop/YORK CONTROL CENTER/YORK_APP/vision_tracker_real.py')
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

        if cerrando.is_set():
            raise RuntimeError("CIERRE DURANTE PRECARGA")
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

    if (
        aux_modo == "voz"
        and parada_auxiliar.is_set()
    ):
        return

    global cuerpos_visibles, sin_cuerpo_desde
    global seguimiento_activo, inicio_seguimiento, datos_vision, vision_activada
    global identidad_objetivo, identidad_confirmada, identidad_perdida
    global ultimo_tiempo_vision, fallos_identidad, motivo_interrupcion, error_vision
    global usuarios_admitidos, sesion_vision, reconfirmacion

    if habilitado:
        mostrar("SEGUIMIENTO SOLO EN SIMULACION")
        return
    if not vision_lista.is_set():
        mostrar("VISION NO DISPONIBLE")
        return

    admitidos = {
        nombres[0] for nombres in usuarios_por_nombre().values() if len(nombres) == 1
    } if objetivo is None else set()
    with bloqueo_vision:
        with bloqueo_datos:
            if seguimiento_activo or not seguimiento_en_reposo.is_set():
                mostrar("SEGUIMIENTO ACTIVO O DETENIENDOSE")
                return
            identidad_objetivo = objetivo
            usuarios_admitidos = admitidos
            cuerpos_visibles = None
            sin_cuerpo_desde = None
            identidad_confirmada = False
            identidad_perdida = False
            fallos_identidad = 0
            error_vision = None
            reconfirmacion = False
            token = uuid.uuid4().hex
            sesion_vision = token
            motivo_interrupcion = None
            ultimo_tiempo_vision = None
            vision_activada = False
            inicio_seguimiento = time.monotonic()
            datos_vision = None
            seguimiento_en_reposo.clear()
            seguimiento_activo = True
        enviado = enviar_vision("ACTIVAR {} {}".format(token, json.dumps(objetivo)))
        if not enviado:
            with bloqueo_datos:
                seguimiento_activo = False
                seguimiento_en_reposo.set()

    if enviado:
        mostrar("BUSCANDO: " + (objetivo or "PERSONA REGISTRADA"))
    else:
        mostrar("SEGUIMIENTO CANCELADO: ERROR DE COMUNICACION CON VISION")


def detener_seguimiento(motivo, parar_motor=False):
    cancelar_giro_pendiente()
    global seguimiento_activo, datos_vision, vision_activada, sesion_vision

    with bloqueo_datos:
        activo = seguimiento_activo
        token = sesion_vision
        sesion_vision = None
        seguimiento_activo = False
        datos_vision = None
        vision_activada = False

    if parar_motor:
        parada_prioritaria()

    if activo:
        mostrar("SEGUIMIENTO CANCELADO: " + motivo)
        with bloqueo_vision:
            if token is not None:
                enviar_vision("PAUSAR " + token)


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


giro_pendiente = None
bloqueo_giro_pendiente = threading.RLock()


def cancelar_giro_pendiente():
    global giro_pendiente

    with bloqueo_giro_pendiente:
        if giro_pendiente is not None:
            giro_pendiente.set()
            giro_pendiente = None


def solicitar_slam(modo):
    global modo_slam, limite_slam, orientacion_lista
    with bloqueo_slam:
        if cerrando.is_set():
            return False
        if modo_slam is not None and angular.en_ejecucion():
            if modo == "mapa" and modo_slam != "mapa":
                modo_slam = "mapa"
                if orientacion_lista:
                    limite_slam = None
            return True
        if motor.hilo is not None and motor.hilo.is_alive():
            mostrar("BLOQUEADO: MOVIMIENTO AUN ACTIVO")
            return False
        try:
            angular.iniciar(con_hector=True)
        except Exception as error:
            detener_slam("ERROR DE ARRANQUE")
            mostrar("ERROR HECTOR: " + str(error))
            return False
        modo_slam = modo
        orientacion_lista = False
        limite_slam = time.monotonic() + 20
        if modo == "mapa":
            limite_slam = max(limite_slam, time.monotonic()+60)
        mostrar("HECTOR: INICIANDO")
        return True


def detener_slam(motivo):
    cancelar_giro_pendiente()
    global modo_slam, limite_slam, orientacion_lista, hilo_giro_slam
    with bloqueo_slam:
        anterior = modo_slam
        modo_slam = None
        limite_slam = None
        orientacion_lista = False
        hilo_giro_slam = None
        try:
            angular.detener()
        except Exception as error:
            mostrar("ERROR CIERRE HECTOR: " + str(error))
        if anterior is not None:
            mostrar("HECTOR: APAGADO - " + motivo)


def revisar_slam():
    global orientacion_lista, limite_slam, hilo_giro_slam
    with bloqueo_slam:
        if modo_slam is None:
            return

        if fallo_critico.is_set() or mantenimiento.is_set():
            detener_slam("PROTECCION DEL SISTEMA")
            return

        if not angular.en_ejecucion():
            detener_slam("FALLO DE HECTOR O DEL PUENTE DE ORIENTACION")
            return
        if hilo_giro_slam is not None and not hilo_giro_slam.is_alive():
            if MODO_AUTONOMO or habilitado:
                hilo_giro_slam = None
                mostrar("HECTOR: GIRO FINALIZADO")
            else:
                detener_slam("GIRO FINALIZADO")
                return

        ahora = time.monotonic()
        orientacion = angular.consultar()
        if orientacion is not None and not orientacion_lista:
            orientacion_lista = True
            limite_slam = (
                ahora + 20
                if modo_slam == "giro"
                and not (MODO_AUTONOMO or habilitado)
                else None
            )
            mostrar("HECTOR: ORIENTACION DISPONIBLE")
        elif orientacion is None and orientacion_lista:
            orientacion_lista = False
            if limite_slam is None:
                limite_slam = ahora + 20
            mostrar("HECTOR: SIN ORIENTACION VALIDA")

        if (
            limite_slam is not None and ahora >= limite_slam
            and hilo_giro_slam is None
        ):
            detener_slam("TIEMPO DE ESPERA DE ORIENTACION O GIRO AGOTADO")


def informar_bloqueo_lidar(distancia, angulo, edad_scan, edad_recepcion):
    def con_unidad(valor, unidad):
        return "{} {}".format(valor, unidad) if valor != "None" and valor is not None else "sin datos"
    mensaje = "LIDAR BLOQUEO | minima={} | angulo /scan={} | edad scan={} | edad recepcion={}".format(
        con_unidad(distancia, "m"), con_unidad(angulo, "grados"),
        con_unidad(edad_scan, "s"), con_unidad(edad_recepcion, "s")
    )
    try:
        bloqueos_lidar.put_nowait(mensaje)
    except queue.Full:
        pass


def vigilar_ros():
    anterior_lidar = None
    lidar_preparado = False
    camara_preparada = os.path.exists("/dev/video0")
    while not cerrando.wait(0.1):
        estado, _ = lidar.consultar()
        if estado in ("DESPEJADO", "BLOQUEADO"):
            lidar_preparado = True
        elif lidar_preparado and estado in ("DESCONECTADO", "ERROR"):
            proteger_ante_desconexion("LIDAR DE SEGURIDAD")
        if os.path.exists("/dev/video0"):
            camara_preparada = True
        elif camara_preparada and not mantenimiento.is_set():
            proteger_ante_desconexion("CAMARA USB")
        if esp32.conexion is not None and not os.path.exists(esp32.puerto):
            proteger_ante_desconexion("ESP32 CFV2")
        if estado != anterior_lidar:
            mostrar("LIDAR SEGURIDAD: " + estado)
            anterior_lidar = estado
            # YORK_PITIDO_OBSTACULO_CONFIGURABLE
            if estado == "BLOQUEADO":
                from configuracion_york import cargar_ajustes
                if cargar_ajustes().get("pitido_obstaculo", False):
                    aviso_general(2)
        try:
            while True:
                mostrar(bloqueos_lidar.get_nowait())
        except queue.Empty:
            pass
        revisar_slam()


def iniciar_giro_orientado(objetivo):
    global giro_pendiente

    cancelar_giro_pendiente()

    with bloqueo_slam:

        if motor.hilo is not None and motor.hilo.is_alive():
            mostrar("DETEN PRIMERO EL MOVIMIENTO")
            return

        if not solicitar_slam("giro"):
            return

        if angular.consultar() is None:
            mostrar("GIRO PENDIENTE: PREPARANDO ORIENTACION")

        solicitud = threading.Event()

        with bloqueo_giro_pendiente:
            giro_pendiente = solicitud

        threading.Thread(
            target=ejecutar_giro_pendiente,
            args=(objetivo, solicitud),
            daemon=True
        ).start()


def ejecutar_giro_pendiente(objetivo, solicitud):

    global giro_pendiente, hilo_giro_slam

    limite = time.monotonic() + 10.0

    try:

        while not solicitud.is_set():

            if cerrando.is_set():
                return

            if time.monotonic() >= limite:
                mostrar("GIRO CANCELADO: ORIENTACION NO DISPONIBLE")
                return

            if angular.consultar() is not None:

                with bloqueo_ordenes, bloqueo_slam:

                    if angular.consultar() is None:
                        continue

                    with motor.bloqueo_usb:
                        with bloqueo_giro_pendiente:

                            if (
                                solicitud.is_set()
                                or giro_pendiente is not solicitud
                                or time.monotonic() >= limite
                                or cerrando.is_set()
                                or fallo_critico.is_set()
                                or mantenimiento.is_set()
                                or descansando
                                or seguimiento_activo
                                or motor.fallo
                                or not (habilitado or MODO_AUTONOMO)
                                or proceso_voz is None
                                or proceso_voz.poll() is not None
                            ):
                                return

                            if motor.hilo is not None and motor.hilo.is_alive():
                                mostrar("GIRO CANCELADO: MOTOR OCUPADO")
                                return

                            if not motor.seguridad():
                                mostrar("GIRO CANCELADO: BLOQUEADO POR LIDAR")
                                return

                            if angular.consultar() is None:
                                continue

                            respuesta = motor.iniciar("GIRAR", objetivo)

                            if respuesta == "MOVIMIENTO SOLICITADO: GIRAR" and modo_slam == "giro":
                                hilo_giro_slam = motor.hilo

                            mostrar(respuesta)
                            return

            solicitud.wait(0.05)

    finally:

        with bloqueo_giro_pendiente:
            if giro_pendiente is solicitud:
                giro_pendiente = None


def procesar_orden(texto):
    with bloqueo_ordenes:
        ejecutar_orden(texto)


# CANTO_YORK_INSTALADO
canto_token_york = 0



# YORK_SERVO_INDEPENDIENTE_V2

def ejecutar_camara_voz(accion, objetivo):

    if (
        cerrando.is_set()
        or mantenimiento.is_set()
        or fallo_critico.is_set()
        or motor.fallo
        or descansando
    ):
        mostrar("CAMARA: CONTROL INHIBIDO")
        return

    if esp32.conexion is None:
        mostrar("CAMARA: CFV2 DESCONECTADA")
        return

    try:

        with motor.bloqueo_usb:

            respuesta = motor.enviar("SERVO_STATUS")

            partes = (respuesta or "").split(",")

            if len(partes) != 5 or partes[0] != "SERVO_STATUS":
                mostrar("CAMARA: RESPUESTA INVALIDA")
                return

            actual = int(partes[1])
            destino_anterior = int(partes[2])

            if not (0 <= actual <= 105 and 0 <= destino_anterior <= 105):
                mostrar("CAMARA: POSICION INVALIDA")
                return

            if accion == "CAMARA_RELATIVA":
                destino = destino_anterior + int(objetivo)
            else:
                destino = int(objetivo)

            destino = max(0, min(105, destino))

            respuesta = motor.enviar(
                "SERVO,{}".format(destino)
            )

            if respuesta != "OK SERVO,{}".format(destino):
                mostrar("CAMARA: ERROR DE COMUNICACION")
                return

        mostrar(
            "CAMARA: DESTINO {:.1f} GRADOS".format(
                destino / 2.0
            )
        )

    except Exception as error:
        mostrar("CAMARA ERROR: " + str(error))


def ejecutar_orden(texto, objetivo_panel=None, conservar_slam=False):
    global canto_token_york

    accion_camara, objetivo_camara = interpretar(texto)

    if (
        accion_camara in ("CAMARA_RELATIVA", "CAMARA_ABSOLUTA")
        and objetivo_panel is None
        and aux_modo == "off"
        and "--panel-seguimiento" not in sys.argv
    ):
        ejecutar_camara_voz(accion_camara, objetivo_camara)
        aviso_general(1)
        return

    canto_token_york += 1

    cancelar_giro_pendiente()

    global descansando

    accion, objetivo = interpretar(texto)

    # YORK_VOZ_INDEPENDIENTE

    if "--panel-voz" in sys.argv:

        permitidas = (
            "AVANZAR",
            "RETROCEDER",
            "GIRAR",
            "DETENER",
            "MAPEAR"
        )

        if accion not in permitidas:

            mostrar(
                "CONTROL POR VOZ: "
                "SOLO MOVIMIENTO Y MAPEO"
            )

            return

    if (
        aux_modo == "voz"
        and objetivo_panel is not None
        and aux_vigente()
        and not parada_auxiliar.is_set()
    ):

        accion = "SEGUIR_USUARIO"
        objetivo = objetivo_panel

    if (
        aux_modo == "voz"
        and parada_auxiliar.is_set()
        and accion != "DETENER"
    ):
        return

    # El panel visual solo permite seguir al usuario
    # seleccionado y acepta siempre la orden de parada.

    if "--panel-seguimiento" in sys.argv:

        if objetivo_panel is not None:

            accion = "SEGUIR"
            objetivo = objetivo_panel

        elif accion != "DETENER":

            mostrar(
                "PANEL SEGUIMIENTO: "
                "UTILIZA EL SELECTOR DE PERSONAS"
            )

            return


    mostrar("INSTRUCCION: " + texto)

    if accion and accion != "DETENER":
        aviso_general(1)


    if accion == "DETENER":

        detener_seguimiento("ORDEN DE PARADA", parar_motor=True)

        with bloqueo_slam:
            if not conservar_slam and (
                not (MODO_AUTONOMO or habilitado)
                or modo_slam != "giro"
                or fallo_critico.is_set()
                or mantenimiento.is_set()
                or cerrando.is_set()
            ):
                detener_slam("ORDEN DE PARADA")

        return

    if fallo_critico.is_set() or mantenimiento.is_set() or cerrando.is_set():
        mostrar("CONTROL INHIBIDO: MANTENIMIENTO O FALLO CRITICO")
        return

    if accion == "DESCANSAR":

        detener_seguimiento("ORDEN DE DESCANSO", parar_motor=True)
        descansando = True
        detener_slam("REPOSO")

        mostrar("DESCANSANDO")
        return

    if accion == "DESPERTAR":

        descansando = False

        mostrar("ESPERANDO INSTRUCCIONES")
        return

    if descansando:

        mostrar("YORK ESTA DESCANSANDO")
        return

    if accion == "MAPEAR":
        detener_seguimiento("INICIO DE MAPEO", parar_motor=True)
        if motor.hilo is not None and motor.hilo.is_alive() and not esperar_motor_manual():
            return
        if solicitar_slam("mapa"):
            mostrar("MAPEO SOLICITADO")
        return

    if accion in ("SEGUIR", "SEGUIR_USUARIO"):

        if seguimiento_activo:

            # Cambio de objetivo exclusivamente en simulacion.
            if PRUEBA_SEGUIMIENTO or habilitado or MODO_AUTONOMO:
                mostrar("SEGUIMIENTO YA ACTIVO")
                return

            if not isinstance(objetivo, str) or not objetivo.strip():
                mostrar("SEGUIMIENTO YA ACTIVO")
                return

            with bloqueo_datos:
                anterior_objetivo = identidad_objetivo

            if (
                isinstance(anterior_objetivo, str)
                and anterior_objetivo.casefold() == objetivo.casefold()
            ):
                mostrar("YA SIGUIENDO A: " + objetivo)
                return

            mostrar("CAMBIO DE OBJETIVO: " + objetivo)

            detener_seguimiento(
                "CAMBIO DE OBJETIVO",
                parar_motor=True
            )

            if not seguimiento_en_reposo.wait(1):
                mostrar("CAMBIO CANCELADO: SEGUIMIENTO NO FINALIZADO")
                return

            if (
                seguimiento_activo
                or fallo_critico.is_set()
                or mantenimiento.is_set()
                or cerrando.is_set()
                or not vision_lista.is_set()
                or proceso_voz is None
                or proceso_voz.poll() is not None
            ):
                mostrar("CAMBIO DE OBJETIVO CANCELADO")
                return

            mostrar("NUEVO OBJETIVO: " + objetivo)

        if habilitado or not vision_lista.is_set():
            iniciar_seguimiento(objetivo)
            return
        if not esperar_motor_manual():
            return
        if not seguimiento_en_reposo.wait(1):
            mostrar("SEGUIMIENTO NO FINALIZADO")
            return

        # Conservar la orientacion ya preparada.
        with bloqueo_slam:

            conservar_orientacion = (
                os.environ.get("YORK_HECTOR_CALIENTE", "1") == "1"
                and modo_slam == "giro"
                and angular.en_ejecucion()
                and angular.consultar() is not None
            )

            if conservar_orientacion:
                mostrar("ORIENTACION PREPARADA PARA GIROS")
            else:
                with bloqueo_slam:
                    if (
                        os.environ.get("YORK_HECTOR_CALIENTE", "1") == "1"
                        and modo_slam in ("mapa", "giro")
                        and angular.en_ejecucion()
                        and not fallo_critico.is_set()
                        and not mantenimiento.is_set()
                        and not cerrando.is_set()
                    ):
                        mostrar("HECTOR: MAPA CONSERVADO DURANTE SEGUIMIENTO")
                    else:
                        detener_slam("INICIO DE SEGUIMIENTO VISUAL")

        iniciar_seguimiento(objetivo)
        return

    if accion in (
        "AVANZAR", "RETROCEDER", "GIRAR",
        "SALUDAR", "LADRAR"
    ):

        detener_seguimiento("NUEVA ORDEN: " + accion)

    if accion == "CANTAR":

        detener_seguimiento(
            "ORDEN DE CANTO",
            parar_motor=True
        )

        motor.detener()

        if not seguimiento_en_reposo.wait(1):
            return

        if motor.fallo or fallo_critico.is_set():
            return

        efecto = efecto_sonoro(texto) or "CANTO"

        mensajes_sonidos = {
            "CANTO": "YORK ESTA CANTANDO",
            "INSULTA": "YORK ESTA INSULTANDO",
            "AUTODESTRUCCION": "AUTODESTRUCCION SIMULADA"
        }

        mostrar(
            mensajes_sonidos.get(
                efecto, "YORK ESTA " + efecto
            )
        )

        try:
            avisos.put_nowait((efecto, canto_token_york))
        except queue.Full:
            mostrar("COLA DE SONIDOS OCUPADA")

        return

    if accion == "SALUDAR":

        motor.detener()

        avisar(1)

        return

    if accion == "LADRAR":

        motor.detener()

        avisar(2)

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

        if (
            aux_modo == "voz"
            and parada_auxiliar.is_set()
        ):
            return

        if orden == "GIRAR":
            iniciar_giro_orientado(objetivo)
        else:
            with motor.bloqueo_usb:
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


def proteger_ante_desconexion(componente):
    if cerrando.is_set() or fallo_critico.is_set():
        return
    fallo_critico.set()
    motivo = "DESCONEXION CRITICA: " + componente
    detener_seguimiento(motivo, parar_motor=True)
    mostrar(motivo)


def leer_voz(proceso):
    for linea in proceso.stdout:
        if proceso is not proceso_voz:
            return
        texto = linea.strip()
        if "Escuchando instrucciones" in texto:
            voz_lista.set()
            if not mantenimiento.is_set():
                mostrar("YORK LISTO")
                avisar(1)
        elif texto.startswith("AUX AUDIO "):

            if aux_disponible():
                aux_confirmar_audio(texto)

        elif texto.startswith("YORK escucho:"):

            with bloqueo_ordenes:

                if proceso is not proceso_voz:
                    continue

                frase = texto.split(":",1)[1].strip()
                accion, _ = interpretar(frase)

                if aux_disponible():

                    if aux_modo == "manual":

                        if accion in (
                            "DETENER", "MODO_AUTONOMO"
                        ):
                            bloquear_manual_por_voz()

                            print(
                                "YORK_VOLVER_AUTONOMO",
                                flush=True
                            )

                        continue

                    if aux_modo == "off":

                        if accion == "MODO_MANUAL":
                            if (
                                not cerrando.is_set()
                                and not mantenimiento.is_set()
                                and not fallo_critico.is_set()
                                and not motor.fallo
                            ):
                                ejecutar_orden(
                                    "york para",
                                    conservar_slam=True
                                )
                                print(
                                    "YORK_CAMBIO_MODO_MANUAL",
                                    flush=True
                                )
                            continue

                        if accion == "MODO_AUTONOMO":
                            continue

                if aux_modo == "off":
                    procesar_orden(frase)

        elif texto.startswith(("DIAGNOSTICO PARADA:", "[AUDIO]", "[VOZ] EFECTO")):
            mostrar(texto)


def activar_voz():
    global proceso_voz
    voz_lista.clear()
    proceso_voz = iniciar_voz()
    threading.Thread(target=leer_voz, args=(proceso_voz,), daemon=True).start()


def esperar_voz():
    limite = time.monotonic() + 30
    while not voz_lista.wait(0.1):
        if cerrando.is_set() or proceso_voz is None or proceso_voz.poll() is not None:
            return False
        if time.monotonic() >= limite:
            return False
    return True


def cerrar_voz():
    global proceso_voz
    proceso = proceso_voz
    proceso_voz = None
    voz_lista.clear()
    if proceso is not None:
        lidar.cerrar_proceso(proceso)


def vigilar_voz():
    while not cerrando.wait(0.05):
        proceso = proceso_voz
        if mantenimiento.is_set() or proceso is None:
            continue
        if proceso.poll() is not None or not os.path.exists("/proc/asound/C920"):
            proteger_ante_desconexion("MICROFONO O RECONOCIMIENTO DE VOZ")
            detener_slam("VOZ DESCONECTADA")
            mostrar("RECONOCIMIENTO DE VOZ DESCONECTADO")
            return


def entrar_mantenimiento():
    with bloqueo_ordenes:
        if cerrando.is_set() or fallo_critico.is_set():
            mostrar("REGISTRO RECHAZADO: CONTROL INHIBIDO")
            return False
        if (
            seguimiento_activo or not seguimiento_en_reposo.is_set()
            or (motor.hilo is not None and motor.hilo.is_alive())
        ):
            mostrar("REGISTRO RECHAZADO: DETEN EL SEGUIMIENTO Y EL MOVIMIENTO")
            return False
        mantenimiento.set()

    try:
        with motor.bloqueo_usb:
            if motor.enviar("STOP") != "OK STOP":
                raise RuntimeError("STOP NO CONFIRMADO")
    except (OSError, RuntimeError) as error:
        mantenimiento.clear()
        proteger_ante_desconexion("ESP32: " + str(error))
        mostrar("REGISTRO RECHAZADO: " + str(error))
        return False
    return True



def esperar_dispositivos_recarga():

    limite = time.monotonic()+12
    estable = None

    while not cerrando.is_set():

        if fallo_critico.is_set():
            raise RuntimeError("SEGURIDAD ACTIVA")

        disponibles = (
            os.path.exists("/dev/video0")
            and os.path.exists("/proc/asound/C920")
        )

        if disponibles:

            if estable is None:
                estable = time.monotonic()

            elif time.monotonic()-estable >= 1.0:
                return

        else:

            estable = None

        if time.monotonic() >= limite:

            raise RuntimeError(
                "CAMARA O MICROFONO NO DISPONIBLE"
            )

        cerrando.wait(0.2)

    raise RuntimeError("CIERRE SOLICITADO")



def preparar_mapa_recargado():

    if (
        MODO_AUTONOMO
        and "--panel-seguimiento" not in sys.argv
        and "--panel-voz" not in sys.argv
        and not cerrando.is_set()
        and not fallo_critico.is_set()
        and not mantenimiento.is_set()
        and not motor.fallo
    ):

        with bloqueo_slam:

            if (
                modo_slam == "mapa"
                and angular.en_ejecucion()
            ):
                return

            mostrar("PRECARGANDO MAPA Y ORIENTACION")

            if not solicitar_slam("mapa"):

                mostrar(
                    "HECTOR: MAPA NO DISPONIBLE"
                )


def gestionar_registro(comando):

    with bloqueo_recarga:

        if not entrar_mantenimiento():
            return

        if comando == "ABRIR_REGISTRO":

            try:

                cerrar_vision()
                mostrar("REGISTRO DISPONIBLE")

            except Exception as error:

                mantenimiento.clear()

                mostrar(
                    "REGISTRO RECHAZADO: "+str(error)
                )

            return

        recarga_correcta = False

        mostrar("RECARGANDO USUARIOS")

        try:

            cerrar_voz()
            cerrar_vision()

            mostrar("COMPROBANDO CAMARA Y MICROFONO")

            esperar_dispositivos_recarga()

            necesita_vision = (
                not habilitado
                and (
                    usuarios_por_nombre()
                    or "--panel-seguimiento" in sys.argv
                )
            )

            if necesita_vision:

                for intento in range(2):

                    esperar_dispositivos_recarga()

                    mostrar(
                        "CARGANDO VISION: INTENTO {}/2"
                        .format(intento+1)
                    )

                    try:

                        precargar_vision()

                        if (
                            proceso_vision is None
                            or proceso_vision.poll() is not None
                            or not vision_lista.is_set()
                        ):

                            raise RuntimeError(
                                "VISION NO DISPONIBLE"
                            )

                        break

                    except Exception as error:

                        cerrar_vision()

                        if (
                            intento==1
                            or cerrando.is_set()
                            or fallo_critico.is_set()
                            or "AGOTADO" in str(error)
                        ):
                            raise

                        mostrar(
                            "REINTENTANDO CARGA DE VISION"
                        )

                        cerrando.wait(1.5)

            elif not habilitado:

                mostrar(
                    "VISION EN ESPERA: "
                    "NO HAY USUARIOS REGISTRADOS"
                )

            esperar_dispositivos_recarga()

            mostrar("RESTAURANDO RECONOCIMIENTO DE VOZ")

            activar_voz()

            if not esperar_voz():

                raise RuntimeError(
                    "VOZ NO CONFIRMO LA RECARGA"
                )

            # Confirmar que los procesos siguen activos.

            if cerrando.wait(1.0):
                raise RuntimeError("CIERRE SOLICITADO")

            if (
                proceso_voz is None
                or proceso_voz.poll() is not None
                or not voz_lista.is_set()
            ):

                raise RuntimeError(
                    "RECONOCIMIENTO DE VOZ NO DISPONIBLE"
                )

            if necesita_vision and (
                proceso_vision is None
                or proceso_vision.poll() is not None
                or not vision_lista.is_set()
            ):

                raise RuntimeError(
                    "VISION DESCONECTADA DURANTE RECARGA"
                )

            if fallo_critico.is_set():
                raise RuntimeError("SEGURIDAD ACTIVA")

            recarga_correcta = True
            mostrar("USUARIOS RECARGADOS")

        except Exception as error:

            mostrar(
                "ERROR RECARGA USUARIOS: "+str(error)
            )

            if not cerrando.is_set():

                proteger_ante_desconexion(
                    "RECARGA DE USUARIOS"
                )

            try:
                cerrar_vision()
            finally:
                cerrar_voz()

            mostrar(
                "RECARGA FALLIDA: REINICIA YORK"
            )

        finally:

            mantenimiento.clear()

        if recarga_correcta:
            preparar_mapa_recargado()



aux_modo = "off"
aux_pausado = False
aux_token = None
aux_latido = 0.0

# YORK_MANUAL_INTERNO_VOZ

aux_parada_voz = threading.Event()
aux_ultimo_mov = 0.0
aux_regreso_manual = False

def bloquear_manual_por_voz():

    aux_parada_voz.set()
    motor.cancelar.set()

    actualizar_rescate(
        orden=None,
        vence=0.0
    )

    comando_rescate("PANEL_RESCATE STOP")


def avisos_modo_manual(token):

    siguiente = time.monotonic() + 1.0
    restantes = 2

    while not cerrando.wait(0.05):

        if aux_token != token or aux_modo != "manual":
            return

        ahora = time.monotonic()

        if (
            not aux_vigente()
            or aux_parada_voz.is_set()
            or ahora - aux_ultimo_mov < 0.8
        ):
            restantes = 2
            siguiente = ahora + 0.1
            continue

        if ahora < siguiente:
            continue

        if not motor.bloqueo_usb.acquire(False):
            continue

        error = False

        try:
            if (
                aux_vigente()
                and aux_modo == "manual"
                and not aux_parada_voz.is_set()
                and time.monotonic()-aux_ultimo_mov >= 0.8
                and (
                    motor.hilo is None
                    or not motor.hilo.is_alive()
                )
            ):
                if motor.enviar("BEEP") != "OK BEEP":
                    raise RuntimeError("BEEP SIN CONFIRMACION")

                restantes -= 1

                if restantes == 0:
                    restantes = 2
                    siguiente = ahora + 1.75
                else:
                    siguiente = ahora + 0.25

        except Exception:
            error = True
            motor.fallo = True
            motor.cancelar.set()

        finally:
            motor.bloqueo_usb.release()

        if error:
            actualizar_rescate(orden=None, vence=0.0)
            motor.detener()
            mostrar("AUX ERROR: FALLO BUZZER")
            return


aux_ordenes = {
    "seguir": "york sigueme",
    "avanzar": "york avanza",
    "retroceder": "york retrocede",
    "izquierda": "york izquierda",
    "derecha": "york derecha",
    "saludar": "hola york",
    "ladrar": "york ladra",
    "cantar": "york canta",
    "insultar": "york insulta",
    "feliz": "york feliz",
    "triste": "york triste",
    "enojado": "york enojado",
    "asustado": "york asustado",
    "cansado": "york cansado",
    "autodestruccion": "york autodestruccion",
    "mapear": "york mapea",
    "descansar": "york descansa",
    "despertar": "york despierta",
    "parar": "york para"
}


def aux_disponible():

    return (
        MODO_AUTONOMO
        and "--panel-seguimiento" not in sys.argv
        and bool(os.environ.get("YORK_MONITOR"))
    )


def aux_vigente():

    return (
        aux_disponible()
        and aux_modo in ("manual","voz")
        and aux_pausado
        and 0 <= time.monotonic()-aux_latido <= 0.8
        and not cerrando.is_set()
        and not fallo_critico.is_set()
        and not mantenimiento.is_set()
        and not motor.fallo
        and proceso_voz is not None
        and proceso_voz.poll() is None
    )


def consola_rescate_vigente():

    if aux_disponible():
        return aux_modo=="manual" and aux_vigente()

    return consola_manual_vigente()


def aux_solicitar_audio(modo):

    global aux_token

    aux_token = os.urandom(12).hex()

    ruta_aux = os.environ["YORK_AUX_AUDIO"]

    with open(ruta_aux+".tmp", "w") as f:
        f.write(modo+" "+aux_token)

    os.replace(ruta_aux+".tmp", ruta_aux)


def aux_detener(conservar_slam=False):

    comando_rescate("PANEL_RESCATE SALIR")

    ejecutar_orden(
        "york para",
        conservar_slam=conservar_slam
    )


def aux_vigilar(token):

    global aux_modo, aux_pausado

    while not cerrando.wait(0.05):

        if (
            aux_token != token
            or aux_modo not in ("manual","voz")
        ):
            return

        if time.monotonic()-aux_latido > 0.8:

            motor.cancelar.set()

            actualizar_rescate(
                orden=None,
                vence=0.0
            )

            if aux_modo == "voz":
                pedir_parada_auxiliar()

            with bloqueo_ordenes:

                if (
                    aux_token == token
                    and aux_modo in ("manual","voz")
                    and time.monotonic()-aux_latido > 0.8
                ):

                    aux_modo = "bloqueado"
                    aux_pausado = False

                    aux_detener()

                    mostrar("AUX ERROR: CONSOLA SIN RESPUESTA")

            return


def aux_confirmar_audio(texto):

    global aux_modo, aux_pausado

    partes = texto.split()

    if len(partes)!=4:
        return

    with bloqueo_ordenes:

        if partes[3]!=aux_token:
            return

        if (
            partes[2]=="PAUSA"
            and aux_modo in ("manual","voz")
        ):

            aux_pausado = True
            mostrar("AUX LISTO "+aux_modo)

        elif partes[2]=="ESCUCHA" and aux_modo=="manual":

            aux_pausado = True
            mostrar("AUX LISTO manual")

        elif partes[2]=="ESCUCHA" and aux_modo=="cerrando":

            if aux_regreso_manual:

                try:
                    with motor.bloqueo_usb:

                        if (
                            motor.fallo
                            or fallo_critico.is_set()
                            or mantenimiento.is_set()
                            or cerrando.is_set()
                            or not voz_lista.is_set()
                        ):
                            raise RuntimeError(
                                "SISTEMA NO DISPONIBLE"
                            )

                        if motor.enviar("STOP") != "OK STOP":
                            raise RuntimeError(
                                "STOP NO CONFIRMADO"
                            )

                        if motor.enviar("BEEP") != "OK BEEP":
                            raise RuntimeError(
                                "BEEP NO CONFIRMADO"
                            )

                        if cerrando.wait(0.3):
                            return

                except Exception as error:

                    aux_modo = "bloqueado"
                    aux_pausado = False
                    motor.fallo = True
                    motor.cancelar.set()

                    mostrar("AUX ERROR: "+str(error))
                    return

            aux_pausado = False
            aux_modo = "off"

            mostrar("AUX CERRADO")

            if aux_regreso_manual:
                mostrar("MODO AUTONOMO LISTO")
                mostrar("ESPERANDO INSTRUCCIONES")


def comando_auxiliar(comando):

    global aux_modo
    global aux_latido
    global aux_pausado
    global aux_ultimo_mov
    global aux_regreso_manual

    partes = comando.split()

    if len(partes)<2 or not aux_disponible():
        return

    accion = partes[1]

    if accion=="LATIDO" and len(partes)==3:

        try:

            marca = float(partes[2])

            if 0 <= time.monotonic()-marca <= 0.8:
                aux_latido = marca

        except ValueError:
            pass

        return

    with bloqueo_ordenes:

        if accion=="ABRIR" and len(partes)==3:

            modo = partes[2]

            if (
                modo not in ("manual","voz")
                or (
                    "--panel-voz" in sys.argv
                    and modo != "manual"
                )
                or aux_modo!="off"
                or cerrando.is_set()
                or fallo_critico.is_set()
                or mantenimiento.is_set()
                or motor.fallo
                or not voz_lista.is_set()
                or proceso_voz is None
                or proceso_voz.poll() is not None
            ):

                mostrar("AUX RECHAZADO")
                return

            aux_modo = modo
            aux_pausado = False
            aux_regreso_manual = modo == "manual"
            aux_parada_voz.clear()
            aux_ultimo_mov = time.monotonic()

            ejecutar_orden(
                "york para",
                conservar_slam=(modo == "manual")
            )

            aux_latido = time.monotonic()

            aux_solicitar_audio(
                "ESCUCHA" if modo == "manual" else "PAUSA"
            )

            threading.Thread(
                target=aux_vigilar,
                args=(aux_token,),
                daemon=True
            ).start()

            if modo == "manual":
                threading.Thread(
                    target=avisos_modo_manual,
                    args=(aux_token,),
                    daemon=True
                ).start()

            return

        if accion=="CERRAR":

            if aux_modo=="off":
                mostrar("AUX CERRADO")
                return

            conservar_mapa = aux_modo == "manual"

            aux_modo = "cerrando"

            aux_detener(
                conservar_slam=conservar_mapa
            )

            limite = time.monotonic()+4.0

            while rescate_en_curso():

                if (
                    time.monotonic()>limite
                    or cerrando.is_set()
                ):

                    aux_modo = "bloqueado"

                    mostrar("AUX ERROR: RESCATE NO FINALIZADO")
                    return

                time.sleep(0.05)

            if not esperar_motor_manual():

                aux_modo = "bloqueado"
                mostrar("AUX ERROR: MOVIMIENTO NO FINALIZADO")
                return

            with motor.bloqueo_usb:

                if motor.enviar("STOP")!="OK STOP":

                    aux_modo = "bloqueado"
                    motor.fallo = True

                    mostrar("AUX ERROR: STOP SIN CONFIRMACION")
                    return

            aux_solicitar_audio("ESCUCHA")
            return

        if accion=="STOP":

            if aux_modo=="manual":

                comando_rescate("PANEL_RESCATE STOP")

            elif aux_modo=="voz":

                ejecutar_orden("york para")

            return

        if not aux_vigente():
            return

        if aux_modo=="manual":

            if accion=="ACTIVAR":

                comando_rescate("PANEL_RESCATE INICIAR")

            elif accion in ("VIDEO","MOVER"):

                if aux_parada_voz.is_set():
                    return

                if accion == "MOVER":
                    aux_ultimo_mov = time.monotonic()

                comando_rescate(
                    "PANEL_RESCATE "+" ".join(partes[1:])
                )


        elif aux_modo=="voz" and accion=="SEGUIR":

            try:

                nombre = json.loads(
                    comando.split(" ",2)[2]
                )

                registrados = {
                    grupo[0]
                    for grupo in usuarios_por_nombre().values()
                    if len(grupo)==1
                }

                if (
                    not isinstance(nombre,str)
                    or nombre not in registrados
                ):

                    mostrar(
                        "AUX AVISO: USUARIO NO REGISTRADO"
                    )

                    return

                if seguimiento_activo:

                    ejecutar_orden("york para")

                    if not seguimiento_en_reposo.wait(1):
                        return

                if (
                    parada_auxiliar.is_set()
                    or not aux_vigente()
                ):
                    return

                ejecutar_orden(
                    "york sigue a "+nombre,
                    objetivo_panel=nombre
                )

            except Exception as error:

                mostrar(
                    "AUX ERROR: "+str(error)
                )

        elif (
            aux_modo=="voz"
            and accion=="ORDEN"
            and len(partes)==3
        ):

            frase = aux_ordenes.get(partes[2])

            emociones = (
                "feliz", "triste", "enojado",
                "asustado", "cansado"
            )

            if partes[2] in emociones:

                emocion = partes[2]

                candidatos = (
                    "york "+emocion,
                    emocion+" york",
                    "york estas "+emocion,
                    "york esta "+emocion,
                    "york ponte "+emocion
                )

                frase = None

                for candidata in candidatos:

                    accion_emocion, _ = interpretar(candidata)

                    efecto = efecto_sonoro(candidata)

                    if (
                        accion_emocion=="CANTAR"
                        and str(efecto).upper()==emocion.upper()
                    ):

                        frase = candidata
                        break

                if frase is None:

                    mostrar(
                        "AUX AVISO: EMOCION NO REGISTRADA: "
                        + emocion.upper()
                    )

                    return


            if frase is not None:

                mostrar("COMANDO MANUAL: "+frase)
                ejecutar_orden(frase)


if aux_disponible():

    os.environ["YORK_AUX_AUDIO"] = (
        os.environ["YORK_MONITOR"]
        + ".audio_aux_"
        + str(os.getpid())
    )



cola_auxiliar = queue.Queue(maxsize=1)
parada_auxiliar = threading.Event()
hilo_auxiliar = None
generacion_auxiliar = 0


def arrancar_trabajador_auxiliar():

    global hilo_auxiliar

    if hilo_auxiliar is None or not hilo_auxiliar.is_alive():

        hilo_auxiliar = threading.Thread(
            target=trabajador_auxiliar,
            daemon=True
        )

        hilo_auxiliar.start()


def pedir_parada_auxiliar():

    global generacion_auxiliar

    generacion_auxiliar += 1

    parada_auxiliar.set()
    motor.cancelar.set()

    actualizar_rescate(
        orden=None,
        vence=0.0
    )

    cancelar_giro_pendiente()

    while True:

        try:
            cola_auxiliar.get_nowait()
        except queue.Empty:
            break

    arrancar_trabajador_auxiliar()


def trabajador_auxiliar():

    while not cerrando.is_set():

        if parada_auxiliar.is_set():

            generacion = generacion_auxiliar

            with bloqueo_ordenes:

                if aux_modo == "voz":

                    ejecutar_orden("york para")
                    motor.detener()

                    if motor.fallo:

                        mostrar(
                            "AUX ERROR: STOP NO CONFIRMADO"
                        )

                    else:

                        mostrar(
                            "AUX AVISO: PARADA CONFIRMADA"
                        )

                if generacion == generacion_auxiliar:

                    parada_auxiliar.clear()

            continue

        try:

            generacion, comando = cola_auxiliar.get(
                timeout=0.05
            )

        except queue.Empty:
            continue

        try:

            with bloqueo_ordenes:

                if (
                    generacion != generacion_auxiliar
                    or parada_auxiliar.is_set()
                    or not aux_vigente()
                    or aux_modo != "voz"
                ):
                    continue

                comando_auxiliar(comando)

        except Exception as error:

            motor.detener()

            mostrar(
                "AUX ERROR: "+str(error)
            )


def encolar_orden_auxiliar(comando):

    if (
        aux_modo != "voz"
        or parada_auxiliar.is_set()
        or not aux_vigente()
    ):
        return

    arrancar_trabajador_auxiliar()

    try:

        cola_auxiliar.put_nowait(
            (generacion_auxiliar, comando)
        )

    except queue.Full:

        mostrar(
            "AUX AVISO: PROCESANDO ORDEN ANTERIOR"
        )


def leer_panel():

    global ultimo_latido_manual
    for linea in sys.stdin:
        comando = linea.strip()

        if aux_disponible():

            if comando.startswith("PANEL_AUX "):

                if (
                    aux_modo == "voz"
                    and comando == "PANEL_AUX STOP"
                ):

                    pedir_parada_auxiliar()
                    continue

                if comando.startswith((
                    "PANEL_AUX ORDEN ",
                    "PANEL_AUX SEGUIR "
                )):

                    encolar_orden_auxiliar(comando)
                    continue

                if (
                    comando == "PANEL_AUX CERRAR"
                    and aux_modo == "voz"
                ):

                    pedir_parada_auxiliar()

                try:
                    comando_auxiliar(comando)
                except Exception as error:
                    motor.detener()
                    mostrar("AUX ERROR: "+str(error))

                continue

            if aux_modo!="off":
                continue

        if "--panel-seguimiento" in sys.argv:

            if comando.startswith("PANEL_LATIDO "):

                try:
                    marca = float(comando.split()[1])

                    if (
                        0 <= time.monotonic()-marca <= 0.8
                        and marca > ultimo_latido_manual
                    ):
                        ultimo_latido_manual = marca

                except (ValueError,IndexError):
                    pass

                continue

            if comando in (
                "ABRIR_REGISTRO",
                "RECARGAR_USUARIOS"
            ):
                continue

        if cerrando.is_set():
            return

        if "--panel-seguimiento" in sys.argv:

            if comando.startswith("PANEL_RESCATE "):

                comando_rescate(comando)
                continue

            if rescate_en_curso():

                if comando == "PANEL_PARAR":
                    comando_rescate("PANEL_RESCATE STOP")

                if comando.startswith("PANEL_SEGUIR "):
                    mostrar("RESCATE ACTIVO")

                continue

            if comando.startswith("PANEL_SEGUIR "):

                with bloqueo_ordenes:

                    try:

                        nombre = json.loads(
                            comando.split(" ", 1)[1]
                        )

                        registrados = {
                            grupo[0]
                            for grupo in usuarios_por_nombre().values()
                            if len(grupo) == 1
                        }

                        valido = (
                            isinstance(nombre, str)
                            and re.fullmatch(
                                r"MANUAL:\d+:\d+(?:\.\d+)?",
                                nombre
                            ) is not None
                            and PRUEBA_SEGUIMIENTO
                            and not habilitado
                            and vision_lista.is_set()
                            and consola_manual_vigente()
                            and seguimiento_en_reposo.is_set()
                            and not motor.fallo
                            and not seguimiento_activo
                            and not fallo_critico.is_set()
                            and not mantenimiento.is_set()
                            and not cerrando.is_set()
                        )

                        if not valido:

                            mostrar(
                                "PANEL OBJETIVO RECHAZADO"
                            )

                            continue

                        if (
                            descansando
                            or motor.fallo
                            or not consola_manual_vigente()
                            or (
                                motor.hilo is not None
                                and motor.hilo.is_alive()
                            )
                        ):

                            mostrar("PANEL OBJETIVO RECHAZADO")
                            continue

                        mostrar("SELECCION MANUAL RECIBIDA")

                        iniciar_seguimiento(nombre)

                        if not seguimiento_activo:

                            mostrar(
                                "PANEL OBJETIVO RECHAZADO"
                            )

                    except Exception as error:

                        mostrar(
                            "PANEL ERROR: " + str(error)
                        )

                        mostrar(
                            "PANEL OBJETIVO RECHAZADO"
                        )

                continue

            elif comando == "PANEL_PARAR":

                with bloqueo_ordenes:

                    ejecutar_orden("york para")

                    if seguimiento_en_reposo.wait(1):

                        mostrar(
                            "PANEL SEGUIMIENTO DETENIDO"
                        )

                continue

        if comando in ("ABRIR_REGISTRO", "RECARGAR_USUARIOS"):
            gestionar_registro(comando)
        if cerrando.is_set():
            return

    if (
        "--panel-seguimiento" in sys.argv
        or "--panel-voz" in sys.argv
    ):
        cerrando.set()


def cerrar():

    cerrando.set()

    detener_seguimiento("CIERRE DE YORK", parar_motor=esp32.conexion is not None)

    if hilo_supervisor is not None:

        hilo_supervisor.join(timeout=2)

        if hilo_supervisor.is_alive():

            mostrar("ERROR: SUPERVISOR NO FINALIZADO")

    mostrar("DETENIENDO YORK")

    with bloqueo_recarga:
        cerrar_vision()
        cerrar_voz()

    try:

        if esp32.conexion is not None:

            motor.cerrar()

    finally:

        try:

            esp32.cerrar()

        finally:
            try:
                detener_slam("CIERRE DE YORK")
            finally:
                lidar.detener()

    mostrar("YORK APAGADO")


def finalizar(signum, frame):

    raise KeyboardInterrupt


def main():
    ruta_lock = "/tmp/york-control-{}.lock".format(os.getuid())
    descriptor = os.open(ruta_lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "a") as sesion:
        try:
            fcntl.flock(sesion, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            mostrar("YORK YA TIENE UNA SESION ACTIVA")
            return
        ejecutar_sesion()


def ejecutar_sesion():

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

        lidar.al_bloquear = informar_bloqueo_lidar
        if not lidar.iniciar(con_hector=False):
            raise RuntimeError("NO SE PUDO INICIAR LIDAR DE SEGURIDAD")
        mostrar("LIDAR SEGURIDAD: INICIANDO")
        mostrar("HECTOR: APAGADO")
        threading.Thread(target=vigilar_ros, daemon=True).start()

        if not habilitado and (usuarios_por_nombre() or "--panel-seguimiento" in sys.argv):
            precargar_vision()
        elif not habilitado:
            mostrar("VISION EN ESPERA: NO HAY USUARIOS REGISTRADOS")

        if MODO_AUTONOMO or habilitado:
            if "--panel-seguimiento" not in sys.argv:
                solicitar_slam(
                "mapa" if (
                    MODO_AUTONOMO
                    and "--panel-seguimiento" not in sys.argv
                    and "--panel-voz" not in sys.argv
                ) else "giro"
            )

        if "--panel-seguimiento" not in sys.argv:
            activar_voz()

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
        threading.Thread(target=reproducir_avisos, daemon=True).start()
        threading.Thread(
            target=reproducir_avisos_generales,
            daemon=True
        ).start()
        threading.Thread(target=informar_tiempos, daemon=True).start()

        threading.Thread(target=leer_panel, daemon=True).start()

        if "--panel-seguimiento" in sys.argv:

            if not vision_lista.is_set():
                raise RuntimeError(
                    "TRACKER MANUAL NO DISPONIBLE"
                )

            mostrar("PANEL MANUAL LISTO")

        while not cerrando.wait(0.1):
            pass

    except KeyboardInterrupt:

        mostrar("CIERRE SOLICITADO")

    except Exception as error:

        mostrar("ERROR: " + str(error))

    finally:

        cerrar()


if __name__ == "__main__":

    main()
