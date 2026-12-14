# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
from detector_facial import DetectorFacial
from usuarios_york import archivos_foto

import cv2

# Reducir competencia por CPU con Vosk
cv2.setNumThreads(2)
cv2.setNumThreads(1)
import numpy as np
import os
import json
import sys
import queue
import threading
import time
import jetson_inference
import jetson_utils


def publicar_ultimo(buzon, elemento):
    """Un productor y un consumidor, con espacio para una sola imagen."""
    try:
        buzon.get_nowait()
    except queue.Empty:
        pass
    buzon.put_nowait(elemento)


def seleccionar_rostros(rostros, maximo=35):
    if len(rostros) <= maximo:
        return rostros
    indices = np.linspace(0, len(rostros) - 1, maximo, dtype=int)
    return [rostros[i] for i in indices]


def abrir_reconocimiento(ventana_principal=None,
                          sin_pantalla=False):

    class EtiquetaVirtual:

        def config(self, **datos):
            pass

    ruta_monitor = os.environ.get("YORK_MONITOR") if sin_pantalla else None
    imagenes_monitor = queue.Queue(maxsize=1)
    cerrar_monitor = threading.Event()
    resumen_vision = []
    ultima_publicacion = None
    ultimo_monitor = 0.0
    ultimo_motivo = None

    def publicar_monitor():
        try:
            # nice afecta a este hilo en Linux, sin alterar inferencia ni voz.
            os.nice(5)
        except OSError:
            pass
        inicio_resumen = time.monotonic()
        tiempos = []
        while not cerrar_monitor.is_set():
            try:
                frame = imagenes_monitor.get(timeout=0.1)
            except queue.Empty:
                continue
            inicio_jpeg = time.monotonic()
            try:
                alto, ancho = frame.shape[:2]
                escala = min(640.0 / ancho, 360.0 / alto, 1.0)
                tamano = max(1, int(ancho * escala)), max(1, int(alto * escala))
                vista = cv2.resize(frame, tamano) if tamano != (ancho, alto) else frame
                correcto, jpg = cv2.imencode(
                    ".jpg", vista, [int(cv2.IMWRITE_JPEG_QUALITY), 75]
                )
                if correcto:
                    with open(ruta_monitor + ".tmp", "wb") as archivo:
                        archivo.write(jpg.tobytes())
                    os.replace(ruta_monitor + ".tmp", ruta_monitor)
            except OSError:
                pass
            ahora = time.monotonic()
            tiempos.append((ahora - inicio_jpeg) * 1000)
            if ahora - inicio_resumen >= 2:
                print("[VISION] JPEG ms media/max={:.1f}/{:.1f}".format(
                    sum(tiempos) / len(tiempos), max(tiempos)
                ), flush=True)
                tiempos.clear()
                inicio_resumen = ahora

    # =====================================
    # CONFIGURACION
    # =====================================

    UMBRAL = (
        70 if sin_pantalla
        and os.environ.get("YORK_CORPORAL_PRUEBA") == "1"
        else 75
    )
    CONFIRMACIONES = 3
    MEMORIA_IDENTIDAD = 2.0
    LIMITE_CORPORAL = (
        float("inf") if sin_pantalla
        and os.environ.get("YORK_CORPORAL_PRUEBA") == "1"
        else MEMORIA_IDENTIDAD
    )
    ultima_confirmacion_facial = None

    identidad_solicitada = None
    identidad_fijada = None
    sesion_vision = None
    identidad = None
    objetivo = None
    candidato = None
    contador = 0
    ultima_imagen = None

    ruta = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "personas"
    )

    # Comprobar registros
    if not os.path.isdir(ruta):

        if sin_pantalla:
            raise RuntimeError("No hay personas registradas")

        messagebox.showwarning(
            "Aviso",
            "No hay personas registradas"
        )
        return

    # =====================================
    # CARGAR DETECTOR NEURONAL
    # =====================================

    print("Cargando FaceDetect...")

    detector = DetectorFacial()

    # DETECTOR CORPORAL CONFIGURABLE

    usar_peoplenet = (
        sin_pantalla
        and os.environ.get("YORK_CORPORAL_PRUEBA") == "1"
        and os.environ.get("YORK_PEOPLENET") == "1"
    )

    # PERFIL FISICO DE PRUEBA

    perfil_fisico = (
        sin_pantalla
        and os.environ.get("YORK_CORPORAL_PRUEBA") != "1"
        and os.environ.get("YORK_PERFIL_FISICO_PRUEBA") == "1"
    )

    if perfil_fisico:
        print(
            "[TRACKING] PERFIL FISICO OPTIMIZADO",
            flush=True
        )

    modelo_cuerpo = (
        "peoplenet-pruned"
        if usar_peoplenet
        else "ssd-mobilenet-v2"
    )

    umbral_persona = float(
        os.environ.get("YORK_PEOPLENET_UMBRAL", "0.65")
    ) if usar_peoplenet else 0.60

    umbral_red = (
        0.50 if usar_peoplenet else
        float(os.environ.get("YORK_SSD_UMBRAL", "0.60"))
        if sin_pantalla and (
            os.environ.get("YORK_CORPORAL_PRUEBA") == "1"
            or perfil_fisico
        )
        else 0.60
    )

    print(
        "[TRACKING] DETECTOR CORPORAL: {} | "
        "UMBRAL RED={} | UMBRAL PERSONA={}".format(
            modelo_cuerpo,
            umbral_red,
            umbral_persona if usar_peoplenet else umbral_red
        ),
        flush=True
    )

    red = jetson_inference.detectNet(
        modelo_cuerpo,
        threshold=umbral_red
    )

    # CLUSTERING NATIVO - SOLO SIMULACION

    if (
        sin_pantalla
        and not usar_peoplenet
        and (
            os.environ.get("YORK_CORPORAL_PRUEBA") == "1"
            or perfil_fisico
        )
        and os.environ.get("YORK_CLUSTERING")
    ):

        if hasattr(red, "SetClusteringThreshold"):

            agrupacion = float(
                os.environ["YORK_CLUSTERING"]
            )

            red.SetClusteringThreshold(agrupacion)

            print(
                "[TRACKING] CLUSTERING NATIVO:",
                red.GetClusteringThreshold(),
                flush=True
            )

        else:
            print(
                "[TRACKING] CLUSTERING NO DISPONIBLE",
                flush=True
            )

    # Crear modelo LBPH compatible con OpenCV 3.2

    if hasattr(cv2.face, "LBPHFaceRecognizer_create"):

        modelo = cv2.face.LBPHFaceRecognizer_create()

    elif hasattr(cv2.face, "createLBPHFaceRecognizer"):

        modelo = cv2.face.createLBPHFaceRecognizer()

    else:

        if sin_pantalla:
            raise RuntimeError("LBPH no disponible")

        messagebox.showerror(
            "Error",
            "LBPH no disponible"
        )
        return

    rostros = []
    etiquetas = []
    nombres = {}

    # =====================================
    # PREPARAR ROSTRO
    # =====================================

    def preparar(imagen):

        imagen = cv2.resize(imagen, (150, 150))

        imagen = cv2.equalizeHist(imagen)

        return imagen

    # =====================================
    # ENTRENAMIENTO
    # =====================================

    print("Procesando fotografias...")

    for identificador, persona in enumerate(
        sorted(os.listdir(ruta))
    ):

        carpeta = os.path.join(ruta, persona)

        if not os.path.isdir(carpeta):
            continue

        rostros_validos = []

        for archivo in archivos_foto(carpeta):

            # Cargar fotografia en color
            foto = cv2.imread(
                os.path.join(carpeta, archivo)
            )

            if foto is None:
                continue

            # Detectar rostro utilizando GPU
            caras = detector.detectar(foto)

            # Aceptar solamente un rostro
            if len(caras) != 1:
                continue

            x, y, w, h = caras[0]

            if w < 60 or h < 60:
                continue

            # Convertir a escala de grises
            gris = cv2.cvtColor(
                foto, cv2.COLOR_BGR2GRAY
            )

            # Recortar rostro
            rostro = gris[y:y+h, x:x+w]

            if rostro.size == 0:
                continue

            rostro = preparar(rostro)

            rostros_validos.append(rostro)

        seleccionados = seleccionar_rostros(
            rostros_validos,
            maximo=50 if os.environ.get("YORK_LBPH_50") == "1" else 35
        )
        if seleccionados:
            nombres[identificador] = persona
            rostros.extend(seleccionados)
            etiquetas.extend([identificador] * len(seleccionados))

        print("{}: {} de {} fotografias validas para LBPH".format(
            persona, len(seleccionados), len(rostros_validos)
        ))

    # Comprobar entrenamiento

    if not rostros:

        if sin_pantalla:
            raise RuntimeError("No se encontraron rostros validos")

        messagebox.showwarning(
            "Aviso",
            "No se encontraron rostros validos"
        )
        return

    modelo.train(
        rostros,
        np.array(etiquetas, dtype=np.int32)
    )

    print("Entrenamiento completado")

    # =====================================
    # ABRIR CAMARA
    # =====================================

    camara = cv2.VideoCapture(0)

    resolucion_prueba = (
        sin_pantalla
        and LIMITE_CORPORAL == float("inf")
        and os.environ.get("YORK_CAMARA_640") == "1"
    )

    camara.set(3, 640 if resolucion_prueba else 1280)
    camara.set(4, 480 if resolucion_prueba else 720)

    if not camara.isOpened():

        camara.release()

        if sin_pantalla:
            raise RuntimeError("Camara no disponible")

        messagebox.showerror(
            "Error",
            "Camara no disponible"
        )
        return

    # =====================================
    # INTERFAZ GRAFICA
    # =====================================

    tarea = None

    if sin_pantalla:

        estado = EtiquetaVirtual()
        instruccion = EtiquetaVirtual()
        proximidad = EtiquetaVirtual()

    else:

        ventana = tk.Toplevel(ventana_principal)

        ventana.title("YORK - Reconocimiento V3")
        ventana.geometry("700x720")
        ventana.configure(bg="#111827")
        ventana.grab_set()

        tarea = None

        tk.Label(
            ventana,
            text="RECONOCIMIENTO FACIAL V3",
            font=("Arial", 20, "bold"),
            bg="#111827",
            fg="white"
        ).pack(pady=10)

        # Visualizacion de camara

        pantalla = tk.Label(
            ventana,
            bg="black"
        )

        pantalla.pack(pady=5)

        # Estado del reconocimiento

        estado = tk.Label(
            ventana,
            text="Buscando rostro...",
            font=("Arial", 16, "bold"),
            bg="#111827",
            fg="white"
        )

        estado.pack(pady=10)

        instruccion = tk.Label(
            ventana,
            text="ACCION: STOP",
            font=("Arial", 16, "bold"),
            bg="#111827",
            fg="#eab308"
        )

        instruccion.pack(pady=5)

        proximidad = tk.Label(
            ventana,
            text="Posicion: -- | Tamano: --",
            bg="#111827",
            fg="white"
        )

        proximidad.pack(pady=5)


        # Informacion del entrenamiento

        tk.Label(
            ventana,
            text="Personas entrenadas: {}".format(
                len(set(etiquetas))
            ),
            bg="#111827",
            fg="#94a3b8"
        ).pack()

        tk.Label(
            ventana,
            text="Fotografias validas: {}".format(
                len(rostros)
            ),
            bg="#111827",
            fg="#94a3b8"
        ).pack()

        tk.Label(
            ventana,
            text="FaceDetect | LBPH | SSD-MobileNet",
            bg="#111827",
            fg="#22c55e"
        ).pack(pady=5)

        # =====================================
        # RECONOCIMIENTO EN TIEMPO REAL
        # =====================================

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


    def cobertura_hsv(a, b):

        inter = (
            max(0, min(a[2], b[2]) - max(a[0], b[0]))
            * max(0, min(a[3], b[3]) - max(a[1], b[1]))
        )

        area_a = (a[2]-a[0])*(a[3]-a[1])
        area_b = (b[2]-b[0])*(b[3]-b[1])
        minimo = min(area_a, area_b)

        return inter/minimo if minimo > 0 else 1.0

    def histograma_hsv(hsv, caja, otras, ancho, alto):

        if hsv is None:
            return None

        h, w = hsv.shape[:2]

        def escalar(c):
            return (
                max(0, min(w, int(c[0]*w/ancho))),
                max(0, min(h, int(c[1]*h/alto))),
                max(0, min(w, int(c[2]*w/ancho))),
                max(0, min(h, int(c[3]*h/alto)))
            )

        x1, y1, x2, y2 = caja
        dx = x2-x1
        dy = y2-y1

        a, b, c, d = escalar((
            x1 + 0.20*dx,
            y1 + 0.55*dy,
            x2 - 0.20*dx,
            y1 + 0.90*dy
        ))

        area = (c-a)*(d-b)

        if area < 100:
            return None

        mascara = np.zeros((h,w), dtype=np.uint8)
        mascara[b:d,a:c] = 255

        for otra in otras:
            a1,b1,c1,d1 = escalar(otra)
            mascara[b1:d1,a1:c1] = 0

        if cv2.countNonZero(mascara) < area*0.60:
            return None

        hist = cv2.calcHist(
            [hsv], [0,1,2], mascara,
            [12,4,4], [0,180,0,256,0,256]
        )

        cv2.normalize(
            hist, hist, alpha=1,
            norm_type=cv2.NORM_L1
        )

        return hist

    def permitir_hsv(
        identidad, token, ahora, mejor, segundo,
        personas, i, cajas, hsv, ancho, alto
    ):

        def resultado(aceptado, motivo):

            anterior, tiempo_log = getattr(
                actualizar, "_ultimo_hsv_diag", (None, 0)
            )

            if motivo != anterior or ahora-tiempo_log >= 1.0:

                print(
                    "[TRACKING] HSV | objetivo={} | "
                    "aceptado={} | motivo={}".format(
                        identidad, aceptado, motivo
                    ),
                    flush=True
                )

                actualizar._ultimo_hsv_diag = (motivo, ahora)

            return aceptado

        referencia = getattr(
            actualizar, "_referencia_hsv", None
        )

        if referencia is None:
            return resultado(False, "SIN REFERENCIA")

        if hsv is None:
            return resultado(False, "SIN IMAGEN HSV")

        if len(personas) != 2 or len(cajas) != 2:
            return resultado(False, "CANTIDAD DE CUERPOS")

        if mejor < 0.80:
            return resultado(False, "IOU INSUFICIENTE")

        if mejor-segundo < 0.55:
            return resultado(False, "OBJETIVO AMBIGUO")

        sesion, nombre, tiempo, hist_ref = referencia

        if sesion != token or nombre != identidad:
            return resultado(False, "IDENTIDAD O SESION DISTINTA")

        edad = ahora-tiempo

        if not 0 <= edad <= 60.0:
            return resultado(False, "REFERENCIA VENCIDA")

        cuerpo = personas[i]
        otro = personas[1-i]

        cobertura = cobertura_hsv(cuerpo, otro)

        if cobertura > 0.40:
            return resultado(False, "SUPERPOSICION EXCESIVA")

        hist_obj = histograma_hsv(
            hsv, cuerpo, [otro], ancho, alto
        )

        hist_otro = histograma_hsv(
            hsv, otro, [cuerpo], ancho, alto
        )

        if hist_obj is None or hist_otro is None:
            return resultado(False, "AREA CORPORAL INSUFICIENTE")

        dist_obj = cv2.compareHist(
            hist_ref, hist_obj,
            cv2.HISTCMP_BHATTACHARYYA
        )

        dist_otro = cv2.compareHist(
            hist_ref, hist_otro,
            cv2.HISTCMP_BHATTACHARYYA
        )

        margen = dist_otro-dist_obj

        aceptacion_firme = (
            dist_obj <= 0.28
            and margen >= 0.15
        )

        previo = getattr(
            actualizar, "_hsv_firme", None
        )

        histeresis = (
            not aceptacion_firme
            and previo is not None
            and previo[0] == token
            and previo[1] == identidad
            and 0 < ahora-previo[2] <= 0.30
            and previo[3] == objetivo
            and mejor >= 0.85
            and dist_obj <= 0.32
            and margen >= 0.25
        )

        aceptado = aceptacion_firme or histeresis

        if aceptacion_firme:

            actualizar._hsv_firme = (
                token, identidad, ahora, cuerpo
            )

        elif histeresis:

            print(
                "[TRACKING] HSV HISTERESIS | "
                "objetivo={} | distancia={:.3f} | "
                "margen={:.3f}".format(
                    identidad, dist_obj, margen
                ),
                flush=True
            )

        return resultado(
            aceptado,
            "superposicion={:.1f}% | edad={:.1f}s | "
            "dist_obj={:.3f} | dist_otro={:.3f}".format(
                cobertura*100,
                edad,
                dist_obj,
                dist_otro
            )
        )


    def filtrar_compuestas(cajas, objetivo):

        if len(cajas) != 3 or objetivo is None:
            return cajas

        def area(c):
            return (c[2]-c[0])*(c[3]-c[1])

        descartables = []

        for i, grande in enumerate(cajas):

            otras = [
                c for j, c in enumerate(cajas)
                if j != i
            ]

            a, b = otras

            if (
                area(grande) < 1.35*max(area(a),area(b))
                or cobertura_hsv(grande,a) < 0.80
                or cobertura_hsv(grande,b) < 0.80
                or cobertura_hsv(a,b) > 0.20
            ):
                continue

            valores = sorted(
                calcular_iou(objetivo,c)
                for c in otras
            )

            segundo, mejor = valores

            if (
                mejor >= 0.65
                and mejor-segundo >= 0.25
                and mejor-calcular_iou(objetivo,grande) >= 0.20
            ):
                descartables.append(i)

        if len(descartables) != 1:
            return cajas

        return [
            c for i,c in enumerate(cajas)
            if i != descartables[0]
        ]

    def actualizar(captura=None):

        nonlocal tarea
        nonlocal identidad, objetivo, identidad_fijada
        nonlocal ultima_confirmacion_facial
        nonlocal candidato, contador
        nonlocal ultima_imagen
        nonlocal ultima_publicacion, ultimo_monitor, ultimo_motivo

        if captura is None:
            ahora = time.monotonic()
            correcto, frame = camara.read()
            fin_captura = time.monotonic()
        else:
            ahora, fin_captura, frame = captura
            correcto = True

        if (
            ultima_imagen is not None
            and ahora - ultima_imagen > 1.0
        ):
            identidad = None
            objetivo = None
            candidato = None
            contador = 0

        intervalo_corporal = (
            ahora - ultima_imagen
            if ultima_imagen is not None
            else float("inf")
        )

        ultima_imagen = ahora

        if correcto:

            alto, ancho = frame.shape[:2]

            if intervalo_corporal == float("inf"):
                print(
                    "[TRACKING] CAMARA REAL: {}x{} | LIMITE CORPORAL={}".format(
                        ancho, alto, LIMITE_CORPORAL
                    ),
                    flush=True
                )

            # Deteccion de cuerpos

            rgb = cv2.cvtColor(
                frame, cv2.COLOR_BGR2RGB
            )

            gpu = jetson_utils.cudaFromNumpy(
                np.ascontiguousarray(rgb)
            )

            gpu_cuerpo = gpu
            escala_x = 1.0
            escala_y = 1.0

            if (
                sin_pantalla
                and LIMITE_CORPORAL == float("inf")
                and os.environ.get("YORK_CUERPO_960") == "1"
                and ancho > 960
            ):

                reducido = cv2.resize(
                    rgb, (960, 540),
                    interpolation=cv2.INTER_AREA
                )

                escala_x = ancho / 960.0
                escala_y = alto / 540.0

                gpu_cuerpo = jetson_utils.cudaFromNumpy(
                    np.ascontiguousarray(reducido)
                )

                if not getattr(
                    actualizar,
                    "_resolucion_cuerpo_log",
                    False
                ):

                    print(
                        "[TRACKING] OPTIMIZACION | "
                        "CUERPO=960x540 | ROSTRO={}x{}".format(
                            ancho, alto
                        ),
                        flush=True
                    )

                    actualizar._resolucion_cuerpo_log = True

            detecciones = red.Detect(
                gpu_cuerpo, overlay="none"
            )

            personas = []
            confianza_cuerpos = {}

            for d in detecciones:

                if red.GetClassDesc(d.ClassID).lower() != "person":
                    continue

                if (
                    usar_peoplenet
                    and float(d.Confidence) < umbral_persona
                ):
                    continue

                caja = (
                    max(0, int(d.Left * escala_x)),
                    max(0, int(d.Top * escala_y)),
                    min(ancho, int(d.Right * escala_x)),
                    min(alto, int(d.Bottom * escala_y))
                )

                if caja[2] > caja[0] and caja[3] > caja[1]:
                    personas.append(caja)
                    confianza_cuerpos[caja] = float(
                        getattr(d, "Confidence", 0.0)
                    )

            cuerpos_brutos = len(personas)
            if (
                sin_pantalla
                and LIMITE_CORPORAL == float("inf")
                and os.environ.get("YORK_FILTRO_COMPUESTO") == "1"
                and identidad is not None
            ):

                filtradas = filtrar_compuestas(
                    personas, objetivo
                )

                if len(filtradas) < len(personas):

                    if ahora-getattr(
                        actualizar,
                        "_ultimo_compuesto",
                        0
                    ) >= 1.0:

                        print(
                            "[TRACKING] FILTRO COMPUESTO | "
                            "detecciones={} -> {}".format(
                                len(personas),
                                len(filtradas)
                            ),
                            flush=True
                        )

                        actualizar._ultimo_compuesto = ahora

                    personas = filtradas

            cajas_hsv = list(personas)
            imagen_hsv = None

            if sin_pantalla and LIMITE_CORPORAL == float("inf"):

                imagen_hsv = cv2.cvtColor(
                    cv2.resize(
                        frame, (320,180),
                        interpolation=cv2.INTER_AREA
                    ),
                    cv2.COLOR_BGR2HSV
                )

                imagen_hsv[:,:,0][imagen_hsv[:,:,1] < 40] = 0

            # Filtrar posibles detecciones duplicadas.
            # Exclusivamente en simulacion experimental.
            if (
                sin_pantalla
                and LIMITE_CORPORAL == float("inf")
                and os.environ.get("YORK_DUPLICADOS_V2") != "1"
                and identidad is not None
                and objetivo is not None
                and len(personas) == 2
            ):
                a, b = personas

                ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
                iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))

                interseccion = ix * iy

                area_a = (a[2]-a[0]) * (a[3]-a[1])
                area_b = (b[2]-b[0]) * (b[3]-b[1])

                cobertura = interseccion / float(min(area_a, area_b))

                iou = calcular_iou(a, b)
                continuidad_a = calcular_iou(a, objetivo)
                continuidad_b = calcular_iou(b, objetivo)

                centro_a = (a[0]+a[2])/2.0
                centro_b = (b[0]+b[2])/2.0

                ancho_max = max(a[2]-a[0], b[2]-b[0])

                alineadas = (
                    abs(centro_a-centro_b) <= ancho_max*0.25
                )

                duplicadas = (
                    (iou >= 0.55 or cobertura >= 0.90)
                    and alineadas
                    and continuidad_a >= 0.35
                    and continuidad_b >= 0.35
                )

                if duplicadas:
                    personas = [
                        a if continuidad_a >= continuidad_b else b
                    ]

                    print(
                        "[TRACKING] POSIBLE DUPLICADO FILTRADO | "
                        "IoU={:.2f} | cobertura={:.2f}".format(
                            iou, cobertura
                        ),
                        flush=True
                    )

            # Deteccion facial

            predicciones_multi = {}

            # Seguimiento selectivo experimental.
            multi_prueba = (
                sin_pantalla
                and LIMITE_CORPORAL == float("inf")
            )

            caras = (
                detector.detectar(frame, gpu=gpu)
                if not sin_pantalla
                or len(personas) == 1
                or (multi_prueba and len(personas) > 1)
                else []
            )

            duplicado_validado = False

            # FILTRO DUPLICADOS V2 - SOLO SIMULACION
            if (
                sin_pantalla
                and LIMITE_CORPORAL == float("inf")
                and os.environ.get("YORK_DUPLICADOS_V2") == "1"
                and cuerpos_brutos == 2
                and len(personas) == 2
            ):
                a, b = personas

                iou = calcular_iou(a, b)

                cobertura = cobertura_hsv(a, b)

                dx = abs(
                    (a[0]+a[2])/2.0 -
                    (b[0]+b[2])/2.0
                )

                dy = abs(
                    (a[1]+a[3])/2.0 -
                    (b[1]+b[3])/2.0
                )

                ancho_max = max(
                    a[2]-a[0], b[2]-b[0]
                )

                alto_max = max(
                    a[3]-a[1], b[3]-b[1]
                )

                rostro_compartido = False

                if len(caras) == 1:

                    x, y, w, h = caras[0]
                    cx = x + w/2.0
                    cy = y + h/2.0

                    rostro_compartido = (
                        w >= 60 and h >= 60
                        and all(
                            c[0] <= cx <= c[2]
                            and c[1] <= cy <=
                            c[1]+(c[3]-c[1])*0.60
                            for c in personas
                        )
                    )

                continuidad = (
                    identidad is None
                    or (
                        objetivo is not None
                        and calcular_iou(a, objetivo) >= 0.35
                        and calcular_iou(b, objetivo) >= 0.35
                    )
                )

                duplicado = (
                    rostro_compartido
                    and (iou >= 0.55 or cobertura >= 0.90)
                    and dx <= ancho_max*0.25
                    and dy <= alto_max*0.25
                    and continuidad
                )

                if duplicado:

                    if identidad is not None:

                        elegida = max(
                            personas,
                            key=lambda c: calcular_iou(
                                c, objetivo
                            )
                        )

                    else:

                        elegida = max(
                            personas,
                            key=lambda c: confianza_cuerpos.get(
                                c, 0.0
                            )
                        )

                    personas = [elegida]
                    duplicado_validado = True

                if ahora-getattr(
                    actualizar, "_log_duplicados_v2", 0.0
                ) >= 0.7:

                    actualizar._log_duplicados_v2 = ahora

                    print(
                        "[TRACKING] DUPLICADOS V2 | "
                        "filtrado={} | IoU={:.3f} | "
                        "cobertura={:.3f} | rostros={} | "
                        "rostro_compartido={} | "
                        "confianzas={}".format(
                            duplicado,
                            iou,
                            cobertura,
                            len(caras),
                            rostro_compartido,
                            confianza_cuerpos
                        ),
                        flush=True
                    )



            # FILTRO DUPLICADOS V3 - SOLO SIMULACION
            if (
                multi_prueba
                and os.environ.get("YORK_DUPLICADOS_V3") == "1"
                and cuerpos_brutos == 2
                and len(personas) == 2
                and len(caras) == 0
                and identidad is not None
                and objetivo is not None
                and ultima_confirmacion_facial is not None
            ):
                previo_v3 = getattr(
                    actualizar, "_ultimo_cuerpo_valido", None
                )

                edad_v3 = ahora - ultima_confirmacion_facial

                a, b = personas

                cobertura_v3 = cobertura_hsv(a, b)
                iou_v3 = calcular_iou(a, b)

                ordenadas_v3 = sorted(
                    personas,
                    key=lambda c: calcular_iou(objetivo, c),
                    reverse=True
                )

                mejor_v3, otra_v3 = ordenadas_v3

                continuidad_v3 = calcular_iou(
                    objetivo, mejor_v3
                )

                segunda_v3 = calcular_iou(
                    objetivo, otra_v3
                )

                confianza_v3 = confianza_cuerpos.get(
                    mejor_v3, 0.0
                )

                confianza_otra_v3 = confianza_cuerpos.get(
                    otra_v3, 0.0
                )

                aceptar_v3 = (
                    previo_v3 is not None
                    and previo_v3[:2] == (identidad, objetivo)
                    and 0 <= ahora - previo_v3[2] <= 0.30
                    and not getattr(
                        actualizar, "_pausa_corporal", False
                    )
                    and 0 <= edad_v3 <= 5.0
                    and 0 < intervalo_corporal <= 0.30
                    and cobertura_v3 >= 0.95
                    and iou_v3 >= 0.45
                    and continuidad_v3 >= 0.85
                    and continuidad_v3 - segunda_v3 >= 0.20
                    and confianza_v3 >= 0.80
                    and confianza_v3 - confianza_otra_v3 >= 0.15
                )

                if aceptar_v3:
                    personas = [mejor_v3]
                    duplicado_validado = True

                if ahora - getattr(
                    actualizar, "_log_v3", 0.0
                ) >= 0.7:

                    actualizar._log_v3 = ahora

                    print(
                        "[TRACKING] DUPLICADOS V3 | "
                        "aceptado={} | objetivo={} | "
                        "cobertura={:.3f} | IoU={:.3f} | "
                        "continuidad={:.3f} | segunda={:.3f} | "
                        "confianza={:.3f} | otra={:.3f} | "
                        "edad={:.2f}s".format(
                            aceptar_v3,
                            identidad,
                            cobertura_v3,
                            iou_v3,
                            continuidad_v3,
                            segunda_v3,
                            confianza_v3,
                            confianza_otra_v3,
                            edad_v3
                        ),
                        flush=True
                    )

            if multi_prueba and len(personas) > 1:

                cantidad_personas = len(personas)

                requerido = (
                    identidad_fijada
                    or identidad_solicitada
                    or identidad
                )

                gris_multi = cv2.cvtColor(
                    frame, cv2.COLOR_BGR2GRAY
                )

                rostros_por_cuerpo = [
                    [] for _ in personas
                ]

                coincidencias_multi = []
                nombres_vistos = []

                def separado(indice):

                    a = personas[indice]

                    for j, b in enumerate(personas):

                        if j == indice:
                            continue

                        ix = max(
                            0, min(a[2], b[2])-max(a[0], b[0])
                        )

                        iy = max(
                            0, min(a[3], b[3])-max(a[1], b[1])
                        )

                        area_a = (a[2]-a[0])*(a[3]-a[1])
                        area_b = (b[2]-b[0])*(b[3]-b[1])

                        cobertura = ix*iy / float(
                            min(area_a, area_b)
                        )

                        if cobertura > 0.20:
                            return False

                    return True

                # Asociar cada rostro con su cuerpo.
                for k, (x, y, w, h) in enumerate(caras):

                    cx = x+w/2.0
                    cy = y+h/2.0

                    asociados = []

                    for i, caja in enumerate(personas):

                        x1, y1, x2, y2 = caja

                        if (
                            x1 <= cx <= x2
                            and y1 <= cy <= y1+(y2-y1)*0.6
                        ):
                            asociados.append(i)
                            rostros_por_cuerpo[i].append(k)

                    if w < 60 or h < 60:
                        continue

                    rostro = gris_multi[y:y+h, x:x+w]

                    if rostro.size == 0:
                        continue

                    identificador, distancia = modelo.predict(
                        preparar(rostro)
                    )

                    predicciones_multi[(x, y, w, h)] = (
                        identificador, distancia
                    )

                    if (
                        distancia < UMBRAL
                        and identificador in nombres
                    ):

                        nombre = nombres[identificador]
                        nombres_vistos.append(nombre)

                        if (
                            len(asociados) == 1
                            and (requerido is None or nombre == requerido)
                        ):

                            coincidencias_multi.append(
                                (asociados[0], k, nombre)
                            )

                seleccionado = None
                caras_seleccionadas = []
                motivo_multi = None

                # Prioridad 1: identidad facial del objetivo.
                if len(coincidencias_multi) == 1:

                    i, k, nombre = coincidencias_multi[0]

                    unico = (
                        nombres_vistos.count(nombre) == 1
                        and (
                            requerido is not None
                            or len(nombres_vistos) == 1
                        )
                    )

                    if (
                        unico
                        and separado(i)
                        and len(rostros_por_cuerpo[i]) == 1
                    ):

                        seleccionado = i
                        caras_seleccionadas = [caras[k]]
                        motivo_multi = "ROSTRO"

                # Prioridad 2: continuidad corporal.
                elif (
                    not coincidencias_multi
                    and identidad is not None
                    and objetivo is not None
                    and identidad not in nombres_vistos
                    and intervalo_corporal <= 0.30
                ):

                    candidatos_multi = sorted(
                        [
                            (calcular_iou(objetivo, caja), i)
                            for i, caja in enumerate(personas)
                        ],
                        reverse=True
                    )

                    mejor, i = candidatos_multi[0]
                    segundo = candidatos_multi[1][0]

                    indices_rostros = rostros_por_cuerpo[i]

                    rostro_no_identificable = not indices_rostros
                    estado_rostro = "SIN ROSTRO"

                    if len(indices_rostros) == 1:

                        k = indices_rostros[0]

                        asociacion_unica = sum(
                            k in lista
                            for lista in rostros_por_cuerpo
                        ) == 1

                        prediccion = predicciones_multi.get(
                            tuple(caras[k])
                        )

                        rostro_no_identificable = (
                            asociacion_unica
                            and prediccion is not None
                            and prediccion[1] >= UMBRAL
                        )

                        estado_rostro = (
                            "NO IDENTIFICABLE"
                            if rostro_no_identificable
                            else "IDENTIDAD INSEGURA"
                        )

                    elif len(indices_rostros) > 1:
                        estado_rostro = "VARIOS ROSTROS"

                    ultimo_diag = getattr(
                        actualizar, "_ultimo_diag_multi", 0
                    )

                    if ahora - ultimo_diag >= 1.0:

                        print(
                            "[TRACKING] CONTINUIDAD | "
                            "IoU={:.3f} | segundo={:.3f} | "
                            "separado={} | rostro={}".format(
                                mejor,
                                segundo,
                                separado(i),
                                estado_rostro
                            ),
                            flush=True
                        )

                        actualizar._ultimo_diag_multi = ahora

                    if (
                        mejor >= 0.65
                        and mejor-segundo >= 0.25
                        and rostro_no_identificable
                        and (
                            separado(i)
                            or (
                                sin_pantalla
                                and LIMITE_CORPORAL == float("inf")
                                and permitir_hsv(
                                    identidad,
                                    sesion_vision,
                                    ahora,
                                    mejor,
                                    segundo,
                                    personas,
                                    i,
                                    cajas_hsv,
                                    imagen_hsv,
                                    ancho,
                                    alto
                                )
                            )
                        )
                    ):

                        seleccionado = i
                        motivo_multi = "CONTINUIDAD CORPORAL"

                # Diagnosticar asociaciones inseguras.
                salto_corporal = (
                    seleccionado is not None
                    and objetivo is not None
                    and calcular_iou(
                        objetivo, personas[seleccionado]
                    ) < 0.35
                )

                if identidad is not None and (
                    seleccionado is None or salto_corporal
                ):

                    ultimo = getattr(
                        actualizar, "_ultimo_diag_asociacion", 0
                    )

                    if salto_corporal or ahora - ultimo >= 0.5:

                        detalles = []

                        for k, cara in enumerate(caras):

                            pred = predicciones_multi.get(tuple(cara))

                            asociados = [
                                i for i, lista
                                in enumerate(rostros_por_cuerpo)
                                if k in lista
                            ]

                            detalles.append({
                                "rostro": tuple(int(v) for v in cara),
                                "nombre": nombres.get(pred[0], "?")
                                    if pred is not None else "?",
                                "LBPH": round(pred[1], 1)
                                    if pred is not None else None,
                                "cuerpos": asociados
                            })

                        print(
                            "[TRACKING] ASOCIACION | "
                            "objetivo={} | salto={} | "
                            "seleccion={} | anterior={} | "
                            "cajas={} | rostros={}".format(
                                identidad,
                                salto_corporal,
                                seleccionado,
                                objetivo,
                                personas,
                                detalles
                            ),
                            flush=True
                        )

                        actualizar._ultimo_diag_asociacion = ahora

                # Entregar exclusivamente el objetivo seleccionado.
                if seleccionado is not None:

                    personas = [personas[seleccionado]]
                    caras = caras_seleccionadas

                    ultimo_multi = getattr(
                        actualizar, "_ultimo_multi_log", 0
                    )

                    if ahora-ultimo_multi >= 2.0:

                        print(
                            "[TRACKING] MULTIPERSONA | "
                            "personas={} | objetivo={} | metodo={}".format(
                                cantidad_personas,
                                requerido,
                                motivo_multi
                            ),
                            flush=True
                        )

                        actualizar._ultimo_multi_log = ahora

                # Si no existe un objetivo seguro, se conserva
                # la escena ambigua y el supervisor ordena STOP.
            fin_inferencia = time.monotonic()


            coincidencias = []
            rostro_visible = False
            distancia_actual = None
            tiempo_lbph = 0.0

            # Evitar transferir identidad
            # entre personas diferentes

            escena_univoca = len(personas) == 1 and (
                not sin_pantalla or len(caras) <= 1
            )
            experimental = (
                sin_pantalla
                and LIMITE_CORPORAL == float("inf")
            )

            ultimo = getattr(
                actualizar, "_ultimo_cuerpo_valido", None
            )

            estaba_en_pausa = getattr(
                actualizar, "_pausa_corporal", False
            )

            recuperable = (
                experimental
                and identidad is not None
                and objetivo is not None
                and ultimo is not None
                and ultimo[:2] == (identidad, objetivo)
                and 0 <= ahora - ultimo[2] <= (
                    0.60 if os.environ.get(
                        "YORK_RECUPERACION_600"
                    ) == "1" else 0.30
                )
            )

            pausa_corporal = (
                recuperable and cuerpos_brutos == 0
            )

            if pausa_corporal and not estaba_en_pausa:
                print(
                    "[TRACKING] PAUSA CORPORAL | STOP",
                    flush=True
                )

            if experimental and estaba_en_pausa and not pausa_corporal:

                recuperacion = (
                    recuperable
                    and cuerpos_brutos == 1
                    and escena_univoca
                    and calcular_iou(objetivo, personas[0]) >= 0.65
                )


                print(
                    "[TRACKING] RECUPERACION V2 | "
                    "aceptada={} | edad={:.3f}s | "
                    "IoU={:.3f} | cuerpos={} | "
                    "rostros={} | recuperable={}".format(
                        recuperacion,
                        ahora - ultimo[2]
                        if ultimo is not None else -1.0,
                        calcular_iou(objetivo, personas[0])
                        if objetivo is not None
                        and len(personas) == 1 else 0.0,
                        cuerpos_brutos,
                        len(caras),
                        recuperable
                    ),
                    flush=True
                )

                if recuperacion:
                    print(
                        "[TRACKING] CANDIDATO A RECUPERACION CORPORAL",
                        flush=True
                    )
                else:
                    identidad = None
                    objetivo = None
                    candidato = None
                    contador = 0

                    print(
                        "[TRACKING] RECUPERACION RECHAZADA",
                        flush=True
                    )

            if not escena_univoca and not pausa_corporal:

                if identidad is not None:
                    print(
                        "[TRACKING] ESCENA AMBIGUA | cuerpos={} | rostros={} | cajas={}".format(
                            len(personas), len(caras), personas
                        ),
                        flush=True
                    )

                identidad = None
                objetivo = None
                candidato = None
                contador = 0

            caras_para_identificar = caras if escena_univoca or not sin_pantalla else ()
            gris = (
                cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                if len(caras_para_identificar) > 0
                else None
            )

            for x, y, w, h in caras_para_identificar:

                if w < 60 or h < 60:
                    continue

                rostro = gris[y:y+h, x:x+w]

                if rostro.size == 0:
                    continue

                inicio_lbph = time.monotonic()
                clave_rostro = (x, y, w, h)

                if clave_rostro in predicciones_multi:
                    identificador, distancia = predicciones_multi[clave_rostro]
                else:
                    identificador, distancia = modelo.predict(
                        preparar(rostro)
                    )
                tiempo_lbph += time.monotonic() - inicio_lbph

                nombre = "Desconocido"
                color = (0, 0, 255)

                if (
                    distancia < UMBRAL
                    and identificador in nombres
                ):
                    nombre = nombres[identificador]
                    color = (0, 255, 255)

                if len(personas) == 1:

                    x1, y1, x2, y2 = personas[0]

                    cx = x + w / 2
                    cy = y + h / 2

                    pertenece = (
                        x1 <= cx <= x2
                        and y1 <= cy <= y1+(y2-y1)*0.6
                    )

                    if pertenece:

                        rostro_visible = True
                        distancia_actual = distancia

                        if distancia < UMBRAL and identificador in nombres:
                            coincidencias.append(nombre)

                cv2.rectangle(
                    frame, (x,y), (x+w,y+h),
                    color, 2
                )

                cv2.putText(
                    frame,
                    "{} - {:.1f}".format(
                        nombre, distancia
                    ),
                    (x, max(20,y-10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, color, 2
                )

            confirmado = False
            reconfirmando = False
            iou_continuidad = 0.0

            if escena_univoca:

                cuerpo = personas[0]

                coincidencias = set(coincidencias)

                # Comprobar continuidad corporal

                if identidad is not None:

                    continuidad = (
                        objetivo is not None
                        and calcular_iou(
                            objetivo, cuerpo
                        ) >= 0.35
                    )

                    contradiccion = any(
                        n != identidad
                        for n in coincidencias
                    )

                    if contradiccion and sin_pantalla:
                        print(
                            "[TRACKING] CONTRADICCION FACIAL | "
                            "objetivo={} | reconocido={} | LBPH={}".format(
                                identidad,
                                sorted(coincidencias),
                                distancia_actual
                            ),
                            flush=True
                        )

                    rostro_coincide = identidad in coincidencias

                    edad_identidad = (
                        ahora - ultima_confirmacion_facial
                        if ultima_confirmacion_facial is not None
                        else float("inf")
                    )

                    cuerpo_inseguro = (
                        not rostro_coincide
                        and (
                            intervalo_corporal > 0.50
                            or objetivo is None
                            or calcular_iou(objetivo, cuerpo) < 0.50
                        )
                    )

                    necesita_reconfirmar = (
                        rostro_coincide
                        and edad_identidad > LIMITE_CORPORAL
                    )

                    # PAUSA IOU - SOLO SIMULACION

                    pausa_iou = (
                        experimental
                        and os.environ.get("YORK_PAUSA_IOU") == "1"
                        and recuperable
                        and cuerpos_brutos == 1
                        and len(personas) == 1
                        and len(caras) == 0
                        and objetivo is not None
                        and not estaba_en_pausa
                        and not contradiccion
                        and not rostro_coincide
                        and 0 < intervalo_corporal <= 0.30
                        and 0 <= edad_identidad <= 5.0
                        and 0.35 <= calcular_iou(objetivo, cuerpo) < 0.50
                    )

                    if pausa_iou:

                        pausa_corporal = True
                        confirmado = False

                        print(
                            "[TRACKING] PAUSA IOU | STOP | "
                            "objetivo={} | IoU={:.3f}".format(
                                identidad,
                                calcular_iou(objetivo, cuerpo)
                            ),
                            flush=True
                        )

                    elif (
                        not continuidad
                        or contradiccion
                        or cuerpo_inseguro
                        or necesita_reconfirmar
                    ):

                        iou_actual = (
                            calcular_iou(objetivo, cuerpo)
                            if objetivo is not None else 0.0
                        )

                        print(
                            "[TRACKING] PERDIDA | IoU={:.3f} | intervalo={:.3f}s | "
                            "contradiccion={} | rostro={} | cuerpo_inseguro={} | "
                            "reconfirmar={} | limite={}".format(
                                iou_actual,
                                intervalo_corporal,
                                contradiccion,
                                rostro_coincide,
                                cuerpo_inseguro,
                                necesita_reconfirmar,
                                LIMITE_CORPORAL
                            ),
                            flush=True
                        )

                        identidad = None
                        objetivo = None
                        candidato = None
                        contador = 0

                    else:

                        iou_continuidad = (
                            calcular_iou(objetivo, cuerpo)
                            if objetivo is not None else 0.0
                        )

                        objetivo = cuerpo

                        confirmado = (
                            identidad in coincidencias
                        )

                        if confirmado:
                            ultima_confirmacion_facial = ahora

                        elif (
                            ultima_confirmacion_facial is None
                            or ahora - ultima_confirmacion_facial
                            > LIMITE_CORPORAL
                        ):
                            identidad = None
                            objetivo = None
                            candidato = None
                            contador = 0
                            ultima_confirmacion_facial = None

                # Identificacion inicial

                if identidad is None:

                    nombre_requerido = identidad_fijada or identidad_solicitada
                    if (
                        not experimental
                        or nombre_requerido is not None
                        or cuerpos_brutos == 1
                    ) and len(coincidencias) == 1 and (
                        nombre_requerido is None or nombre_requerido in coincidencias
                    ):

                        nombre = next(iter(coincidencias))
                        reconfirmando = identidad_fijada == nombre

                        if (
                            nombre == candidato
                            and objetivo is not None
                            and calcular_iou(
                                objetivo, cuerpo
                            ) >= 0.35
                        ):

                            contador += 1

                        else:

                            candidato = nombre
                            contador = 1

                        objetivo = cuerpo

                        if contador >= CONFIRMACIONES:

                            identidad = nombre
                            confirmado = True
                            ultima_confirmacion_facial = ahora

                    else:

                        candidato = None
                        objetivo = None
                        contador = 0

            # Mostrar cuerpos independientemente del rostro

            for x1, y1, x2, y2 in personas:

                if (
                    identidad is not None
                    and objetivo == (x1, y1, x2, y2)
                ):
                    continue

                cv2.rectangle(
                    frame,
                    (x1, y1),
                    (x2, y2),
                    (255, 191, 0),
                    2
                )

                cv2.putText(
                    frame,
                    "CUERPO DETECTADO",
                    (x1, max(20, y1-25)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 191, 0),
                    2
                )

            # Mostrar identidad persistente

            if identidad is not None and objetivo is not None:

                x1, y1, x2, y2 = objetivo

                if confirmado:

                    color = (0, 255, 0)
                    mensaje = "Identidad reconocida"
                    fg = "#22c55e"

                else:

                    color = (255, 150, 0)
                    mensaje = "Identidad en seguimiento"
                    fg = "#38bdf8"

                cv2.rectangle(
                    frame,
                    (x1,y1),
                    (x2,y2),
                    color, 3
                )

                cv2.putText(
                    frame,
                    identidad,
                    (x1,max(25,y1-10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,color,2
                )

                estado.config(
                    text=mensaje + ": " + identidad,
                    fg=fg
                )

            elif contador > 0:

                estado.config(
                    text="Confirmando identidad: {}/{}".format(
                        contador, CONFIRMACIONES
                    ),
                    fg="#eab308"
                )

            elif len(personas) > 1:

                estado.config(
                    text="Varias personas: identidad no asegurada",
                    fg="#eab308"
                )

            else:

                estado.config(
                    text="Buscando identidad...",
                    fg="#ef4444"
                )

            # =====================================
            # SEGUIMIENTO VISUAL SIMULADO
            # =====================================

            accion = "STOP"
            detalle = "Sin objetivo"

            ajuste_movimiento = (
                sin_pantalla
                and os.environ.get("YORK_AJUSTE_MOVIMIENTO") == "1"
            )

            zona = int(
                ancho * (0.15 if ajuste_movimiento else 0.10)
            )

            umbral_avance = (
                0.60 if ajuste_movimiento else 0.55
            )

            cv2.line(
                frame,
                (ancho//2-zona, 0),
                (ancho//2-zona, alto),
                (255,255,255), 1
            )

            cv2.line(
                frame,
                (ancho//2+zona, 0),
                (ancho//2+zona, alto),
                (255,255,255), 1
            )

            if identidad is not None and objetivo is not None:

                x1, y1, x2, y2 = objetivo

                centro = (x1+x2)//2

                error = centro-ancho//2

                tamano = (y2-y1)/float(alto)

                cv2.circle(
                    frame,
                    (centro,(y1+y2)//2),
                    6,(0,255,255),-1
                )

                if tamano >= 0.85:

                    accion = "STOP - MUY CERCA"

                elif error < -zona:

                    accion = "GIRAR IZQUIERDA"

                elif error > zona:

                    accion = "GIRAR DERECHA"

                elif tamano < umbral_avance:

                    accion = "AVANZAR"

                else:

                    accion = "MANTENER POSICION"

                detalle = (
                    "Error: {} px | Tamano: {:.1f}%"
                    .format(error,tamano*100)
                )

            if (
                ajuste_movimiento
                and identidad is not None
                and objetivo is not None
                and ahora - getattr(
                    actualizar, "_log_movimiento", 0
                ) >= 0.5
            ):

                actualizar._log_movimiento = ahora

                print(
                    "[TRACKING] MOVIMIENTO | "
                    "error={}px | zona={}px | "
                    "tamano={:.1f}% | accion={}".format(
                        error, zona, tamano * 100, accion
                    ),
                    flush=True
                )

            instruccion.config(
                text="ACCION: " + accion,
                fg="#eab308"
            )

            proximidad.config(text=detalle)

            if sin_pantalla:

                actualizar._pausa_corporal = pausa_corporal

                if not pausa_corporal:
                    actualizar._ultimo_cuerpo_valido = (
                        (identidad, objetivo, ahora)
                        if experimental
                        and escena_univoca
                        and (
                            cuerpos_brutos == 1
                            or duplicado_validado
                        )
                        and identidad is not None
                        and objetivo is not None
                        else None
                    )

                accion_corporal = "STOP" if pausa_corporal else accion
                persona_confirmada = identidad if confirmado else None
                if persona_confirmada is not None:

                    if (
                        imagen_hsv is not None
                        and objetivo is not None
                        and objetivo in cajas_hsv
                    ):

                        otras = [
                            c for c in cajas_hsv
                            if c != objetivo
                        ]

                        ref = getattr(
                            actualizar,
                            "_referencia_hsv",
                            None
                        )

                        renovar = (
                            ref is None
                            or ref[0] != sesion_vision
                            or ref[1] != persona_confirmada
                            or ahora-ref[2] > 15.0
                        )

                        if renovar and all(
                            cobertura_hsv(objetivo,c) <= 0.20
                            for c in otras
                        ):

                            hist = histograma_hsv(
                                imagen_hsv,
                                objetivo,
                                otras,
                                ancho,
                                alto
                            )

                            if hist is not None:

                                actualizar._referencia_hsv = (
                                    sesion_vision,
                                    persona_confirmada,
                                    ahora,
                                    hist
                                )

                                print(
                                    "[TRACKING] HSV REFERENCIA | "
                                    "objetivo={}".format(
                                        persona_confirmada
                                    ),
                                    flush=True
                                )

                    identidad_fijada = persona_confirmada
                else:
                    accion = "STOP"
                seguimiento_corporal = (
                    identidad is not None
                    and objetivo is not None
                    and escena_univoca
                    and not confirmado
                    and ultima_confirmacion_facial is not None
                    and 0 <= ahora - ultima_confirmacion_facial <= LIMITE_CORPORAL
                )

                if (
                    sin_pantalla
                    and LIMITE_CORPORAL != float("inf")
                    and seguimiento_corporal
                ):
                    edad = ahora - ultima_confirmacion_facial

                    candidato_fisico = (
                        cuerpos_brutos == 1
                        and len(personas) == 1
                        and len(caras) == 0
                        and 0 <= edad <= 0.60
                        and 0 < intervalo_corporal <= 0.30
                        and iou_continuidad >= 0.80
                    )

                    print(
                        "[TRACKING] CONTINUIDAD FISICA DIAGNOSTICO | "
                        "candidato={} | objetivo={} | "
                        "edad={:.3f}s | IoU={:.3f} | "
                        "intervalo={:.3f}s | cuerpos={} | "
                        "rostros={} | LBPH={}".format(
                            candidato_fisico,
                            identidad,
                            edad,
                            iou_continuidad,
                            intervalo_corporal,
                            cuerpos_brutos,
                            len(caras),
                            distancia_actual
                        ),
                        flush=True
                    )

                calidad = (
                    "CONFIRMADA" if persona_confirmada is not None
                    else "SEGUIMIENTO_CORPORAL" if seguimiento_corporal
                    else "RECONFIRMANDO" if reconfirmando
                    else "SIN IDENTIDAD"
                )

                persona_publicada = persona_confirmada

                if seguimiento_corporal or pausa_corporal:

                    if pausa_corporal:
                        calidad = "PAUSA_CORPORAL"
                    persona_publicada = identidad
                    accion = accion_corporal

                if (
                    not experimental
                    and os.environ.get("YORK_CONTINUIDAD_FISICA") == "1"
                    and calidad == "SEGUIMIENTO_CORPORAL"
                    and not pausa_corporal
                    and cuerpos_brutos == 1
                    and len(personas) == 1
                    and len(caras) == 0
                    and identidad is not None
                    and objetivo is not None
                    and ultima_confirmacion_facial is not None
                    and 0 <= ahora - ultima_confirmacion_facial <= 0.60
                    and 0 < intervalo_corporal <= 0.30
                    and iou_continuidad >= 0.80
                ):
                    calidad = "CONTINUIDAD_FISICA"

                if persona_confirmada is not None:
                    motivo = "CONFIRMADA"
                elif len(personas) > 1:
                    motivo = "MULTIPLES PERSONAS"
                elif not personas:
                    motivo = "SIN CUERPO"
                elif len(caras) > 1:
                    motivo = "MULTIPLES ROSTROS"
                elif (
                    identidad is not None
                    and objetivo is not None
                    and not confirmado
                ):
                    motivo = "IDENTIDAD CONSERVADA TEMPORALMENTE"
                elif not caras:
                    motivo = "SIN ROSTRO"
                elif distancia_actual is None:
                    motivo = "ROSTRO PEQUENO O NO ASOCIADO"
                elif distancia_actual >= UMBRAL:
                    motivo = "CONFIANZA LBPH INSUFICIENTE"
                elif reconfirmando:
                    motivo = "RECONFIRMANDO MISMO OBJETIVO"
                else:
                    motivo = "IDENTIDAD NO COINCIDE O CONFIRMACION PENDIENTE"

                print(
                    "[VISION] Persona: {} | ACCION: {} | TIEMPO: {:.6f} | SESION: {} | CALIDAD: {}"
                    .format(json.dumps(persona_publicada), accion, ahora,
                            sesion_vision or "independiente", calidad),
                    flush=True
                )
                publicada = time.monotonic()
                if motivo != ultimo_motivo:
                    detalle_lbph = " | LBPH {:.1f}".format(distancia_actual) if distancia_actual is not None else ""
                    print("[VISION] MOTIVO {} {} | cuerpos={} | rostros={}{}".format(
                        sesion_vision or "independiente", motivo, len(personas), len(caras), detalle_lbph
                    ), flush=True)
                    ultimo_motivo = motivo
                intervalo = publicada - ultima_publicacion if ultima_publicacion else 0
                ultima_publicacion = publicada
                resumen_vision.append((
                    fin_captura - ahora, fin_inferencia - fin_captura,
                    publicada - ahora, intervalo, tiempo_lbph
                ))
                if len(resumen_vision) >= 10:
                    campos = zip(*resumen_vision)
                    total_intervalos = sum(m[3] for m in resumen_vision)
                    cuenta = sum(m[3] > 0 for m in resumen_vision)
                    fps = cuenta / total_intervalos if total_intervalos else 0
                    print("[VISION] FPS {} {:.1f} | ms max captura/inferencia/publicacion/intervalo/LBPH: ".format(
                          sesion_vision or "independiente", fps) +
                          "/".join("{:.1f}".format(max(campo) * 1000) for campo in campos),
                          flush=True)
                    print(
                        "[TRACKING] RENDIMIENTO | "
                        "FPS={:.1f} | "
                        "ms max captura/inferencia/"
                        "publicacion/intervalo/LBPH: ".format(fps)
                        + "/".join(
                            "{:.1f}".format(max(campo) * 1000)
                            for campo in zip(*resumen_vision)
                        ),
                        flush=True
                    )

                    resumen_vision.clear()

                # Limitar el trabajo de la vista sin limitar las detecciones.
                if ruta_monitor and publicada - ultimo_monitor >= 0.50:
                    publicar_ultimo(imagenes_monitor, frame)
                    ultimo_monitor = publicada

            else:

                imagen = cv2.resize(
                    frame,(480,360)
                )

                imagen = cv2.cvtColor(
                    imagen,cv2.COLOR_BGR2RGB
                )

                imagen = ImageTk.PhotoImage(
                    Image.fromarray(imagen)
                )

                pantalla.configure(image=imagen)
                pantalla.image = imagen

        else:

            identidad = None
            objetivo = None
            candidato = None
            contador = 0

            estado.config(
                text="Error de camara",
                fg="#ef4444"
            )

            instruccion.config(text="ACCION: STOP")
            proximidad.config(text="Sin datos")

            if sin_pantalla:

                print(
                    "[VISION] ERROR {} CAMARA SIN DATOS".format(sesion_vision or "independiente"),
                    flush=True
                )

                raise RuntimeError("CAMARA SIN DATOS")


        if not sin_pantalla:
            tarea = ventana.after(50, actualizar)

    # =====================================
    # CERRAR PROGRAMA
    # =====================================

    if sin_pantalla:

        precarga = "--precargar" in sys.argv

        comandos = queue.Queue()

        activo = not precarga
        activado_desde = time.monotonic()
        capturas = queue.Queue(maxsize=1)
        cerrar_captura = threading.Event()
        captura_activa = threading.Event()
        error_captura = threading.Event()
        if activo:
            captura_activa.set()

        def capturar():
            # La camara tiene un solo lector. Una captura nueva sustituye a la
            # pendiente mientras el consumidor ejecuta la inferencia.
            try:
                while not cerrar_captura.is_set():
                    inicio = time.monotonic()
                    correcto, frame = camara.read()
                    fin = time.monotonic()
                    if not correcto:
                        error_captura.set()
                        return
                    if captura_activa.is_set():
                        publicar_ultimo(capturas, (inicio, fin, frame))
                    else:
                        cerrar_captura.wait(0.05)
            except Exception:
                error_captura.set()
            finally:
                camara.release()

        def recibir_comandos():

            for linea in sys.stdin:

                comandos.put(linea.strip())

            comandos.put("SALIR")

        if precarga:

            hilo = threading.Thread(
                target=recibir_comandos,
                daemon=True
            )

            hilo.start()

        # Ejecutar las primeras inferencias antes de anunciar disponibilidad:
        # TensorRT puede tardar varios segundos en calentar ambos motores.
        print("[VISION] CALENTANDO DETECTORES", flush=True)
        try:
            correcto, primera_imagen = camara.read()
            if not correcto:
                raise RuntimeError("CAMARA SIN DATOS EN PRECARGA")
            rgb = cv2.cvtColor(primera_imagen, cv2.COLOR_BGR2RGB)
            gpu = jetson_utils.cudaFromNumpy(np.ascontiguousarray(rgb))
            red.Detect(gpu, overlay="none")
            detector.detectar(primera_imagen, gpu=gpu)
            modelo.predict(rostros[0])
            del primera_imagen, rgb, gpu
        except Exception:
            camara.release()
            raise

        hilo_captura = threading.Thread(target=capturar, daemon=True)
        hilo_captura.start()

        hilo_monitor = None
        if ruta_monitor:
            hilo_monitor = threading.Thread(target=publicar_monitor, daemon=True)
            hilo_monitor.start()

        print("[VISION] SEGUIMIENTO LISTO", flush=True)

        if precarga:

            print("[VISION] IA EN ESPERA", flush=True)

        try:

            while True:

                salir = False

                while not comandos.empty():

                    comando = comandos.get_nowait()

                    if comando == "SALIR":

                        salir = True
                        break

                    operacion, _, argumento = comando.partition(" ")
                    if operacion in ("ACTIVAR", "PAUSAR"):
                        token, _, objetivo_json = argumento.partition(" ")
                        if not token:
                            continue
                        if operacion == "PAUSAR" and token != sesion_vision:
                            continue
                        if operacion == "ACTIVAR":
                            sesion_vision = token
                            identidad_solicitada = json.loads(objetivo_json)
                            if identidad_solicitada is not None and identidad_solicitada not in nombres.values():
                                activo = False
                                captura_activa.clear()
                                print("[VISION] ERROR {} OBJETIVO SIN ENTRENAR".format(token), flush=True)
                                continue
                        else:
                            identidad_solicitada = None

                        identidad_fijada = None
                        identidad = None
                        objetivo = None
                        candidato = None
                        contador = 0
                        ultima_imagen = None
                        ultima_confirmacion_facial = None

                        actualizar._pausa_corporal = False
                        actualizar._ultimo_cuerpo_valido = None

                        ultima_publicacion = None
                        ultimo_monitor = 0.0
                        ultimo_motivo = None
                        resumen_vision.clear()

                        activo = operacion == "ACTIVAR"

                        if activo:

                            activado_desde = time.monotonic()
                            captura_activa.set()
                            print(
                                "[VISION] BUSCANDO OBJETIVO " + token,
                                flush=True
                            )

                        else:

                            captura_activa.clear()
                            print(
                                "[VISION] STOP - IA EN ESPERA " + token,
                                flush=True
                            )
                            sesion_vision = None

                if salir:
                    break

                if error_captura.is_set():
                    print("[VISION] ERROR {} CAMARA DESCONECTADA".format(sesion_vision or "independiente"), flush=True)
                    raise RuntimeError("CAMARA DESCONECTADA")

                if not activo:
                    cerrar_captura.wait(0.05)
                    continue

                try:
                    captura = capturas.get(timeout=0.05)
                except queue.Empty:
                    continue

                if captura[0] >= activado_desde:
                    actualizar(captura)

        except KeyboardInterrupt:

            pass

        finally:

            cerrar_captura.set()
            cerrar_monitor.set()
            if hilo_monitor is not None:
                hilo_monitor.join(timeout=1)
            hilo_captura.join(timeout=1)

            if sesion_vision is not None:
                print("[VISION] STOP " + sesion_vision, flush=True)

        return

    def cerrar():

        if tarea is not None:

            ventana.after_cancel(tarea)

        camara.release()

        ventana.destroy()

    tk.Button(
        ventana,
        text="VOLVER AL MENU",
        font=("Arial", 12, "bold"),
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(pady=10)

    ventana.protocol(
        "WM_DELETE_WINDOW",
        cerrar
    )

    actualizar()


if __name__ == "__main__":

    abrir_reconocimiento(sin_pantalla=True)
