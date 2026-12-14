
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

camara = cv2.VideoCapture(0)
camara.set(3,640)
camara.set(4,480)

if not camara.isOpened():
    raise RuntimeError("CAMARA NO DISPONIBLE")

ruta = os.environ["YORK_MONITOR"]
comandos = queue.Queue()
historial = {}
sesion = None
objetivo = None
nombre = None
perdido = False
ultimo = 0.0
ultimo_valido = None

anteriores_seguros = {}
historial_imagenes = []


def solapamiento(a, b):

    inter = (
        max(0, min(a[2], b[2])-max(a[0], b[0]))
        * max(0, min(a[3], b[3])-max(a[1], b[1]))
    )

    area_a = (a[2]-a[0])*(a[3]-a[1])
    area_b = (b[2]-b[0])*(b[3]-b[1])

    return (
        inter / float(min(area_a, area_b))
        if min(area_a, area_b)>0 else 0.0
    )


def iou_manual(a, b):

    inter = (
        max(0, min(a[2],b[2])-max(a[0],b[0]))
        * max(0, min(a[3],b[3])-max(a[1],b[1]))
    )

    area_a = (a[2]-a[0])*(a[3]-a[1])
    area_b = (b[2]-b[0])*(b[3]-b[1])

    union = area_a + area_b - inter

    return inter/float(union) if union>0 else 1.0


def objetivos_seguros(personas, cantidad):

    if cantidad != len(personas):
        return {}

    return {
        tid:caja
        for tid,caja in personas.items()
        if all(
            iou_manual(caja, otra)<0.15
            and solapamiento(caja, otra)<0.60
            for otro_id,otra in personas.items()
            if otro_id != tid
        )
    }



MEMORIA_MANUAL = 1.0
memoria_manual = {}


def iou_recuperacion(a, b):

    inter = (
        max(0, min(a[2],b[2])-max(a[0],b[0]))
        * max(0, min(a[3],b[3])-max(a[1],b[1]))
    )

    area_a = (a[2]-a[0])*(a[3]-a[1])
    area_b = (b[2]-b[0])*(b[3]-b[1])

    union = area_a+area_b-inter

    return inter/float(union) if union>0 else 0.0


def continuidad_manual(
    memoria, objetivo, personas, seguros,
    continuidad, cantidad, t, ahora
):

    anterior = memoria.get("tiempo")
    caja_anterior = memoria.get("caja")

    def pausa():

        memoria["pausa"] = True
        memoria["confirmaciones"] = 0

        return "PAUSA" if anterior is not None else "PERDIDO"

    # La memoria nunca supera un segundo.

    if anterior is not None:

        if not 0 <= ahora-anterior <= MEMORIA_MANUAL:
            return "PERDIDO"

    # Una imagen vencida nunca autoriza movimiento.

    if not 0 <= ahora-t <= 0.50:
        return pausa()

    # Si desaparece el objetivo, frenar y esperar.

    if objetivo not in personas:

        # No recuperar automaticamente si aparece
        # otra persona durante la perdida.

        if personas or cantidad>1:
            return "PERDIDO"

        return pausa()

    # No aceptar una identidad ambigua.

    if objetivo not in seguros:
        return "PERDIDO"

    caja = personas[objetivo]

    if anterior is not None:

        if (
            objetivo not in continuidad
            or t-anterior>0.50
        ):

            memoria["pausa"] = True

    # Recuperar el mismo ID con continuidad espacial.

    if memoria.get("pausa", False):

        if (
            caja_anterior is None
            or iou_recuperacion(
                caja_anterior, caja
            ) < 0.35
        ):
            return "PERDIDO"

        if objetivo not in continuidad:
            memoria["confirmaciones"] = 0

        memoria["confirmaciones"] = (
            memoria.get("confirmaciones",0)+1
        )

        if memoria["confirmaciones"] < 2:
            return "PAUSA"

    memoria.update(
        tiempo=t,
        caja=caja,
        pausa=False,
        confirmaciones=0
    )

    return "ACTIVO"


def leer():
    for linea in sys.stdin:
        comandos.put(linea.strip())
    comandos.put("SALIR")

