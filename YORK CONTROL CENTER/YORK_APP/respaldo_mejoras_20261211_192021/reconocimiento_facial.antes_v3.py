# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
from detector_facial import DetectorFacial

import cv2
import numpy as np
import os


def abrir_reconocimiento(ventana_principal):

    # =====================================
    # CONFIGURACION
    # =====================================

    UMBRAL = 75

    ruta = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "personas"
    )

    # Comprobar registros
    if not os.path.isdir(ruta):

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

    # Crear modelo LBPH compatible con OpenCV 3.2

    if hasattr(cv2.face, "LBPHFaceRecognizer_create"):

        modelo = cv2.face.LBPHFaceRecognizer_create()

    elif hasattr(cv2.face, "createLBPHFaceRecognizer"):

        modelo = cv2.face.createLBPHFaceRecognizer()

    else:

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

        nombres[identificador] = persona

        validas = 0

        for archivo in sorted(os.listdir(carpeta)):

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

            rostros.append(rostro)
            etiquetas.append(identificador)

            validas += 1

        print(
            "{}: {} fotografias validas".format(
                persona, validas
            )
        )

    # Comprobar entrenamiento

    if not rostros:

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

    camara.set(3, 640)
    camara.set(4, 480)

    if not camara.isOpened():

        camara.release()

        messagebox.showerror(
            "Error",
            "Camara no disponible"
        )
        return

    # =====================================
    # INTERFAZ GRAFICA
    # =====================================

    ventana = tk.Toplevel(ventana_principal)

    ventana.title("YORK - Reconocimiento V2")
    ventana.geometry("700x650")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    tarea = None

    tk.Label(
        ventana,
        text="RECONOCIMIENTO FACIAL V2",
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
        text="FaceDetect | TensorRT | GPU",
        bg="#111827",
        fg="#22c55e"
    ).pack(pady=5)

    # =====================================
    # RECONOCIMIENTO EN TIEMPO REAL
    # =====================================

    def actualizar():

        nonlocal tarea

        correcto, frame = camara.read()

        if correcto:

            # Deteccion neuronal
            caras = detector.detectar(frame)

            gris = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2GRAY
            )

            reconocidos = []

            estado.config(
                text="Buscando rostro...",
                fg="white"
            )

            for x, y, w, h in caras:

                # Ignorar rostros demasiado pequenos
                if w < 60 or h < 60:
                    continue

                rostro = gris[y:y+h, x:x+w]

                if rostro.size == 0:
                    continue

                rostro = preparar(rostro)

                # Comparacion mediante LBPH
                identificador, distancia = modelo.predict(
                    rostro
                )

                # Evaluar coincidencia

                if (
                    distancia < UMBRAL
                    and identificador in nombres
                ):

                    nombre = nombres[identificador]

                    color = (0, 255, 0)

                    reconocidos.append(nombre)

                else:

                    nombre = "Desconocido"

                    color = (0, 0, 255)

                # Dibujar recuadro

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x+w, y+h),
                    color,
                    2
                )

                # Mostrar nombre y distancia

                texto = "{} - {:.1f}".format(
                    nombre,
                    distancia
                )

                cv2.putText(
                    frame,
                    texto,
                    (x, max(y-10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2
                )

            # Actualizar estado

            if reconocidos:

                estado.config(
                    text="Posible coincidencia: " +
                    ", ".join(sorted(set(reconocidos))),
                    fg="#22c55e"
                )

            elif len(caras) > 0:

                estado.config(
                    text="Sin coincidencia valida",
                    fg="#ef4444"
                )

            # Mostrar imagen

            imagen = cv2.resize(
                frame,
                (480, 360)
            )

            imagen = cv2.cvtColor(
                imagen,
                cv2.COLOR_BGR2RGB
            )

            imagen = ImageTk.PhotoImage(
                Image.fromarray(imagen)
            )

            pantalla.configure(image=imagen)

            pantalla.image = imagen

        else:

            estado.config(
                text="Error de camara",
                fg="#ef4444"
            )

        tarea = ventana.after(50, actualizar)

    # =====================================
    # CERRAR PROGRAMA
    # =====================================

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
