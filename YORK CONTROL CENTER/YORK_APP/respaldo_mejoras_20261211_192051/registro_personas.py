# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageTk
from detector_facial import DetectorFacial

import cv2
import os
import time
import re
import shutil
import subprocess
from usuarios_york import guardar_aliases, leer_aliases, validar_nombre_registro


def abrir_registro(ventana_principal, al_cerrar=None):

    # CONFIGURACION

    TOTAL = 50

    ETAPAS = [
        "Mira de frente a la camara",
        "Gira ligeramente hacia la izquierda",
        "Gira ligeramente hacia la derecha",
        "Levanta ligeramente la cabeza",
        "Baja ligeramente la cabeza"
    ]

    guia = {"lista": False}

    ruta = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "personas"
    )

    os.makedirs(ruta, mode=0o700, exist_ok=True)

    # Cargar detector neuronal
    detector = DetectorFacial()

    # Abrir camara
    camara = cv2.VideoCapture(0)

    camara.set(3, 1280)
    camara.set(4, 720)

    if not camara.isOpened():
        camara.release()
        messagebox.showerror("Error", "Camara no disponible")
        if al_cerrar is not None:
            al_cerrar()
        return

    # Variables
    capturando = False
    contador = 0
    ultima_captura = 0
    carpeta_persona = ""
    tarea = None

    # INTERFAZ GRAFICA

    ventana = tk.Toplevel(ventana_principal)
    ventana.title("YORK - Registro V2")
    ventana.geometry("850x600")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    tk.Label(
        ventana,
        text="REGISTRO DE PERSONAS V2",
        font=("Arial", 20, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=10)

    contenido = tk.Frame(ventana, bg="#111827")
    contenido.pack(fill="both", expand=True)

    izquierda = tk.Frame(contenido, bg="#111827")
    izquierda.pack(side="left", padx=15)

    derecha = tk.Frame(contenido, bg="#111827")
    derecha.pack(side="left", fill="both", expand=True, padx=15)

    # Imagen de la camara

    pantalla = tk.Label(izquierda, bg="black")
    pantalla.pack()

    estado = tk.Label(
        izquierda,
        text="Buscando rostro...",
        bg="#111827",
        fg="white",
        font=("Arial", 12, "bold")
    )
    estado.pack(pady=10)

    # Nombre del registro

    tk.Label(
        derecha,
        text="Nombre de la persona:",
        bg="#111827",
        fg="white"
    ).pack(pady=5)

    nombre = tk.Entry(derecha, font=("Arial", 13))
    nombre.pack(fill="x")

    tk.Label(derecha, text="Alias de voz separados por comas", bg="#111827", fg="white").pack(pady=(6, 0))
    campo_alias = tk.Entry(derecha)
    campo_alias.pack(fill="x")

    consentimiento = tk.BooleanVar()

    tk.Checkbutton(
        derecha,
        text="Registro autorizado",
        variable=consentimiento,
        bg="#111827",
        fg="white",
        selectcolor="#334155"
    ).pack(pady=5)

    # Contador

    texto_contador = tk.Label(
        derecha,
        text="Fotografias: 0 / 50",
        bg="#111827",
        fg="#22c55e"
    )
    texto_contador.pack(pady=5)

    texto_guia = tk.Label(
        derecha,
        text="Pulsa Empezar para iniciar el registro facial",
        bg="#111827",
        fg="#38bdf8",
        font=("Arial", 11, "bold"),
        wraplength=240,
        justify="center"
    )
    texto_guia.pack(pady=5)

    def mostrar_etapa():

        guia["lista"] = False

        etapa = min(contador // 10, 4)

        texto_guia.config(
            text="ETAPA {} DE 5\n{}".format(
                etapa + 1,
                ETAPAS[etapa]
            ),
            fg="#38bdf8"
        )

        boton_etapa.pack(
            pady=5,
            after=boton_captura
        )

        boton_etapa.config(
            state="normal",
            text="Capturar estas 10 fotos"
        )

    def confirmar_etapa():

        nonlocal ultima_captura

        if not capturando or contador >= TOTAL:
            return

        guia["lista"] = True

        ultima_captura = time.monotonic()

        boton_etapa.config(
            state="disabled",
            text="Capturando..."
        )

        etapa = min(contador // 10, 4)

        texto_guia.config(
            text="CAPTURANDO\n" + ETAPAS[etapa],
            fg="#22c55e"
        )

    boton_etapa = tk.Button(
        derecha,
        text="Listo para capturar",
        command=confirmar_etapa,
        bg="#2563eb",
        fg="white",
        state="disabled"
    )
    # El boton aparece al iniciar el registro.

    tk.Label(
        derecha,
        text="Realiza los movimientos dentro de tus posibilidades.",
        bg="#111827",
        fg="#94a3b8",
        wraplength=240,
        justify="center"
    ).pack(pady=3)

    progreso = ttk.Progressbar(
        derecha,
        maximum=TOTAL
    )
    progreso.pack(fill="x", pady=5)

    # LISTA DE REGISTROS

    tk.Label(
        derecha,
        text="Personas registradas",
        bg="#111827",
        fg="white",
        font=("Arial", 12, "bold")
    ).pack(pady=10)

    lista = tk.Listbox(derecha, height=6)
    lista.pack(fill="x")

    def actualizar_lista():

        lista.delete(0, tk.END)

        for persona in sorted(os.listdir(ruta)):

            if os.path.isdir(os.path.join(ruta, persona)):
                lista.insert(tk.END, persona)

    def seleccionar(evento):

        seleccion = lista.curselection()

        if seleccion and not capturando:

            nombre.delete(0, tk.END)
            usuario = lista.get(seleccion[0])
            nombre.insert(0, usuario)
            campo_alias.delete(0, tk.END)
            campo_alias.insert(0, ", ".join(leer_aliases(usuario)))

    lista.bind("<<ListboxSelect>>", seleccionar)

    actualizar_lista()

    # INICIAR CAPTURA

    def iniciar():

        nonlocal capturando, contador
        nonlocal carpeta_persona, ultima_captura

        if capturando:
            return

        persona = nombre.get().strip()

        if not persona or not re.fullmatch(r"[\w -]+", persona):

            messagebox.showwarning(
                "Aviso", "Introduce un nombre valido"
            )
            return

        if not consentimiento.get():

            messagebox.showwarning(
                "Aviso", "Se requiere autorizacion"
            )
            return

        try:
            validar_nombre_registro(persona)
        except ValueError as error:
            messagebox.showwarning("Registro", str(error))
            return

        carpeta_persona = os.path.join(ruta, persona)

        os.makedirs(
            carpeta_persona,
            mode=0o700,
            exist_ok=True
        )

        contador = 0
        ultima_captura = time.monotonic()
        capturando = True
        mostrar_etapa()

        progreso["value"] = 0

        boton_captura.config(state="disabled")
        boton_eliminar.config(state="disabled")

        actualizar_lista()

    # ELIMINAR REGISTRO

    def eliminar():

        seleccion = lista.curselection()

        if not seleccion or capturando:
            return

        persona = lista.get(seleccion[0])

        confirmar = messagebox.askyesno(
            "Eliminar",
            "¿Eliminar todas las fotos de {}?".format(persona)
        )

        if confirmar:

            shutil.rmtree(os.path.join(ruta, persona))

            actualizar_lista()
            nombre.delete(0, tk.END)
            campo_alias.delete(0, tk.END)

    def aplicar_alias():
        if capturando:
            return
        seleccion = lista.curselection()
        if not seleccion:
            messagebox.showwarning("Alias", "Selecciona una persona registrada")
            return
        usuario = lista.get(seleccion[0])
        aliases = [a.strip() for a in campo_alias.get().split(",") if a.strip()]
        try:
            guardar_aliases(usuario, aliases)
        except ValueError as error:
            messagebox.showwarning("Alias", str(error))
            return
        except (OSError, subprocess.SubprocessError):
            messagebox.showerror("Alias", "No se pudo validar o guardar el alias local")
            return
        estado.config(text="Alias guardados", fg="#22c55e")

    # PROCESAMIENTO DE CAMARA

    def actualizar_camara():

        nonlocal contador, capturando
        nonlocal ultima_captura, tarea

        correcto, frame = camara.read()

        if correcto:

            rostros = detector.detectar(frame)

            # Comprobar si existe exactamente un rostro

            valido = False

            if len(rostros) == 1:

                x, y, w, h = rostros[0]

                if w >= 100 and h >= 100:

                    valido = True

                    estado.config(
                        text="ROSTRO VALIDO",
                        fg="#22c55e"
                    )

                else:

                    estado.config(
                        text="Acercate a la camara",
                        fg="#eab308"
                    )

            elif len(rostros) > 1:

                estado.config(
                    text="Debe aparecer una sola persona",
                    fg="#ef4444"
                )

            else:

                estado.config(
                    text="Buscando rostro...",
                    fg="#eab308"
                )

            # Guardar fotografias validas

            if capturando and valido and guia["lista"]:

                if time.monotonic() - ultima_captura >= 0.8:

                    archivo = os.path.join(
                        carpeta_persona,
                        "foto_{}.jpg".format(time.time_ns())
                    ) if hasattr(time, "time_ns") else os.path.join(
                        carpeta_persona,
                        "foto_{}.jpg".format(int(time.time() * 1000000))
                    )

                    if cv2.imwrite(archivo, frame):

                        contador += 1
                        ultima_captura = time.monotonic()

                        if contador >= TOTAL:

                            guia["lista"] = False

                            texto_guia.config(
                                text="REGISTRO COMPLETADO",
                                fg="#22c55e"
                            )

                            boton_etapa.config(
                                state="disabled"
                            )
                            boton_etapa.pack_forget()

                        elif contador % 10 == 0:

                            mostrar_etapa()

                        progreso["value"] = contador

                        texto_contador.config(
                            text="Fotografias: {} / {}".format(
                                contador, TOTAL
                            )
                        )

                    if contador >= TOTAL:

                        capturando = False

                        boton_captura.config(state="normal")
                        boton_eliminar.config(state="normal")

                        texto_contador.config(
                            text="Registro completado: 50 / 50"
                        )

                        consentimiento.set(False)

            # Dibujar recuadros

            for x, y, w, h in rostros:

                color = (0, 255, 0) if valido else (0, 0, 255)

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x+w, y+h),
                    color,
                    2
                )

            # Mostrar imagen

            imagen = cv2.resize(frame, (480, 360))

            imagen = cv2.cvtColor(
                imagen,
                cv2.COLOR_BGR2RGB
            )

            imagen = ImageTk.PhotoImage(
                Image.fromarray(imagen)
            )

            pantalla.config(image=imagen)
            pantalla.image = imagen

        else:

            estado.config(
                text="Error de camara",
                fg="#ef4444"
            )

        tarea = ventana.after(50, actualizar_camara)

    # BOTONES

    boton_captura = tk.Button(
        derecha,
        text="CAPTURAR 50 FOTOGRAFIAS",
        bg="#2563eb",
        fg="white",
        command=iniciar
    )
    boton_captura.pack(fill="x", pady=5)

    boton_eliminar = tk.Button(
        derecha,
        text="ELIMINAR REGISTRO",
        bg="#991b1b",
        fg="white",
        command=eliminar
    )
    boton_eliminar.pack(fill="x", pady=5)
    tk.Button(derecha, text="GUARDAR ALIAS DE VOZ", command=aplicar_alias).pack(fill="x")

    def cerrar():

        if tarea is not None:
            ventana.after_cancel(tarea)

        camara.release()
        ventana.destroy()
        if al_cerrar is not None:
            al_cerrar()

    tk.Button(
        derecha,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(fill="x", pady=5)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    actualizar_camara()
