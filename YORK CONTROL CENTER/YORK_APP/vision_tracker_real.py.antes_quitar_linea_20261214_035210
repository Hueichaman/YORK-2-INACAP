# -*- coding: utf-8 -*-

import cv2
import os
import sys
import json
import queue
import threading
import time
import numpy as np
import jetson_inference
import jetson_utils

from controlador_facial import ControladorFacial

# =====================================
# CARGAR INTELIGENCIA ARTIFICIAL
# =====================================

red = jetson_inference.detectNet(
    "ssd-mobilenet-v2",
    threshold=0.65
)

red.SetTrackingEnabled(True)

red.SetTrackingParams(
    minFrames=3,
    dropFrames=20,
    overlapThreshold=0.35
)

print("Cargando reconocimiento facial...")

facial = ControladorFacial()
facial.entrenar()

if facial.modelo is None:
    raise RuntimeError("No hay rostros entrenados")

print("Personas registradas:")
print(list(facial.nombres.values()))

# =====================================
# VARIABLES DE SEGUIMIENTO
# =====================================

id_objetivo = None
ancla_facial_trackid = None
nombre_objetivo = None

candidato = None
confirmaciones = 0

ultimo_estado = None

pausa_desde = None
ultima_caja = None
MEMORIA_TRACKER = 1.0
contador = 0
anterior = time.monotonic()

# =====================================
# ASOCIACION ENTRE ROSTRO Y CUERPO
# =====================================

def asociar(cara, personas):

    x, y, w, h = cara[:4]

    cx = x + w/2
    cy = y + h/2

    candidatos = []

    for identificador, caja in personas.items():

        x1, y1, x2, y2 = caja

        if (
            x1 <= cx <= x2
            and y1 <= cy <= y1+(y2-y1)*0.65
        ):
            candidatos.append(identificador)

    if len(candidatos) == 1:
        return candidatos[0]

    return None


def iou(a, b):

    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])

    inter = max(0, x2-x1)*max(0, y2-y1)

    area_a = (a[2]-a[0])*(a[3]-a[1])
    area_b = (b[2]-b[0])*(b[3]-b[1])

    union = area_a+area_b-inter

    return inter/float(union) if union > 0 else 0


# =====================================
# CAMARA
# =====================================

# Comunicacion con YORK

comandos = queue.Queue()

activo = False
sesion = None

ruta_monitor = os.environ.get("YORK_MONITOR")

ultimo_monitor = 0.0

accion_anterior = "STOP"
sesion_control = None

estado_centro = {
    "clave": None,
    "filtrado": None,
    "giro": None,
    "candidato": None,
    "n": 0,
    "tiempo": None
}

def reiniciar_centro(clave=None):
    estado_centro.update(
        clave=clave,
        filtrado=None,
        giro=None,
        candidato=None,
        n=0,
        tiempo=None
    )



def recibir_comandos():

    for linea in sys.stdin:
        comandos.put(linea.strip())

    comandos.put("SALIR")

cola_monitor = queue.Queue(maxsize=1)
fin_monitor = threading.Event()
bloqueo_monitor = threading.Lock()
generacion_monitor = 0


def limpiar_monitor():
    global generacion_monitor
    with bloqueo_monitor:
        generacion_monitor += 1
        if ruta_monitor:
            try:
                os.remove(ruta_monitor)
            except OSError:
                pass


def publicar_monitor(frame):
    if not ruta_monitor:
        return

    with bloqueo_monitor:
        item = (generacion_monitor, frame.copy())

    try:
        cola_monitor.put_nowait(item)
    except queue.Full:
        try:
            cola_monitor.get_nowait()
        except queue.Empty:
            pass
        try:
            cola_monitor.put_nowait(item)
        except queue.Full:
            pass


def trabajador_monitor():
    try:
        os.nice(5)
    except OSError:
        pass

    while not fin_monitor.is_set():

        try:
            generacion, frame = cola_monitor.get(
                timeout=0.1
            )
        except queue.Empty:
            continue

        try:
            vista = cv2.resize(frame, (640, 480))

            correcto, jpg = cv2.imencode(
                ".jpg", vista,
                [int(cv2.IMWRITE_JPEG_QUALITY), 65]
            )

            if not correcto:
                continue

            with open(ruta_monitor + ".tmp", "wb") as f:
                f.write(jpg.tobytes())

            with bloqueo_monitor:
                if (
                    generacion == generacion_monitor
                    and not fin_monitor.is_set()
                ):
                    os.replace(
                        ruta_monitor + ".tmp",
                        ruta_monitor
                    )
                else:
                    os.remove(ruta_monitor + ".tmp")

        except (OSError, cv2.error):
            pass


