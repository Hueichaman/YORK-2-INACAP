
# -*- coding: utf-8 -*-

import os
import tkinter as tk
from tkinter import messagebox
import subprocess
import tempfile
import threading
import socket

from urllib.parse import urlparse

from controlador_lidar import ControladorLidar
from controlador_angular import ControladorAngular
from mapa_ventana_york import VentanaMapaYork


def abrir_mapa_menu(padre):

    # No abrir otra sesion si YORK esta funcionando.

    try:

        servicio = subprocess.run(
            ["systemctl", "is-active", "--quiet", "york.service"],
            timeout=3
        )

        existentes = subprocess.run(
            [
                "pgrep", "-f",
                "[y]ork_continuo[.]py|"
                "[y]ork_autonomo[.]py|"
                "[r]oslaunch.*(ld06|york_slam|york_integrado|york_navegacion)|"
                "[h]ector_mapping"
            ],
            stdout=subprocess.PIPE,
            timeout=3
        )

        master = urlparse(
            os.environ.get(
                "ROS_MASTER_URI",
                "http://localhost:11311"
            )
        )

        ros_activo = False

        try:
            conexion = socket.create_connection(
                (master.hostname, master.port or 11311),
                timeout=0.5
            )
            conexion.close()
            ros_activo = True

        except OSError:
            pass

        if (
            servicio.returncode == 0
            or existentes.returncode != 1
            or ros_activo
        ):

            messagebox.showwarning(
                "YORK",
                "Ya existe una sesion activa. "
                "Cierrala antes de iniciar el mapeo independiente.",
                parent=padre
            )

            return

    except Exception as error:

        messagebox.showerror(
            "YORK",
            "No se pudo verificar ROS: " + str(error),
            parent=padre
        )

        return

    lidar = ControladorLidar()
    angular = ControladorAngular()

    try:

        if not lidar.iniciar(con_hector=False):
            raise RuntimeError("ERROR INICIO LIDAR")

        angular.iniciar(con_hector=True)

    except Exception as error:

        try:
            angular.detener()
        finally:
            lidar.detener()

        messagebox.showerror(
            "YORK",
            str(error),
            parent=padre
        )

        return

    carpeta = tempfile.TemporaryDirectory(
        prefix="york_mapa_menu_",
        dir="/dev/shm"
    )

    ventana = tk.Toplevel(padre)

    ventana.title("YORK - LiDAR y mapeo")
    ventana.geometry("{}x{}".format(
        min(1100, ventana.winfo_screenwidth()-50),
        min(780, ventana.winfo_screenheight()-80)
    ))
    ventana.minsize(500,400)
    ventana.configure(bg="#111827")

    padre.withdraw()

    cabecera = tk.Frame(
        ventana,
        bg="#1e293b"
    )

    cabecera.pack(fill="x", padx=8, pady=8)

    estado = tk.Label(
        ventana,
        text="LiDAR y Hector activos - solo monitoreo",
        bg="#111827",
        fg="#22c55e"
    )

    estado.pack(pady=8)

    cerrando = [False]
    terminado = threading.Event()
    errores = []

    contenedor_mapa = tk.Frame(
        ventana,
        bg="#111827"
    )

    contenedor_mapa.pack(
        side="bottom",
        fill="both",
        expand=True,
        padx=8,
        pady=8
    )

    visor = VentanaMapaYork(
        ventana,
        cabecera,
        lambda: None if cerrando[0] else lidar.ros,
        carpeta.name,
        contenedor=contenedor_mapa
    )

    def mostrar_mapa_integrado():
        visor.boton.pack_forget()
        visor.abrir()

    ventana.after_idle(mostrar_mapa_integrado)



    def finalizar():

        try:

            angular.detener()

        except Exception as error:

            errores.append(str(error))

        try:

            lidar.detener()

        except Exception as error:

            errores.append(str(error))

        terminado.set()

    def comprobar_cierre():

        if not terminado.is_set():

            ventana.after(100, comprobar_cierre)
            return

        carpeta.cleanup()

        ventana.destroy()
        padre.deiconify()

        if errores:
            messagebox.showwarning(
                "YORK",
                "Error de cierre: " + "; ".join(errores),
                parent=padre
            )

    def cerrar():

        if cerrando[0]:
            return

        cerrando[0] = True

        visor.cerrar()

        estado.config(
            text="Cerrando LiDAR y Hector...",
            fg="#eab308"
        )

        threading.Thread(
            target=finalizar,
            daemon=True
        ).start()

        ventana.after(100, comprobar_cierre)

    tk.Button(
        ventana,
        text="VOLVER AL MENU",
        command=cerrar,
        bg="#991b1b",
        fg="white"
    ).pack(fill="x", padx=8, pady=8)

    ventana.protocol(
        "WM_DELETE_WINDOW", cerrar
    )

    visor.abrir()

    visor.win.protocol(
        "WM_DELETE_WINDOW", cerrar
    )
