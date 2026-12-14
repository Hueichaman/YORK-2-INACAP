# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageTk
import cv2
import os
import re
import time


def abrir_registro(ventana_principal):

    # Carpeta donde se guardaran las fotografias
    ruta = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "personas"
    )

    os.makedirs(ruta, mode=0o700, exist_ok=True)

    # Abrir camara
    camara = cv2.VideoCapture(0)

    if not camara.isOpened():
        messagebox.showerror("Error", "No se pudo abrir la cámara")
        camara.release()
        return

    camara.set(3, 640)
    camara.set(4, 480)

    # Ventana de registro
    ventana = tk.Toplevel(ventana_principal)
    ventana.title("YORK - Registro de personas")
    ventana.geometry("760x680")
    ventana.configure(bg="#111827")

    capturando = False
    contador = 0
    ultima_captura = 0
    carpeta_persona = ""

    tk.Label(
        ventana,
        text="REGISTRO DE PERSONAS",
        font=("Arial", 20, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=10)

    # Visualizacion de la camara
    pantalla = tk.Label(ventana, bg="black")
    pantalla.pack(pady=5)

    # Nombre de la persona
    tk.Label(
        ventana,
        text="Nombre de la persona:",
        bg="#111827",
        fg="white"
    ).pack(pady=5)

    nombre = tk.Entry(ventana, font=("Arial", 14))
    nombre.pack()

    consentimiento = tk.BooleanVar()

    tk.Checkbutton(
        ventana,
        text="La persona acepta el registro de sus fotografías",
        variable=consentimiento,
        bg="#111827",
        fg="white",
        selectcolor="#334155"
    ).pack(pady=5)

    # Contador
    estado = tk.Label(
        ventana,
        text="Fotografías: 0 / 20",
        bg="#111827",
        fg="#22c55e",
        font=("Arial", 12)
    )
    estado.pack(pady=5)

    progreso = ttk.Progressbar(
        ventana,
        maximum=20,
        length=300
    )
    progreso.pack(pady=5)

    # Iniciar captura automatica
    def iniciar_captura():
        nonlocal capturando, contador
        nonlocal carpeta_persona, ultima_captura

        persona = nombre.get().strip()

        if not persona or not re.fullmatch(
            r"[\w -]+", persona
        ):
            messagebox.showwarning(
                "Aviso", "Introduce un nombre válido"
            )
            return

        if not consentimiento.get():
            messagebox.showwarning(
                "Aviso", "Se requiere consentimiento"
            )
            return

        carpeta_persona = os.path.join(ruta, persona)

        if os.path.exists(carpeta_persona):
            messagebox.showwarning(
                "Aviso", "Esta persona ya está registrada"
            )
            return

        os.mkdir(carpeta_persona, mode=0o700)

        contador = 0
        ultima_captura = 0
        progreso["value"] = 0
        capturando = True

        boton_captura.config(state="disabled")

    # Actualizar imagen de la camara
    def actualizar_camara():
        nonlocal contador, capturando, ultima_captura

        correcto, frame = camara.read()

        if correcto:

            # Capturar una fotografia cada segundo
            if capturando:

                if time.monotonic() - ultima_captura >= 1:

                    archivo = os.path.join(
                        carpeta_persona,
                        "foto_{:02d}.jpg".format(contador + 1)
                    )

                    if cv2.imwrite(archivo, frame):
                        contador += 1
                        ultima_captura = time.monotonic()

                        progreso["value"] = contador

                        estado.config(
                            text="Fotografías: {} / 20".format(
                                contador
                            )
                        )

                    else:
                        capturando = False
                        boton_captura.config(state="normal")
                        estado.config(text="Error al guardar fotografía")

                    if contador >= 20:
                        capturando = False

                        estado.config(
                            text="Registro completado: 20 / 20"
                        )

                        boton_captura.config(state="normal")

            # Mostrar imagen dentro de Tkinter
            imagen = cv2.resize(frame, (480, 360))
            imagen = cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB)

            imagen = Image.fromarray(imagen)
            imagen = ImageTk.PhotoImage(imagen)

            pantalla.configure(image=imagen)
            pantalla.image = imagen

        ventana.after(40, actualizar_camara)

    # Cerrar correctamente la camara
    def cerrar():
        camara.release()
        ventana.destroy()

    # Botones
    boton_captura = tk.Button(
        ventana,
        text="CAPTURAR 20 FOTOGRAFÍAS",
        bg="#2563eb",
        fg="white",
        font=("Arial", 12, "bold"),
        command=iniciar_captura
    )
    boton_captura.pack(pady=8)

    tk.Button(
        ventana,
        text="VOLVER AL MENÚ",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(pady=5)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    actualizar_camara()