camara = cv2.VideoCapture(0)

camara.set(3, 640)
camara.set(4, 480)
camara.set(5, 30)

if not camara.isOpened():
    raise RuntimeError("Camara no disponible")

threading.Thread(
    target=recibir_comandos,
    daemon=True
).start()

limpiar_monitor()

hilo_monitor = None

if ruta_monitor:
    hilo_monitor = threading.Thread(
        target=trabajador_monitor,
        daemon=True
    )
    hilo_monitor.start()

print("TRACKER ORIGINAL EJECUTADO", flush=True)
# Calentar los modelos antes de aceptar ordenes.
# Estas imagenes no autorizan movimientos.

print("[VISION] CALENTANDO INTELIGENCIA ARTIFICIAL", flush=True)

inicio_calentamiento = time.monotonic()

for _calentamiento in range(3):

    correcto, imagen_prueba = camara.read()

    if not correcto:
        raise RuntimeError("ERROR CALENTAMIENTO CAMARA")

    rgb_prueba = cv2.cvtColor(
        imagen_prueba,
        cv2.COLOR_BGR2RGB
    )

    cuda_prueba = jetson_utils.cudaFromNumpy(
        np.ascontiguousarray(rgb_prueba)
    )

    red.Detect(
        cuda_prueba,
        overlay="none"
    )

    facial.reconocer(imagen_prueba)

del cuda_prueba
del rgb_prueba
del imagen_prueba

print(
    "[VISION] CALENTAMIENTO IA COMPLETADO: {:.2f}s".format(
        time.monotonic() - inicio_calentamiento
    ),
    flush=True
)

print("[VISION] SEGUIMIENTO LISTO", flush=True)
print("[VISION] TRACKER HIBRIDO PREPARADO", flush=True)

