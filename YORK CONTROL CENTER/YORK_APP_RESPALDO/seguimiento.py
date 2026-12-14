# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk

import cv2
import numpy as np
import jetson_inference
import jetson_utils


def abrir_seguimiento(ventana_principal):

    # Cargar red neuronal
    red = jetson_inference.detectNet(
        "ssd-mobilenet-v2",
        threshold=0.5
    )

    # Abrir camara
    camara = cv2.VideoCapture(0)

    camara.set(3, 640)
    camara.set(4, 480)

    if not camara.isOpened():

        camara.release()

        messagebox.showerror(
            "Error", "Camara no disponible"
        )
        return

    # Variables
    personas = []
    objetivo = None
    tarea = None

    ANCHO = 480
    ALTO = 360

    # Crear ventana
    ventana = tk.Toplevel(ventana_principal)

    ventana.title("YORK - Seguimiento visual")
    ventana.geometry("700x620")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    tk.Label(
        ventana,
        text="SEGUIMIENTO VISUAL",
        font=("Arial", 20, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=10)

    pantalla = tk.Label(
        ventana,
        bg="black",
        borderwidth=0
    )

    pantalla.pack(pady=5)

    estado = tk.Label(
        ventana,
        text="Selecciona una persona",
        font=("Arial", 14, "bold"),
        bg="#111827",
        fg="#eab308"
    )

    estado.pack(pady=5)

    informacion = tk.Label(
        ventana,
        text="Personas detectadas: 0",
        bg="#111827",
        fg="white"
    )

    informacion.pack()

    posicion = tk.Label(
        ventana,
        text="Sin objetivo",
        bg="#111827",
        fg="white"
    )

    posicion.pack(pady=5)

    # Seleccionar objetivo con el mouse

    def seleccionar(evento):

        nonlocal objetivo

        coincidencias = []

        for caja in personas:

            x1, y1, x2, y2 = caja

            if (
                x1 <= evento.x <= x2
                and y1 <= evento.y <= y2
            ):
                coincidencias.append(caja)

        if len(coincidencias) == 1:

            objetivo = coincidencias[0]

        else:

            cancelar()

    pantalla.bind("<Button-1>", seleccionar)

    # Cancelar seguimiento

    def cancelar():

        nonlocal objetivo

        objetivo = None

        estado.config(
            text="Selecciona una persona",
            fg="#eab308"
        )

        posicion.config(text="Sin objetivo")

    # Calcular superposicion entre recuadros

    def calcular_iou(a, b):

        x1 = max(a[0], b[0])
        y1 = max(a[1], b[1])

        x2 = min(a[2], b[2])
        y2 = min(a[3], b[3])

        interseccion = (
            max(0, x2 - x1)
            * max(0, y2 - y1)
        )

        area_a = (
            (a[2] - a[0])
            * (a[3] - a[1])
        )

        area_b = (
            (b[2] - b[0])
            * (b[3] - b[1])
        )

        union = area_a + area_b - interseccion

        if union <= 0:
            return 0

        return interseccion / union

    # Procesar camara

    def actualizar():

        nonlocal personas, objetivo, tarea

        correcto, frame = camara.read()

        if correcto:

            # Ajustar imagen
            frame = cv2.resize(
                frame, (ANCHO, ALTO)
            )

            rgb = cv2.cvtColor(
                frame, cv2.COLOR_BGR2RGB
            )

            rgb = np.ascontiguousarray(rgb)

            gpu = jetson_utils.cudaFromNumpy(rgb)

            detecciones = red.Detect(
                gpu, overlay="none"
            )

            personas = []

            # Filtrar solamente personas

            for deteccion in detecciones:

                clase = red.GetClassDesc(
                    deteccion.ClassID
                )

                if clase.lower() != "person":
                    continue

                caja = (
                    max(0, int(deteccion.Left)),
                    max(0, int(deteccion.Top)),
                    min(ANCHO - 1, int(deteccion.Right)),
                    min(ALTO - 1, int(deteccion.Bottom))
                )

                personas.append(caja)

            informacion.config(
                text="Personas detectadas: {}".format(
                    len(personas)
                )
            )

            # Comprobar continuidad visual

            if objetivo is not None:

                candidatos = [
                    caja for caja in personas
                    if calcular_iou(objetivo, caja) > 0.3
                ]

                # Cancelar ante perdida o ambiguedad

                if len(candidatos) == 1 and len(personas) == 1:

                    objetivo = candidatos[0]

                else:

                    objetivo = None

                    estado.config(
                        text="Objetivo perdido. Selecciona nuevamente",
                        fg="#ef4444"
                    )

                    posicion.config(text="Sin objetivo")

            # Dibujar linea central

            cv2.line(
                frame,
                (ANCHO // 2, 0),
                (ANCHO // 2, ALTO),
                (255, 255, 255),
                1
            )

            # Dibujar personas

            for caja in personas:

                x1, y1, x2, y2 = caja

                color = (150, 150, 150)
                texto = "Persona"

                if caja == objetivo:

                    color = (0, 255, 0)
                    texto = "OBJETIVO"

                    centro_x = (x1 + x2) // 2
                    centro_y = (y1 + y2) // 2

                    error = centro_x - ANCHO // 2

                    if error < -40:
                        direccion = "IZQUIERDA"

                    elif error > 40:
                        direccion = "DERECHA"

                    else:
                        direccion = "CENTRADO"

                    estado.config(
                        text="Objetivo visible",
                        fg="#22c55e"
                    )

                    posicion.config(
                        text="Posicion: {} | Error: {} px".format(
                            direccion, error
                        )
                    )

                    cv2.circle(
                        frame,
                        (centro_x, centro_y),
                        5,
                        color,
                        -1
                    )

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
                    (x1, max(20, y1 - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    color,
                    2
                )

            # Mostrar imagen

            imagen = cv2.cvtColor(
                frame, cv2.COLOR_BGR2RGB
            )

            imagen = ImageTk.PhotoImage(
                Image.fromarray(imagen)
            )

            pantalla.config(image=imagen)
            pantalla.image = imagen

        else:

            personas = []
            cancelar()

            estado.config(
                text="Error de camara",
                fg="#ef4444"
            )

        tarea = ventana.after(50, actualizar)

    # Cerrar modulo

    def cerrar():

        if tarea is not None:
            ventana.after_cancel(tarea)

        camara.release()
        ventana.destroy()

    tk.Button(
        ventana,
        text="CANCELAR SEGUIMIENTO",
        bg="#991b1b",
        fg="white",
        command=cancelar
    ).pack(fill="x", padx=30, pady=5)

    tk.Button(
        ventana,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(fill="x", padx=30, pady=5)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    actualizar()
