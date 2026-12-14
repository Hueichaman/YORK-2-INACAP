# -*- coding: utf-8 -*-

import tkinter as tk
import subprocess
import threading
import signal
import time
import json
import os

ruta = os.path.dirname(os.path.abspath(__file__))

puntos = []
ultima = 0

ventana = tk.Tk()
ventana.title("YORK - Mapa visual")
ventana.geometry("440x470")
ventana.configure(bg="#172536")

tk.Label(
    ventana,
    text="MAPA VISUAL YORK",
    font=("Arial", 15, "bold"),
    bg="#172536",
    fg="white"
).pack(pady=8)

canvas = tk.Canvas(
    ventana,
    bg="#354c56",
    highlightthickness=0
)

canvas.pack(fill="both", expand=True, padx=8)

estado = tk.Label(
    ventana,
    text="Esperando LiDAR",
    bg="#172536",
    fg="white"
)

estado.pack(pady=7)

proceso = subprocess.Popen(
    [
        "bash", "-c",
        "source /opt/ros/melodic/setup.bash && "
        "source ~/ldlidar_ros_ws/devel/setup.bash && "
        "exec /usr/bin/python -u puente_visual_lidar.py"
    ],
    cwd=ruta,
    stdout=subprocess.PIPE,
    stderr=subprocess.DEVNULL,
    universal_newlines=True
)

def leer():

    global puntos, ultima

    for linea in proceso.stdout:

        try:
            puntos = json.loads(linea)
            ultima = time.monotonic()
        except ValueError:
            pass

threading.Thread(
    target=leer,
    daemon=True
).start()

def dibujar():

    canvas.delete("all")

    w = canvas.winfo_width()
    h = canvas.winfo_height()

    cx = w / 2
    cy = h / 2

    escala = min(w, h) / 6.0

    # Cuadricula visual

    for m in (-2, -1, 0, 1, 2):

        x = cx + m * escala
        y = cy + m * escala

        canvas.create_line(
            x, 0, x, h,
            fill="#49616b"
        )

        canvas.create_line(
            0, y, w, y,
            fill="#49616b"
        )

    # Obstaculos blancos

    if time.monotonic() - ultima < 1.0:

        for x, y in puntos:

            px = cx - y * escala
            py = cy - x * escala

            canvas.create_oval(
                px-1.5, py-1.5,
                px+1.5, py+1.5,
                fill="white",
                outline=""
            )

        estado.config(
            text="LiDAR activo | Solo visual",
            fg="#4ade80"
        )

    else:

        estado.config(
            text="Esperando datos actuales",
            fg="#facc15"
        )

    # Robot azul: representacion esquematica

    a = 0.14 * escala
    b = 0.19 * escala

    canvas.create_rectangle(
        cx-a, cy-b,
        cx+a, cy+b,
        fill="#2563eb",
        outline="#93c5fd",
        width=2
    )

    canvas.create_line(
        cx, cy,
        cx, cy-b-15,
        fill="#67e8f9",
        arrow=tk.LAST,
        width=3
    )

    canvas.create_text(
        cx, cy+b+16,
        text="YORK",
        fill="white"
    )

    ventana.after(350, dibujar)

signal.signal(
    signal.SIGTERM,
    lambda *_: ventana.quit()
)

dibujar()

try:
    ventana.mainloop()
finally:
    if proceso.poll() is None:
        proceso.terminate()
