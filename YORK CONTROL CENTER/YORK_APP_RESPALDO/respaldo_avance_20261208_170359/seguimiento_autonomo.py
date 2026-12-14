# -*- coding: utf-8 -*-

import cv2
import numpy as np
import jetson_inference
import jetson_utils
import time

from controlador_facial import ControladorFacial


import argparse
from usuarios_york import buscar_usuario

argumentos = argparse.ArgumentParser()
argumentos.add_argument("usuario", help="Nombre de una persona registrada")
opciones = argumentos.parse_args()
NOMBRE = buscar_usuario(opciones.usuario)
if NOMBRE is None:
    argumentos.error("El nombre debe corresponder a un registro único")

ANCHO = 640
ALTO = 480

objetivo = None
confirmaciones = 0
ultima_salida = None


def calcular_iou(a, b):

    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])

    inter = max(0, x2-x1) * max(0, y2-y1)

    area_a = (a[2]-a[0]) * (a[3]-a[1])
    area_b = (b[2]-b[0]) * (b[3]-b[1])

    union = area_a + area_b - inter

    return inter / union if union > 0 else 0


def rostro_en_cuerpo(cara, cuerpo):

    x, y, w, h = cara[:4]

    cx = x + w / 2
    cy = y + h / 2

    x1, y1, x2, y2 = cuerpo

    return (
        x1 <= cx <= x2
        and y1 <= cy <= y1 + (y2-y1)*0.55
    )


print("[YORK] CARGANDO SSD-MOBILENET")

red = jetson_inference.detectNet(
    "ssd-mobilenet-v2",
    threshold=0.5
)

print("[YORK] CARGANDO FACEDETECT")

facial = ControladorFacial()

cantidad = facial.entrenar()

if cantidad == 0:
    raise RuntimeError("No hay personas entrenadas")

if NOMBRE not in facial.nombres.values():
    raise RuntimeError("Persona no registrada")

print("[YORK] BUSCANDO A:", NOMBRE)

camara = cv2.VideoCapture(0)

try:

    camara.set(3, ANCHO)
    camara.set(4, ALTO)
    camara.set(5, 15)

    if not camara.isOpened():
        raise RuntimeError("Camara no disponible")

    while True:

        inicio = time.monotonic()

        correcto, frame = camara.read()

        if not correcto:

            objetivo = None
            confirmaciones = 0

            print("[YORK] STOP: ERROR DE CAMARA")
            break

        frame = cv2.resize(frame, (ANCHO, ALTO))

        rgb = cv2.cvtColor(
            frame, cv2.COLOR_BGR2RGB
        )

        gpu = jetson_utils.cudaFromNumpy(
            np.ascontiguousarray(rgb)
        )

        detecciones = red.Detect(
            gpu, overlay="none"
        )

        personas = []

        for d in detecciones:

            if red.GetClassDesc(d.ClassID).lower() != "person":
                continue

            caja = (
                max(0, int(d.Left)),
                max(0, int(d.Top)),
                min(ANCHO, int(d.Right)),
                min(ALTO, int(d.Bottom))
            )

            if caja[2] > caja[0] and caja[3] > caja[1]:
                personas.append(caja)

        caras = facial.reconocer(frame)

        coincidencias = [
            cuerpo for cuerpo in personas
            if any(
                cara[4].lower() == NOMBRE.lower()
                and rostro_en_cuerpo(cara, cuerpo)
                for cara in caras
            )
        ]

        estado = "BUSCANDO"
        accion = "STOP"

        # Primera version conservadora:
        # detenerse si existen varias personas.

        if len(personas) != 1:

            objetivo = None
            confirmaciones = 0
            estado = "SIN OBJETIVO O AMBIGUEDAD"

        elif objetivo is None:

            if len(coincidencias) == 1:

                confirmaciones += 1

                estado = "CONFIRMANDO IDENTIDAD"

                if confirmaciones >= 3:

                    objetivo = coincidencias[0]
                    estado = "IDENTIFICADO"

            else:

                confirmaciones = 0

        else:

            cuerpo = personas[0]

            contradiccion = any(
                rostro_en_cuerpo(cara, cuerpo)
                and cara[4].lower() != NOMBRE.lower()
                for cara in caras
            )

            if (
                not contradiccion
                and calcular_iou(objetivo, cuerpo) > 0.3
            ):

                objetivo = cuerpo
                estado = "SIGUIENDO"

            else:

                objetivo = None
                confirmaciones = 0
                estado = "OBJETIVO PERDIDO"

        if time.monotonic() - inicio > 0.5:

            objetivo = None
            confirmaciones = 0
            estado = "IMAGEN ATRASADA"

        if objetivo is not None:

            x1, y1, x2, y2 = objetivo

            centro = (x1+x2) // 2
            error = centro - ANCHO // 2

            if error < -60:

                accion = "GIRAR IZQUIERDA"

            elif error > 60:

                accion = "GIRAR DERECHA"

            else:

                accion = "CENTRADO"

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

        salida = (estado, accion)

        if salida != ultima_salida:

            print(
                "[YORK] {} | PROPUESTA: {}".format(
                    estado, accion
                ),
                flush=True
            )

            ultima_salida = salida

        cv2.line(
            frame,
            (ANCHO//2, 0),
            (ANCHO//2, ALTO),
            (255, 255, 255),
            1
        )

        cv2.putText(
            frame,
            estado + " | " + accion,
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 255, 255),
            2
        )

        cv2.imshow("YORK - Seguimiento", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

except KeyboardInterrupt:

    pass

finally:

    camara.release()
    cv2.destroyAllWindows()

    print("[YORK] STOP")
    print("[YORK] SEGUIMIENTO FINALIZADO")