try:

    salir = False

    while not salir:

        while not comandos.empty():

            comando = comandos.get_nowait()
            partes = comando.split(" ", 2)

            operacion = partes[0]

            if operacion == "SALIR":

                salir = True
                break

            if operacion == "ACTIVAR" and len(partes) == 3:

                sesion = partes[1]

                solicitado = json.loads(partes[2])

                if (
                    solicitado is not None
                    and solicitado not in facial.nombres.values()
                ):

                    activo = False

                    print(
                        "[VISION] ERROR {} OBJETIVO SIN ENTRENAR"
                        .format(sesion),
                        flush=True
                    )

                    continue

                id_objetivo = None
                ancla_facial_trackid = None
                nombre_objetivo = solicitado
                candidato = None
                confirmaciones = 0
                pausa_desde = None
                ultima_caja = None
                ultimo_estado = None

                contador = 0
                activo = True

                print(
                    "[VISION] BUSCANDO OBJETIVO " + sesion,
                    flush=True
                )

            elif (
                operacion == "PAUSAR"
                and len(partes) >= 2
                and partes[1] == sesion
            ):

                activo = False

                id_objetivo = None
                ancla_facial_trackid = None
                nombre_objetivo = None
                candidato = None
                confirmaciones = 0
                pausa_desde = None
                ultima_caja = None

                limpiar_monitor()

                print(
                    "[VISION] STOP - IA EN ESPERA " + sesion,
                    flush=True
                )

                sesion = None

        if salir:
            break

        tiempo_frame = time.monotonic()

        correcto, frame = camara.read()

        if not correcto:
            raise RuntimeError("CAMARA DESCONECTADA")

        if not activo:

            ahora_monitor = time.monotonic()

            if ahora_monitor-ultimo_monitor >= 0.20:

                cv2.putText(
                    frame,
                    "ESPERANDO INSTRUCCIONES",
                    (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2
                )

                publicar_monitor(frame)
                ultimo_monitor = ahora_monitor

            time.sleep(0.02)
            continue

        if not correcto:
            break

        contador += 1

        rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        imagen = jetson_utils.cudaFromNumpy(
            np.ascontiguousarray(rgb)
        )

        detecciones = red.Detect(
            imagen,
            overlay="none"
        )

        personas = {}

        # =====================================
        # DETECTAR CUERPOS ACTIVOS
        # =====================================

        for d in detecciones:

            if red.GetClassDesc(d.ClassID).lower() != "person":
                continue

            identificador = getattr(d, "TrackID", -1)
            perdidos = getattr(d, "TrackLost", -1)

            if identificador < 0 or perdidos != 0:
                continue

            caja = (
                max(0, int(d.Left)),
                max(0, int(d.Top)),
                min(frame.shape[1], int(d.Right)),
                min(frame.shape[0], int(d.Bottom))
            )

            if caja[2] > caja[0] and caja[3] > caja[1]:
                personas[identificador] = caja

        # =====================================
        # COMPROBAR OBJETIVO FIJADO
        # =====================================

        if id_objetivo is not None:

            ahora_tracker = time.monotonic()

            if id_objetivo not in personas:

                if pausa_desde is None:

                    pausa_desde = ahora_tracker

                    print(
                        "PAUSA TEMPORAL | ID:",
                        id_objetivo,
                        flush=True
                    )

                if ahora_tracker-pausa_desde > MEMORIA_TRACKER:

                    print("ID PERDIDO DEFINITIVAMENTE")

                    id_objetivo = None
                    ancla_facial_trackid = None
                    candidato = None
                    confirmaciones = 0
                    pausa_desde = None

            else:

                caja = personas[id_objetivo]

                ambiguo = any(
                    iou(caja, otra) > 0.15
                    for tid, otra in personas.items()
                    if tid != id_objetivo
                )

                recuperacion_insegura = (
                    pausa_desde is not None
                    and (
                        ahora_tracker-pausa_desde > MEMORIA_TRACKER
                        or ultima_caja is None
                        or iou(ultima_caja, caja) < 0.35
                    )
                )

                if ambiguo or recuperacion_insegura:

                    print("STOP - RECONFIRMACION NECESARIA")

                    id_objetivo = None
                    ancla_facial_trackid = None
                    candidato = None
                    confirmaciones = 0
                    pausa_desde = None

                else:

                    if pausa_desde is not None:

                        print(
                            "MISMO ID RECUPERADO:",
                            id_objetivo,
                            flush=True
                        )

                    pausa_desde = None
                    ultima_caja = caja

        # =====================================
        # RECONOCIMIENTO FACIAL
        # =====================================

        coincidencias = []
        caras = []

        # Reconocimiento inicial o verificacion periodica

        if activo:

            caras = facial.reconocer(frame)

            coincidencias = []

            for cara in caras:

                x, y, w, h, nombre, distancia = cara

                tid = asociar(cara, personas)

                if nombre == "Desconocido" or tid is None:
                    continue

                # No cambiar automaticamente de persona

                if (
                    nombre_objetivo is not None
                    and nombre != nombre_objetivo
                ):

                    if tid == id_objetivo:

                        print("CONTRADICCION FACIAL - STOP")

                        id_objetivo = None
                        ancla_facial_trackid = None
                        candidato = None
                        confirmaciones = 0

                    continue

                if any(
                    iou(personas[tid], caja) > 0.15
                    for otro, caja in personas.items()
                    if otro != tid
                ):
                    continue

                coincidencias.append((tid, nombre))

            # Confirmar identidad inicial

            if id_objetivo is None:

                if len(coincidencias) == 1:

                    actual = coincidencias[0]

                    if candidato == actual:
                        confirmaciones += 1

                    else:
                        candidato = actual
                        confirmaciones = 1

                    if confirmaciones >= 3:

                        id_objetivo, nombre_objetivo = actual

                        print(
                            "OBJETIVO FIJADO:",
                            nombre_objetivo,
                            "ID:",
                            id_objetivo,
                            flush=True
                        )

                else:

                    candidato = None
                    confirmaciones = 0

        # =====================================
        # MOSTRAR SEGUIMIENTO
        # =====================================

        for tid, caja in personas.items():

            x1, y1, x2, y2 = caja

            if tid == id_objetivo:

                color = (0, 255, 0)

                texto = "{} | ID {}".format(
                    nombre_objetivo, tid
                )

            else:

                color = (130, 130, 130)

                texto = "IGNORADO | ID {}".format(tid)

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                color,
                2
            )

            cv2.putText(
                frame,
                texto,
                (x1, max(20, y1-10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                2
            )

        if (
            id_objetivo is not None
            and id_objetivo in personas
            and pausa_desde is None
        ):

            ultima_caja = personas[id_objetivo]

            estado = "SIGUIENDO: " + nombre_objetivo

        elif id_objetivo is not None:

            estado = "STOP - PAUSA TEMPORAL"

        else:

            estado = "STOP - BUSCANDO IDENTIDAD"

        if estado != ultimo_estado:

            print(estado, flush=True)
            ultimo_estado = estado

        ahora = time.monotonic()

        fps = 1.0/max(ahora-anterior, 0.001)

        anterior = ahora

        cv2.putText(
            frame,
            "FPS: {:.1f}".format(fps),
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 255),
            2
        )

        cv2.putText(
            frame,
            estado,
            (10, frame.shape[0]-15),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 255),
            2
        )


        # YORK_MULTIPERSONA

        # Evaluar la ambiguedad del objetivo,
        # no la cantidad total de personas.

        ambiguo = False

        if (
            id_objetivo is not None
            and id_objetivo in personas
        ):

            objetivo = personas[id_objetivo]
            x1, y1, x2, y2 = objetivo
            area_objetivo = (x2-x1)*(y2-y1)
            coincidencias_id = 0

            for deteccion in detecciones:

                if red.GetClassDesc(
                    deteccion.ClassID
                ).lower() != "person":
                    continue

                tid = getattr(deteccion, "TrackID", -1)
                perdidos = getattr(deteccion, "TrackLost", -1)

                if tid == id_objetivo and perdidos == 0:
                    coincidencias_id += 1
                    continue

                otra = (
                    max(0, int(deteccion.Left)),
                    max(0, int(deteccion.Top)),
                    min(frame.shape[1], int(deteccion.Right)),
                    min(frame.shape[0], int(deteccion.Bottom))
                )

                area_otra = (
                    (otra[2]-otra[0]) *
                    (otra[3]-otra[1])
                )

                if (
                    otra[2] <= otra[0]
                    or otra[3] <= otra[1]
                ):
                    ambiguo = True
                    break

                inter = (
                    max(0, min(x2,otra[2])-max(x1,otra[0]))
                    * max(0, min(y2,otra[3])-max(y1,otra[1]))
                )

                proporcion = inter/float(
                    min(area_objetivo,area_otra)
                )

                # Detener si otra persona se superpone
                # significativamente con el objetivo.

                if proporcion > 0.15:
                    ambiguo = True
                    break

            if coincidencias_id != 1:
                ambiguo = True

            rostros_objetivo = 0

            for cara in caras:

                x,y,w,h = cara[:4]

                cx = x+w/2.0
                cy = y+h/2.0

                if x1 <= cx <= x2 and y1 <= cy <= y2:
                    rostros_objetivo += 1

            if rostros_objetivo > 1:
                ambiguo = True

        if ambiguo:

            print(
                "STOP - OBJETIVO AMBIGUO",
                flush=True
            )

            id_objetivo = None
            ancla_facial_trackid = None
            candidato = None
            confirmaciones = 0
            pausa_desde = None

        visible = (
            not ambiguo
            and id_objetivo is not None
            and id_objetivo in personas
            and pausa_desde is None
        )

        rostro_confirmado = (
            visible
            and bool(caras)
            and coincidencias == [(id_objetivo, nombre_objetivo)]
        )

        if visible:

            clave_facial = (
                sesion,
                nombre_objetivo,
                int(id_objetivo)
            )

            if (
                ancla_facial_trackid is not None
                and ancla_facial_trackid[:3] != clave_facial
            ):
                ancla_facial_trackid = None

            if rostro_confirmado and ancla_facial_trackid is None:

                ancla_facial_trackid = (
                    clave_facial + (tiempo_frame,)
                )

        accion = "STOP"

        if visible:

            x1, y1, x2, y2 = personas[id_objetivo]
            alto, ancho = frame.shape[:2]

            error = ((x1+x2)/2.0-ancho/2.0)/ancho
            tamano = (y2-y1)/float(alto)

            import os as os_torso

            if os_torso.environ.get("YORK_TORSO_ACTIVO") == "1":
                if (
                    abs(error) <= 0.30
                    and (
                        tamano >= 0.65
                        or (y1 <= 2 and tamano >= 0.55)
                    )
                ):
                    accion = "CENTRADO TORSO CERCA"

                elif error < -0.08:
                    accion = "GIRAR IZQUIERDA"

                elif error > 0.08:
                    accion = "GIRAR DERECHA"

                elif tamano < 0.55 and y2 < alto-2:
                    accion = "CENTRADO TORSO LEJOS"

                else:
                    accion = "CENTRADO TORSO"

            else:

                # YORK_SEGUIMIENTO_FLUIDO

                clave = (
                    sesion,
                    nombre_objetivo,
                    int(id_objetivo),
                    ancla_facial_trackid
                )

                anterior_t = estado_centro["tiempo"]

                if (
                    estado_centro["clave"] != clave
                    or anterior_t is None
                    or not 0 < tiempo_frame-anterior_t <= 0.30
                ):
                    reiniciar_centro(clave)

                estado_centro["tiempo"] = tiempo_frame

                giro_anterior = estado_centro["giro"]
                orden_anterior = estado_centro["candidato"]

                giro = None

                if error < -0.14 or (
                    giro_anterior == "GIRAR IZQUIERDA"
                    and error < -0.08
                ):
                    giro = "GIRAR IZQUIERDA"

                elif error > 0.14 or (
                    giro_anterior == "GIRAR DERECHA"
                    and error > 0.08
                ):
                    giro = "GIRAR DERECHA"

                estado_centro["giro"] = giro

                cerca = (
                    tamano >= 0.75
                    or (
                        orden_anterior == "RETROCEDER"
                        and tamano >= 0.73
                    )
                )

                if ancla_facial_trackid is None:
                    accion = "STOP"

                elif cerca and abs(error) <= 0.10:

                    # El supervisor debe validar el LIDAR
                    # antes de autorizar el retroceso.
                    accion = "RETROCEDER"

                elif tamano >= 0.85:
                    accion = "STOP"

                elif giro is not None:
                    accion = giro

                elif y2 >= alto-2:
                    accion = "STOP"

                elif (
                    tamano < 0.55
                    or (
                        orden_anterior == "AVANZAR"
                        and tamano < 0.57
                    )
                ):
                    accion = "AVANZAR"

                else:
                    accion = "MANTENER POSICION"

                estado_centro["candidato"] = accion

        if not visible:
            reiniciar_centro()


        # YORK_SERVO_TRACK_V1
        rostro_y = None

        if rostro_confirmado and visible:

            rostros_validos = [
                cara for cara in caras
                if cara[4] == nombre_objetivo
                and asociar(cara, personas) == id_objetivo
            ]

            if len(rostros_validos) == 1:

                x, y, w, h = rostros_validos[0][:4]

                rostro_y = float(
                    (y + h / 2.0) / frame.shape[0]
                )

                cv2.rectangle(
                    frame,
                    (int(x), int(y)),
                    (int(x+w), int(y+h)),
                    (255, 255, 0),
                    2
                )

        centro_y = frame.shape[0] // 2

        cv2.line(
            frame,
            (0, centro_y),
            (frame.shape[1]-1, centro_y),
            (255, 255, 0),
            1
        )

        mensaje = {
            "rostro_y": rostro_y,

            "sesion": sesion,
            "tiempo": tiempo_frame,
            "nombre": nombre_objetivo if visible else None,
            "id": int(id_objetivo) if visible else None,
            "facial": bool(rostro_confirmado),
            "ancla_facial": ancla_facial_trackid,
            "accion": accion
        }

        print(
            "[VISION] Persona: TRACKID_REAL " + json.dumps(mensaje),
            flush=True
        )

        cv2.putText(
            frame,
            "TRACKID ORIGINAL | " + accion,
            (10, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 255),
            2
        )

        ahora_monitor = time.monotonic()

        if ahora_monitor-ultimo_monitor >= 0.15:
            publicar_monitor(frame)
            ultimo_monitor = ahora_monitor


finally:

    fin_monitor.set()

    if hilo_monitor is not None:
        hilo_monitor.join(timeout=1.0)

    camara.release()
    limpiar_monitor()
