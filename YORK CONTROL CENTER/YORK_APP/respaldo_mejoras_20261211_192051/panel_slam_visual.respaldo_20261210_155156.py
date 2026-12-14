# -*- coding: utf-8 -*-

import tkinter as tk
from PIL import Image, ImageTk
import subprocess
import threading
import time
import json
import base64
import zlib
import signal
import math
import os


def instalar_mapa_visual(padre, activo):

    panel = tk.Frame(
        padre,
        bg="#1e293b",
        height=260
    )

    panel.pack(
        side="bottom",
        fill="x",
        padx=3,
        pady=4
    )

    panel.pack_propagate(False)

    tk.Label(
        panel,
        text="Mapa del entorno",
        bg="#1e293b",
        fg="white",
        font=("Arial", 11, "bold")
    ).pack(fill="x", pady=4)

    canvas = tk.Canvas(
        panel,
        bg="#303030",
        highlightthickness=0
    )

    canvas.pack(
        fill="both",
        expand=True,
        padx=3
    )

    estado = tk.Label(
        panel,
        text="Esperando LiDAR",
        bg="#1e293b",
        fg="#94a3b8"
    )

    estado.pack(fill="x", pady=3)

    datos = None
    ultima = 0
    proceso = None
    reintento = 0

    def leer(proc):

        nonlocal datos, ultima

        for linea in proc.stdout:

            if proceso is not proc:
                break

            try:
                datos = json.loads(linea)
                ultima = time.monotonic()
            except ValueError:
                pass

    def cerrar():

        nonlocal proceso, datos, ultima

        proc = proceso
        proceso = None
        datos = None
        ultima = 0

        if proc is not None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def iniciar():

        nonlocal proceso

        ruta = os.path.dirname(
            os.path.abspath(__file__)
        )

        proceso = subprocess.Popen([
            "nice", "-n", "10",
            "bash", "-c",
            "source /opt/ros/melodic/setup.bash && "
            "source ~/ldlidar_ros_ws/devel/setup.bash && "
            "exec /usr/bin/python -u puente_slam_visual.py"
        ],
            cwd=ruta,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            universal_newlines=True,
            start_new_session=True
        )

        threading.Thread(
            target=leer,
            args=(proceso,),
            daemon=True
        ).start()

    def dibujar():

        nonlocal reintento

        if not panel.winfo_exists():
            cerrar()
            return

        if not activo():

            if proceso is not None:
                cerrar()

            canvas.delete("all")
            estado.config(text="Esperando inicio de YORK")

        else:

            ahora = time.monotonic()

            if (
                proceso is None
                or proceso.poll() is not None
            ) and ahora >= reintento:

                cerrar()
                reintento = ahora+5

                try:
                    iniciar()
                except OSError:
                    pass

            d = datos

            if d is not None and ahora-ultima < 3:

                try:

                    w = d["w"]
                    h = d["h"]

                    raw = zlib.decompress(
                        base64.b64decode(d["imagen"])
                    )

                    imagen = Image.frombytes(
                        "P", (w, h), raw
                    )

                    # Gris: desconocido
                    # Blanco: libre
                    # Negro: obstaculos

                    paleta = [
                        85, 105, 112,
                        205, 205, 205,
                        5, 5, 5
                    ]

                    imagen.putpalette(
                        paleta+[0]*(768-len(paleta))
                    )

                    imagen = imagen.convert("RGB")

                    imagen = imagen.transpose(
                        Image.FLIP_TOP_BOTTOM
                    )

                    cw = canvas.winfo_width()
                    ch = canvas.winfo_height()

                    escala = min(
                        cw/float(w),
                        ch/float(h)
                    )

                    iw = max(1, int(w*escala))
                    ih = max(1, int(h*escala))

                    ox = (cw-iw)/2
                    oy = (ch-ih)/2

                    imagen = imagen.resize(
                        (iw, ih),
                        Image.NEAREST
                    )

                    canvas.delete("all")

                    paso = max(
                        25, int(0.50/d["res"]*escala)
                    )

                    for x in range(0, cw, paso):
                        canvas.create_line(
                            x, 0, x, ch,
                            fill="#484848"
                        )

                    for y in range(0, ch, paso):
                        canvas.create_line(
                            0, y, cw, y,
                            fill="#484848"
                        )

                    canvas.imagen = ImageTk.PhotoImage(
                        imagen
                    )

                    canvas.create_image(
                        ox, oy,
                        image=canvas.imagen,
                        anchor="nw"
                    )

                    robot = d.get("robot")

                    if robot is not None:

                        rx, ry, a = robot

                        cx = ox+rx*escala
                        cy = oy+ih-ry*escala

                        largo = max(
                            10, 0.19/d["res"]*escala
                        )

                        ancho = max(
                            7, 0.14/d["res"]*escala
                        )

                        def transformar(x, y):

                            return (
                                cx+x*math.cos(a)-y*math.sin(a),
                                cy-x*math.sin(a)-y*math.cos(a)
                            )

                        def pieza(x1, y1, x2, y2,
                                  color, borde):

                            puntos = []

                            for x, y in (
                                (x1, y1),
                                (x2, y1),
                                (x2, y2),
                                (x1, y2)
                            ):
                                puntos.extend(
                                    transformar(x, y)
                                )

                            canvas.create_polygon(
                                *puntos,
                                fill=color,
                                outline=borde,
                                width=1
                            )

                        # Chasis

                        pieza(
                            -largo, -ancho,
                            largo, ancho,
                            "#202020", "#101010"
                        )

                        # Cuatro ruedas

                        for x in (-0.65, 0.65):
                            for y in (-1, 1):

                                wx = x*largo
                                wy = y*ancho

                                pieza(
                                    wx-largo*0.25,
                                    wy-ancho*0.30,
                                    wx+largo*0.25,
                                    wy+ancho*0.30,
                                    "#080808", "#555555"
                                )

                        # Cubierta verde

                        pieza(
                            -largo*0.65,
                            -ancho*0.65,
                            largo*0.55,
                            ancho*0.65,
                            "#27894b", "#65c783"
                        )

                        # Representacion del LiDAR

                        lx, ly = transformar(0, 0)

                        canvas.create_oval(
                            lx-3, ly-3,
                            lx+3, ly+3,
                            fill="#222222",
                            outline="#aaaaaa"
                        )

                        # Orientacion frontal

                        fx, fy = transformar(
                            largo+10, 0
                        )

                        canvas.create_line(
                            cx, cy, fx, fy,
                            fill="#22c55e",
                            width=2,
                            arrow="last"
                        )

                    estado.config(
                        text="HECTOR SLAM | MONITOREO VISUAL",
                        fg="#22c55e"
                    )

                except Exception:
                    estado.config(
                        text="Esperando mapa valido"
                    )

            else:

                canvas.delete("all")

                estado.config(
                    text="Generando mapa...",
                    fg="#fbbf24"
                )

        panel.after(500, dibujar)

    def destruido(evento):

        if evento.widget is panel:
            cerrar()

    panel.bind("<Destroy>", destruido)
    panel.after(500, dibujar)

    return panel
