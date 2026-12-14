# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
import cv2
import numpy as np
import os


def abrir_reconocimiento(ventana_principal):

    # Configuracion
    ruta = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "personas"
    )

    detector = cv2.CascadeClassifier(
        "/usr/share/opencv4/haarcascades/"
        "haarcascade_frontalface_default.xml"
    )

    if detector.empty():
        messagebox.showerror(
            "Error", "No se pudo cargar el detector"
        )
        return

    # Crear modelo compatible con OpenCV 3
    if hasattr(cv2.face, "LBPHFaceRecognizer_create"):
        modelo = cv2.face.LBPHFaceRecognizer_create()
    elif hasattr(cv2.face, "createLBPHFaceRecognizer"):
        modelo = cv2.face.createLBPHFaceRecognizer()
    else:
        messagebox.showerror(
            "Error", "LBPH no disponible"
        )
        return

    rostros = []
    etiquetas = []
    nombres = {}

    if not os.path.isdir(ruta):
        messagebox.showwarning(
            "Aviso", "No hay personas registradas"
        )
        return

    # Preparar rostro
    def preparar(imagen):
        imagen = cv2.resize(imagen, (150, 150))
        return cv2.equalizeHist(imagen)

    # Entrenar con las fotografias guardadas
    for identificador, persona in enumerate(
        sorted(os.listdir(ruta))
    ):

        carpeta = os.path.join(ruta, persona)

        if not os.path.isdir(carpeta):
            continue

        nombres[identificador] = persona

        for archivo in os.listdir(carpeta):

            imagen = cv2.imread(
                os.path.join(carpeta, archivo), 0
            )

            if imagen is None:
                continue

            caras = detector.detectMultiScale(
                imagen, 1.2, 5,
                minSize=(60, 60)
            )

            # Utilizar solo fotos con un rostro
            if len(caras) == 1:

                x, y, w, h = caras[0]

                rostro = imagen[y:y+h, x:x+w]
                rostro = preparar(rostro)

                rostros.append(rostro)
                etiquetas.append(identificador)

    if not rostros:
        messagebox.showwarning(
            "Aviso", "No se encontraron rostros validos"
        )
        return

    # Entrenar inteligencia artificial
    modelo.train(
        rostros,
        np.array(etiquetas, dtype=np.int32)
    )

    # Abrir camara
    camara = cv2.VideoCapture(0)

    if not camara.isOpened():
        camara.release()
        messagebox.showerror(
            "Error", "Camara no disponible"
        )
        return

    camara.set(3, 640)
    camara.set(4, 480)

    # Crear ventana
    ventana = tk.Toplevel(ventana_principal)
    ventana.title("YORK - Reconocimiento facial")
    ventana.geometry("640x570")
    ventana.configure(bg="#111827")

    tk.Label(
        ventana,
        text="RECONOCIMIENTO FACIAL",
        font=("Arial", 20, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=10)

    pantalla = tk.Label(ventana, bg="black")
    pantalla.pack(pady=5)

    estado = tk.Label(
        ventana,
        text="Buscando rostro...",
        font=("Arial", 16, "bold"),
        bg="#111827",
        fg="white"
    )
    estado.pack(pady=10)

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

    # Umbral inicial de reconocimiento
    umbral = 65

    # Reconocimiento en tiempo real
    def actualizar():

        correcto, frame = camara.read()

        if correcto:

            gris = cv2.cvtColor(
                frame, cv2.COLOR_BGR2GRAY
            )

            caras = detector.detectMultiScale(
                gris, 1.2, 5,
                minSize=(60, 60)
            )

            estado.config(
                text="Buscando rostro...",
                fg="white"
            )

            reconocidos = []

            for x, y, w, h in caras:

                rostro = gris[y:y+h, x:x+w]
                rostro = preparar(rostro)

                identificador, distancia = modelo.predict(
                    rostro
                )

                if distancia < umbral:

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
                    color, 2
                )

                texto = "{} - {:.1f}".format(
                    nombre, distancia
                )

                cv2.putText(
                    frame, texto,
                    (x, max(y-10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, color, 2
                )

            if reconocidos:

                estado.config(
                    text="Posible coincidencia: " +
                    ", ".join(reconocidos),
                    fg="#22c55e"
                )

            elif len(caras) > 0:

                estado.config(
                    text="Persona desconocida",
                    fg="#ef4444"
                )

            # Mostrar camara en la interfaz
            imagen = cv2.resize(frame, (480, 360))

            imagen = cv2.cvtColor(
                imagen, cv2.COLOR_BGR2RGB
            )

            imagen = ImageTk.PhotoImage(
                Image.fromarray(imagen)
            )

            pantalla.configure(image=imagen)
            pantalla.image = imagen

        ventana.after(50, actualizar)

    # Cerrar y liberar camara
    def cerrar():
        camara.release()
        ventana.destroy()

    tk.Button(
        ventana,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(pady=10)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    actualizar()