threading.Thread(
    target=leer,
    daemon=True
).start()

ultimo_aviso_preparado = 0.0

try:

    while True:

        t = time.monotonic()
        correcto,frame = camara.read()

        if not correcto:
            raise RuntimeError("CAMARA DESCONECTADA")

        rgb = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)

        cuda = jetson_utils.cudaFromNumpy(
            np.ascontiguousarray(rgb)
        )

        detecciones = red.Detect(
            cuda,overlay="none"
        )

        h,w = frame.shape[:2]

        personas = {}
        cantidad = 0

        for d in detecciones:

            if red.GetClassDesc(d.ClassID).lower() != "person":
                continue

            cantidad += 1

            tid = int(getattr(d,"TrackID",-1))

            if tid < 0 or getattr(d,"TrackLost",-1) != 0:
                continue

            caja = (
                max(0,int(d.Left)),
                max(0,int(d.Top)),
                min(w,int(d.Right)),
                min(h,int(d.Bottom))
            )

            if caja[2]>caja[0] and caja[3]>caja[1]:
                personas[tid] = caja

        seguros = objetivos_seguros(personas, cantidad)

        continuidad = {
            tid for tid,caja in seguros.items()
            if tid in anteriores_seguros
            and solapamiento(
                caja, anteriores_seguros[tid]
            ) >= 0.35
        }

        anteriores_seguros = dict(seguros)

        historial = {
            fecha:{
                tid:caja
                for tid,caja in cajas.items()
                if tid in continuidad
            }
            for fecha,cajas in historial.items()
            if 0 <= t-fecha <= 1.0
        }

        salir = False
        activacion_en_frame = False

        while not comandos.empty():

            orden = comandos.get_nowait()
            partes = orden.split(" ",2)

            if partes[0] == "SALIR":
                salir = True
                break

            if partes[0] == "PAUSAR":

                if len(partes)>=2 and partes[1]==sesion:
                    sesion = None
                    objetivo = None
                    perdido = False
                    ultimo_valido = None

            elif partes[0]=="ACTIVAR" and len(partes)==3:

                sesion = partes[1]
                nombre = json.loads(partes[2])

                objetivo = None
                perdido = True
                ultimo_valido = None

                try:

                    prefijo,tid,marca = nombre.split(":")
                    tid = int(tid)
                    marca = float(marca)

                    if (
                        prefijo == "MANUAL"
                        and 0 <= time.monotonic()-marca <= 0.8
                        and tid in historial.get(marca,{})
                        and tid in seguros
                        and tid in personas
                    ):

                        objetivo = tid
                        perdido = False
                        activacion_en_frame = True

                        print(
                            "MANUAL SELECCION ACEPTADA | ID "
                            + str(tid),
                            flush=True
                        )

                except (ValueError,TypeError,AttributeError):
                    pass

                if perdido:

                    print(
                        "MANUAL SELECCION RECHAZADA | "
                        "personas={} | objetivo={}".format(
                            cantidad,nombre
                        ),
                        flush=True
                    )

                print(
                    "[VISION] BUSCANDO OBJETIVO "+sesion,
                    flush=True
                )

        if salir:
            break


        accion = "STOP"
        estado_manual = "ESPERA"

        if sesion is None:

            memoria_manual.clear()

        else:

            if memoria_manual.get("sesion") != sesion:

                memoria_manual = {
                    "sesion":sesion
                }

            if perdido:

                estado_manual = "PERDIDO"

            else:

                estaba_en_pausa = memoria_manual.get(
                    "pausa", False
                )

                estado_manual = continuidad_manual(
                    memoria_manual,
                    objetivo,
                    personas,
                    seguros,
                    continuidad,
                    cantidad,
                    t,
                    time.monotonic()
                )

                if estado_manual == "PERDIDO":

                    perdido = True

                    print(
                        "MANUAL PERDIDA DEFINITIVA",
                        flush=True
                    )

                elif (
                    estado_manual == "ACTIVO"
                    and estaba_en_pausa
                ):

                    print(
                        "MANUAL TRACKID RECUPERADO: ID "
                        + str(objetivo),
                        flush=True
                    )

            if estado_manual == "ACTIVO":

                ultimo_valido = t

                x1,y1,x2,y2 = personas[objetivo]

                error = ((x1+x2)/2.0-w/2.0)/w
                tamano = (y2-y1)/float(h)

                if abs(error)<=0.30 and (
                    tamano>=0.65
                    or (y1<=2 and tamano>=0.55)
                ):
                    accion = "CENTRADO TORSO CERCA"

                elif error < -0.08:
                    accion = "GIRAR IZQUIERDA"

                elif error > 0.08:
                    accion = "GIRAR DERECHA"

                elif tamano<0.55 and y2<h-2:
                    accion = "CENTRADO TORSO LEJOS"

                else:
                    accion = "CENTRADO TORSO"

            mensaje = {
                "sesion":sesion,
                "tiempo":t,
                "nombre":nombre if estado_manual=="ACTIVO" else None,
                "id":objetivo if estado_manual=="ACTIVO" else None,
                "manual":estado_manual=="ACTIVO",
                "estado_manual":estado_manual,
                "accion":accion
            }

            if not activacion_en_frame or perdido:

                print(
                    "[VISION] Persona: TRACKID_REAL "+
                    json.dumps(mensaje),
                    flush=True
                )

        for tid,caja in personas.items():

            x1,y1,x2,y2 = caja

            seleccionado = tid==objetivo and estado_manual=="ACTIVO"

            color = (
                (0,255,0) if seleccionado
                else (255,180,0)
            )

            cv2.rectangle(
                frame,(x1,y1),(x2,y2),color,2
            )

            cv2.putText(
                frame,
                "ID "+str(tid),
                (x1,max(20,y1-8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,color,2
            )

        texto = (
            "OBJETIVO PERDIDO - DETENER Y RESELECCIONAR"
            if perdido else
            "RECUPERANDO OBJETIVO - MOTORES DETENIDOS"
            if estado_manual=="PAUSA" else
            "SELECCION MANUAL | "+accion
            if sesion else
            "HAZ CLIC EN LA PERSONA"
        )

        cv2.putText(
            frame,texto,(10,25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,(0,255,255),2
        )

        if time.monotonic()-ultimo>=0.15:

            ok,jpg = cv2.imencode(
                ".jpg",frame,
                [int(cv2.IMWRITE_JPEG_QUALITY),65]
            )

            if ok:

                with open(ruta+".tmp","wb") as f:
                    f.write(jpg.tobytes())

                meta = {
                    "fecha":os.path.getmtime(ruta+".tmp"),
                    "tiempo":t,
                    "cantidad":cantidad,
                    "personas":{
                        str(k):[
                            v[0]/float(w),v[1]/float(h),
                            v[2]/float(w),v[3]/float(h)
                        ]
                        for k,v in seguros.items()
                    }
                }

                if seguros:
                    historial[t] = dict(seguros)

                historial = {
                    k:v for k,v in historial.items()
                    if t-k<=1.0
                }

                meta["detectadas"] = {
                    str(k):[
                        v[0]/float(w),v[1]/float(h),
                        v[2]/float(w),v[3]/float(h)
                    ]
                    for k,v in personas.items()
                }

                historial_imagenes.append(dict(meta))

                historial_imagenes = [
                    m for m in historial_imagenes[-8:]
                    if 0 <= t-m["tiempo"] <= 1.0
                ]

                meta["frames"] = list(historial_imagenes)

                with open(ruta+".seleccion.tmp","w") as f:
                    json.dump(meta,f)

                os.replace(
                    ruta+".seleccion.tmp",
                    ruta+".seleccion.json"
                )

                os.replace(ruta+".tmp",ruta)

                ultimo = time.monotonic()

                if time.monotonic()-ultimo_aviso_preparado >= 1.0:
                    ultimo_aviso_preparado = time.monotonic()
                    os.write(
                        sys.stdout.fileno(),
                        b"\n[VISION] MANUAL LISTO\n"
                    )

finally:
    camara.release()
