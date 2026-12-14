# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
import subprocess
import threading
import queue
import os
import sys
import signal


def abrir_voz(ventana_principal):

    ruta = os.path.dirname(os.path.abspath(__file__))

    proceso = None
    mensajes = queue.Queue()
    tarea = None

    # VENTANA PRINCIPAL

    ventana = tk.Toplevel(ventana_principal)
    ventana.title("YORK - Control por voz")
    ventana.geometry("700x550")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    tk.Label(
        ventana,
        text="CONTROL POR VOZ",
        font=("Arial", 20, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=15)

    estado = tk.Label(
        ventana,
        text="Microfono desactivado",
        font=("Arial", 14, "bold"),
        bg="#111827",
        fg="#eab308"
    )

    estado.pack(pady=10)

    # HISTORIAL DE INSTRUCCIONES

    historial = tk.Text(
        ventana,
        height=12,
        bg="#1e293b",
        fg="white",
        font=("Arial", 12),
        state="disabled"
    )

    historial.pack(
        fill="both",
        expand=True,
        padx=20,
        pady=10
    )

    def mostrar(texto):

        historial.config(state="normal")
        historial.insert(tk.END, texto + "\n")
        historial.see(tk.END)
        historial.config(state="disabled")

    # LEER MENSAJES DEL PROCESO

    def leer_salida(proc):

        for linea in proc.stdout:

            mensajes.put(
                (proc, linea.strip())
            )

        proc.wait()
        mensajes.put((proc, None))

    # ACTIVAR MICROFONO

    def iniciar():

        nonlocal proceso

        if proceso is not None:
            return

        entorno = os.environ.copy()

        biblioteca = os.path.join(
            ruta,
            "librerias",
            "voz",
            "usr",
            "lib",
            "aarch64-linux-gnu"
        )

        anterior = entorno.get(
            "LD_LIBRARY_PATH", ""
        )

        entorno["LD_LIBRARY_PATH"] = biblioteca

        if anterior:

            entorno["LD_LIBRARY_PATH"] += ":" + anterior

        try:

            proceso = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    os.path.join(ruta, "prueba_voz.py")
                ],
                cwd=ruta,
                env=entorno,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                start_new_session=True
            )

        except OSError as error:

            messagebox.showerror(
                "Error", str(error)
            )
            return

        estado.config(
            text="Iniciando reconocimiento...",
            fg="#eab308"
        )

        boton_iniciar.config(state="disabled")
        boton_detener.config(state="normal")

        hilo = threading.Thread(
            target=leer_salida,
            args=(proceso,),
            daemon=True
        )

        hilo.start()

    # DESACTIVAR MICROFONO

    def detener():

        nonlocal proceso

        if proceso is not None:

            try:

                os.killpg(proceso.pid, signal.SIGINT)

                proceso.wait(timeout=2)

            except subprocess.TimeoutExpired:

                os.killpg(proceso.pid, signal.SIGKILL)
                proceso.wait()

            except ProcessLookupError:

                pass

            proceso = None

        estado.config(
            text="Microfono desactivado",
            fg="#eab308"
        )

        boton_iniciar.config(state="normal")
        boton_detener.config(state="disabled")

    # ACTUALIZAR INTERFAZ

    def actualizar():

        nonlocal tarea, proceso

        while not mensajes.empty():

            origen, texto = mensajes.get()

            if origen is not proceso:
                continue

            if texto is None:

                proceso = None

                estado.config(
                    text="Reconocimiento finalizado",
                    fg="#eab308"
                )

                boton_iniciar.config(state="normal")
                boton_detener.config(state="disabled")

                continue

            mostrar(texto)

            if "Escuchando instrucciones" in texto:

                estado.config(
                    text="YORK ESTA ESCUCHANDO",
                    fg="#22c55e"
                )

        tarea = ventana.after(100, actualizar)

    # LIMPIAR HISTORIAL

    def limpiar():

        historial.config(state="normal")
        historial.delete("1.0", tk.END)
        historial.config(state="disabled")

    # CERRAR VENTANA

    def cerrar():

        detener()

        if tarea is not None:

            ventana.after_cancel(tarea)

        ventana.destroy()

    # BOTONES

    boton_iniciar = tk.Button(
        ventana,
        text="ACTIVAR MICROFONO",
        bg="#166534",
        fg="white",
        font=("Arial", 12, "bold"),
        command=iniciar
    )

    boton_iniciar.pack(
        fill="x", padx=20, pady=5
    )

    boton_detener = tk.Button(
        ventana,
        text="DESACTIVAR MICROFONO",
        bg="#991b1b",
        fg="white",
        command=detener,
        state="disabled"
    )

    boton_detener.pack(
        fill="x", padx=20, pady=5
    )

    tk.Button(
        ventana,
        text="LIMPIAR HISTORIAL",
        bg="#334155",
        fg="white",
        command=limpiar
    ).pack(fill="x", padx=20, pady=5)

    tk.Button(
        ventana,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(fill="x", padx=20, pady=5)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    actualizar()
