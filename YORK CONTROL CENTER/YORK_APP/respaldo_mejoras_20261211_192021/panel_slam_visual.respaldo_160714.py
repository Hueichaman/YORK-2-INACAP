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


def instalar_mapa_visual(padre, activo, grande=False):

    panel = tk.Frame(
        padre,
        bg="#1e293b",
        height=360
    )

    panel.pack(
        side="bottom",
        fill="both" if grande else "x",
        expand=grande,
        padx=4,
        pady=4
    )

    if not grande:
        panel.pack_propagate(False)

    tk.Label(
        panel,
        text="Mapa del entorno",
        bg="#1e293b",
        fg="white",
        font=("Arial", 12, "bold")
    ).pack(fill="x", pady=5)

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
        text="Esperando LiDAR...",
        bg="#1e293b",
        fg="#94a3b8",
        font=("Arial", 10)
    )

    estado.pack(fill="x", pady=4)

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
                os.killpg(
                    proc.pid,
                    signal.SIGTERM
                )
            except ProcessLookupError:
                pass

    def iniciar():

        nonlocal proceso

        ruta = os.path.dirname(
            os.path.abspath(__file__)
        )

        comando = (
            "source /opt/ros/melodic/setup.bash && "
            "source ~/ldlidar_ros_ws/devel/setup.bash && "
            "exec /usr/bin/python -u puente_slam_visual.py"
        )

        proceso = subprocess.Popen(
            ["nice", "-n", "10", "bash", "-c", comando],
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

    def dibujar_robot(cx, cy, a, escala, res):

        largo = max(
            12, 0.19 / res * escala
        )

        ancho = max(
            9, 0.14 / res * escala
        )

        def transformar(x, y):

            return (
                cx + x*math.cos(a) - y*math.sin(a),
                cy - x*math.sin(a) - y*math.cos(a)
            )

        def pieza(x1, y1, x2, y2, color, borde):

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
            largo*0.65,
            ancho*0.65,
            "#27894b", "#65c783"
        )

        # Sensor LiDAR

        lx, ly = transformar(0, 0)

        canvas.create_oval(
            lx-3, ly-3,
            lx+3, ly+3,
            fill="#202020",
            outline="#aaaaaa"
        )

        # Orientacion

        fx, fy = transformar(
            largo+12, 0
        )

        canvas.create_line(
            cx, cy, fx, fy,
            fill="#22c55e",
            arrow="last",
            width=2
        )

    # PRIORIDAD_GIROS_YORK

    def orientacion_original_activa():

        for pid in os.listdir("/proc"):

            if not pid.isdigit():
                continue

            try:

                with open(
                    "/proc/" + pid + "/cmdline",
                    "rb"
                ) as f:

                    argumentos = f.read().split(b"\x00")

                if any(
                    os.path.basename(arg) == b"puente_orientacion.py"
                    for arg in argumentos
                ):
                    return True

            except (OSError, IOError):
                continue

        return False

    def dibujar():

        nonlocal reintento

        if not panel.winfo_exists():
            cerrar()
            return

        if activo() and orientacion_original_activa():

            if proceso is not None:
                cerrar()

            reintento = time.monotonic() + 2

            estado.config(
                text="MAPA EN PAUSA | PRIORIDAD A ORIENTACION",
                fg="#94a3b8"
            )

            panel.after(500, dibujar)
            return

        if not activo():

            if proceso is not None:
                cerrar()

            canvas.delete("all")

            estado.config(
                text="Esperando inicio de YORK"
            )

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
                    res = d["res"]

                    raw = zlib.decompress(
                        base64.b64decode(
                            d["imagen"]
                        )
                    )

                    imagen = Image.frombytes(
                        "P", (w, h), raw
                    )

                    # Gris: desconocido
                    # Blanco: libre
                    # Negro: ocupado

                    paleta = [
                        85, 105, 112,
                        225, 225, 225,
                        5, 5, 5
                    ]

                    imagen.putpalette(
                        paleta+[0]*(768-len(paleta))
                    )

                    imagen = imagen.convert("RGB")

                    # MAPA_HEADING_UP_YORK

                    imagen = imagen.transpose(
                        Image.FLIP_TOP_BOTTOM
                    )

                    robot = d.get("robot")

                    rx_rot = None
                    ry_rot = None

                    if robot is not None:

                        rx, ry, a = robot

                        # Girar mapa para que YORK
                        # siempre apunte hacia arriba.

                        giro = math.pi/2-a

                        dx = rx-w/2.0
                        dy = h/2.0-ry

                        imagen = imagen.rotate(
                            math.degrees(giro),
                            resample=Image.NEAREST,
                            expand=True,
                            fillcolor=(48, 48, 48)
                        )

                        nw, nh = imagen.size

                        rx_rot = (
                            nw/2.0
                            + dx*math.cos(giro)
                            + dy*math.sin(giro)
                        )

                        ry_rot = (
                            nh/2.0
                            - dx*math.sin(giro)
                            + dy*math.cos(giro)
                        )

                    # Ajustar al espacio disponible.

                    w, h = imagen.size

                    cw = canvas.winfo_width()
                    ch = canvas.winfo_height()

                    escala = min(
                        cw/float(w),
                        ch/float(h)
                    ) * 0.97

                    iw = max(1, int(w*escala))
                    ih = max(1, int(h*escala))

                    ox = (cw-iw)/2.0
                    oy = (ch-ih)/2.0

                    imagen = imagen.resize(
                        (iw, ih),
                        Image.NEAREST
                    )

                    canvas.delete("all")

                    paso = max(
                        25,
                        int(0.50/res*escala)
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

                    # Robot siempre mirando arriba.

                    if rx_rot is not None:

                        cx = ox+rx_rot*iw/float(w)
                        cy = oy+ry_rot*ih/float(h)

                        dibujar_robot(
                            cx,
                            cy,
                            math.pi/2,
                            escala,
                            res
                        )

                    estado.config(
                        text=("VISTA FRONTAL | SOLO VISUAL" if robot is not None else "ESPERANDO ORIENTACION"),
                        fg="#22c55e"
                    )

                except Exception as error:

                    estado.config(
                        text="Mapa: " + str(error),
                        fg="#94a3b8"
                    )

            else:

                canvas.delete("all")

                estado.config(
                    text="Esperando datos del mapa...",
                    fg="#94a3b8"
                )

        panel.after(500, dibujar)

    def destruido(evento):

        if evento.widget is panel:
            cerrar()

    panel.bind("<Destroy>", destruido)
    panel.after(500, dibujar)

    return panel


# ==========================================
# VENTANA GRANDE DEL BOTON LIDAR Y MAPEO
# ==========================================

def abrir_mapa_visual(principal):

    ventana = tk.Toplevel(principal)

    ventana.title("YORK - LiDAR y mapeo")
    ventana.geometry("1100x780")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    driver = None

    # Si no existe un maestro ROS, iniciar
    # exclusivamente el controlador LiDAR.

    entorno = (
        "source /opt/ros/melodic/setup.bash && "
        "source ~/ldlidar_ros_ws/devel/setup.bash && "
    )

    try:

        prueba = subprocess.run(
            [
                "bash", "-c",
                entorno + "timeout 2 rosnode list"
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4
        )

        if prueba.returncode != 0:

            driver = subprocess.Popen(
                [
                    "bash", "-c",
                    entorno +
                    "exec roslaunch ldlidar_stl_ros ld06.launch"
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )

    except Exception as error:

        print(
            "Inicio LiDAR visual:",
            error,
            flush=True
        )

    def cerrar():

        ventana.destroy()

        if driver is not None:

            try:
                os.killpg(
                    driver.pid,
                    signal.SIGINT
                )
            except ProcessLookupError:
                pass

    tk.Button(
        ventana,
        text="VOLVER",
        bg="#334155",
        fg="white",
        font=("Arial", 12, "bold"),
        command=cerrar
    ).pack(
        side="bottom",
        fill="x",
        padx=5,
        pady=5
    )

    instalar_mapa_visual(
        ventana,
        lambda: True,
        grande=True
    )

    ventana.protocol(
        "WM_DELETE_WINDOW",
        cerrar
    )
