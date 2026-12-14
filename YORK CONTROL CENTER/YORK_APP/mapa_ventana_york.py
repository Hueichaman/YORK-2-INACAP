
# -*- coding: utf-8 -*-
from __future__ import print_function
import os
import sys
import math
import time
import json


def yaw(q):
    return math.atan2(
        2*(q.w*q.z+q.x*q.y),
        1-2*(q.y*q.y+q.z*q.z)
    )


def convertir(datos, w, h, res, origen):
    import numpy as np

    if w < 1 or h < 1 or w*h > 4194304:
        raise ValueError("Mapa invalido")

    if not 0 < res < 10:
        raise ValueError("Resolucion invalida")

    a = np.asarray(datos, dtype=np.int8).reshape(h, w)

    filas = np.flatnonzero(np.any(a >= 0, axis=1))
    cols = np.flatnonzero(np.any(a >= 0, axis=0))

    if not len(filas) or not len(cols):
        raise ValueError("Mapa vacio")

    x = max(0, int(cols[0])-12)
    y = max(0, int(filas[0])-12)

    x2 = min(w, int(cols[-1])+13)
    y2 = min(h, int(filas[-1])+13)

    paso = max(
        1,
        int(math.ceil(max(x2-x, y2-y)/400.0))
    )

    a = a[y:y2:paso, x:x2:paso][::-1]

    img = np.full(a.shape, 128, dtype=np.uint8)
    img[a == 0] = 240
    img[a > 0] = 25

    meta = dict(
        w=int(a.shape[1]),
        h=int(a.shape[0]),
        x=x,
        y=y,
        paso=paso,
        res=res,
        origen=origen
    )

    return meta, img.tobytes()


def pixel(meta, x, y):

    ox, oy, a = meta["origen"]

    c = math.cos(a)
    s = math.sin(a)

    u = (c*(x-ox)+s*(y-oy))/meta["res"]
    v = (-s*(x-ox)+c*(y-oy))/meta["res"]

    return (
        (u-meta["x"])/meta["paso"]+0.5,
        meta["h"]-(v-meta["y"])/meta["paso"]-0.5
    )


def prueba():

    m, b = convertir(
        [-1,0,100,0],
        2,2,0.1,[0,0,0]
    )

    assert list(bytearray(b)) == [25,240,128,240]
    assert pixel(m,0,0) == (0.5,1.5)

    m, b = convertir(
        [0]*1000000,
        1000,1000,0.05,[0,0,0]
    )

    assert max(m["w"],m["h"]) <= 400

    print("CONVERSION Y COORDENADAS: OK")


# =====================================
# LECTOR ROS INDEPENDIENTE
# =====================================

def lector(destino, padre):

    import ctypes
    import signal
    import threading

    ctypes.CDLL(None).prctl(
        1, signal.SIGTERM, 0, 0, 0
    )

    if os.getppid() != padre:
        return

    import rospy
    from nav_msgs.msg import OccupancyGrid
    from geometry_msgs.msg import PoseStamped

    lock = threading.Lock()
    datos = {}
    ruta = []
    ultimo = [0.0]

    def mapa(msg):

        ahora = time.time()

        with lock:
            if ahora-ultimo[0] < 0.9:
                return
            ultimo[0] = ahora

        try:
            i = msg.info
            p = i.origin

            m, b = convertir(
                msg.data,
                i.width,
                i.height,
                i.resolution,
                [
                    p.position.x,
                    p.position.y,
                    yaw(p.orientation)
                ]
            )

            with lock:

                frame = msg.header.frame_id.lstrip("/")

                if (
                    datos.get("frame") != frame
                    or ahora-datos.get("map_t",0)>8
                ):
                    ruta[:] = []

                datos.update(
                    meta=m,
                    imagen=b,
                    frame=frame,
                    map_t=ahora
                )

        except Exception:
            pass

    def pose(msg):

        ahora = time.time()
        p = msg.pose

        pos = [
            p.position.x,
            p.position.y,
            yaw(p.orientation)
        ]

        if not all(
            not math.isnan(v) and not math.isinf(v)
            for v in pos
        ):
            return

        with lock:

            frame = msg.header.frame_id.lstrip("/")

            if (
                datos.get("pose_frame") != frame
                or ahora-datos.get("pose_t",0)>3
            ):
                ruta[:] = []

            datos.update(
                pose=pos,
                pose_frame=frame,
                pose_t=ahora
            )

            if (
                frame == datos.get("frame")
                and ahora-datos.get("map_t",0)<8
            ):
                if not ruta or math.hypot(
                    pos[0]-ruta[-1][0],
                    pos[1]-ruta[-1][1]
                ) >= 0.05:

                    ruta.append(pos[:2])
                    del ruta[:-500]

    rospy.init_node(
        "york_mapa_ventana",
        anonymous=True
    )

    subs = [
        rospy.Subscriber(
            "/map",
            OccupancyGrid,
            mapa,
            queue_size=1,
            buff_size=8388608
        ),
        rospy.Subscriber(
            "/slam_out_pose",
            PoseStamped,
            pose,
            queue_size=1
        )
    ]

    while not rospy.is_shutdown() and os.getppid()==padre:

        ahora = time.time()

        with lock:

            m = dict(datos.get("meta",{}))
            b = datos.get("imagen")

            m["map_t"] = datos.get("map_t",0)

            valido = (
                ahora-datos.get("pose_t",0)<2
                and datos.get("frame") ==
                datos.get("pose_frame")
            )

            m["pose"] = datos.get("pose") if valido else None
            m["ruta"] = list(ruta) if valido else []

        if b is not None and ahora-m["map_t"]<8:

            try:
                with open(destino+".tmp","wb") as f:

                    f.write(
                        (json.dumps(m)+"\n").encode("ascii")
                    )

                    f.write(b)

                os.rename(destino+".tmp",destino)

            except IOError:
                pass

        time.sleep(1)


# =====================================
# MODO ROS PYTHON 2
# =====================================

if __name__ == "__main__":

    if sys.argv[1] == "--prueba":

        import rospy
        from nav_msgs.msg import OccupancyGrid
        from geometry_msgs.msg import PoseStamped

        prueba()

    else:
        lector(sys.argv[1],int(sys.argv[2]))


# =====================================
# VENTANA GRAFICA PYTHON 3
# =====================================

else:

    import tkinter as tk
    from PIL import Image, ImageTk
    import subprocess

    class VentanaMapaYork:

        def __init__(
            self, padre, cabecera, obtener, carpeta, contenedor=None
        ):

            self.padre = padre
            self.contenedor = contenedor

            from configuracion_york import cargar_ajustes
            self.ajustes = cargar_ajustes()

            self.obtener = obtener
            self.carpeta = carpeta

            self.proc = None
            self.owner = None
            self.win = None
            self.auto = self.ajustes["mapa_automatico"]

            self.zoom = self.ajustes["zoom"]
            self.destino = None
            self.tarea = None
            self.intento = 0

            self.boton = tk.Button(
                cabecera,
                text="ABRIR MAPA",
                command=self.abrir,
                bg="#334155",
                fg="white"
            )

            self.boton.pack(side="right",padx=4)

            padre.bind(
                "<Destroy>",
                self.destruir,
                add="+"
            )

            self.tarea = padre.after(
                1000,self.actualizar
            )

        def detener(self):

            p = self.proc
            self.proc = None

            if p is not None and p.poll() is None:
                try:
                    p.kill()
                except OSError:
                    pass

        def cerrar(self):

            self.auto = False
            self.detener()

            if self.win is not None:

                w = self.win
                self.win = None
                w.destroy()

        def destruir(self,e):

            if e.widget is self.padre:

                self.detener()

                if self.tarea is not None:
                    try:
                        self.padre.after_cancel(self.tarea)
                    except tk.TclError:
                        pass


        def abrir(self):

            if self.win is not None:

                if self.contenedor is None:
                    self.win.deiconify()
                    self.win.lift()

                return

            if self.contenedor is not None:

                self.win = tk.Frame(
                    self.contenedor,
                    bg="#111827"
                )

                self.win.pack(
                    fill="both",
                    expand=True
                )

            else:

                self.win = tk.Toplevel(self.padre)

                self.win.title("YORK - Mapa")
                self.win.geometry("540x500")
                self.win.minsize(300,260)
                self.win.configure(bg="#111827")

                self.win.protocol(
                    "WM_DELETE_WINDOW",
                    self.cerrar
                )

            barra = tk.Frame(
                self.win,
                bg="#1e293b"
            )

            barra.pack(fill="x")

            for t,f in [
                ("-",lambda:self.ajustar(0.8)),
                ("+",lambda:self.ajustar(1.25)),
                ("AJUSTAR",lambda:self.ajustar(0))
            ]:

                tk.Button(
                    barra,
                    text=t,
                    command=f
                ).pack(
                    side="left",
                    padx=3,
                    pady=3
                )

            self.estado = tk.Label(
                self.win,
                text="Esperando mapa / YORK mapea",
                bg="#111827",
                fg="white"
            )

            self.estado.pack(fill="x")

            self.canvas = tk.Canvas(
                self.win,
                bg="#030712",
                highlightthickness=0
            )

            self.canvas.pack(
                fill="both",
                expand=True
            )

            self.foto = None
            self.zoom = self.ajustes["zoom"]

            if (
                self.win is not None
                and str(self.estado.cget("text")).startswith(
                    ("Esperando","Cargando mapa")
                )
            ):
                self.vacio("Esperando mapa")


        def ajustar(self,f):

            self.zoom = (
                max(0.5,min(4.0,self.zoom*f))
                if f else 1.0
            )

        def vacio(self,texto):

            if (
                self.win is not None
                and str(texto).startswith((
                    "Esperando mapa",
                    "Esperando /map",
                    "Esperando posicion",
                    "Cargando mapa"
                ))
            ):

                self.canvas.delete("all")
                self.foto = None

                etiqueta = self.estado

                if (
                    getattr(
                        self,"carga_etiqueta_v2",None
                    ) is etiqueta
                    and str(
                        etiqueta.cget("text")
                    ).startswith("Cargando mapa")
                ):
                    return

                self.carga_etiqueta_v2 = etiqueta

                token = object()
                self.carga_token_v2 = token

                def animar(n):

                    if (
                        self.win is None
                        or self.estado is not etiqueta
                        or self.carga_token_v2 is not token
                        or not etiqueta.winfo_exists()
                    ):
                        return

                    if not str(
                        etiqueta.cget("text")
                    ).startswith("Cargando mapa"):
                        return

                    etiqueta.config(
                        text="Cargando mapa"+"."*n,
                        fg="#38bdf8",
                        font=("Arial",12,"bold")
                    )

                    etiqueta.after(
                        300,
                        lambda:animar(n%7+1)
                    )

                etiqueta.config(text="Cargando mapa.")
                animar(1)

                return



            if self.win is not None:

                self.canvas.delete("all")
                self.foto = None

                self.estado.config(
                    text=texto
                )


        def dibujar_head_up(self, m, b):

            p = m.get("pose")

            if p is None:
                self.vacio("Esperando posicion del robot")
                return

            w, h = m["w"], m["h"]

            cw = self.canvas.winfo_width()
            ch = self.canvas.winfo_height()

            if min(cw, ch) < 2:
                return

            cx = cw / 2.0
            cy = ch / 2.0

            escala = min(
                cw / float(w),
                ch / float(h),
                800.0 / max(w, h)
            ) * self.zoom

            escala = min(
                escala,
                1200.0 / max(w, h)
            )

            pu, pv = pixel(m, p[0], p[1])

            # Orientacion respecto al origen del mapa.

            theta = p[2] - m["origen"][2]

            s = math.sin(theta)
            c = math.cos(theta)

            a = s / escala
            b1 = -c / escala
            d = c / escala
            e = s / escala

            matriz = (
                a, b1, pu-a*cx-b1*cy,
                d, e, pv-d*cx-e*cy
            )

            original = Image.frombytes(
                "L", (w,h), b
            )

            transformada = original.transform(
                (cw,ch),
                Image.AFFINE,
                matriz,
                Image.NEAREST
            )

            mascara = Image.new(
                "L", (w,h), 255
            ).transform(
                (cw,ch),
                Image.AFFINE,
                matriz,
                Image.NEAREST
            )

            # Gris para zonas desconocidas.

            imagen = Image.new(
                "L", (cw,ch), 128
            )

            imagen.paste(
                transformada,
                (0,0),
                mascara
            )

            self.foto = ImageTk.PhotoImage(
                imagen,
                master=self.win
            )

            canvas = self.canvas

            canvas.delete("all")

            canvas.create_image(
                0,0,
                image=self.foto,
                anchor="nw"
            )

            def xy(x,y):

                u,v = pixel(m,x,y)

                du = u-pu
                dv = v-pv

                return (
                    cx+escala*(s*du+c*dv),
                    cy+escala*(-c*du+s*dv)
                )

            ajustes = getattr(
                self, "ajustes", {}
            )

            puntos = [
                xy(*q)
                for q in m.get("ruta", [])
            ]

            if (
                ajustes.get("trayectoria", True)
                and len(puntos)>1
            ):

                canvas.create_line(
                    *[
                        valor
                        for q in puntos
                        for valor in q
                    ],
                    fill="#2563eb",
                    width=2
                )

            radio = (
                0.39 /
                m["res"] /
                m["paso"] *
                escala
            )

            if ajustes.get("radio", True):

                canvas.create_oval(
                    cx-radio, cy-radio,
                    cx+radio, cy+radio,
                    outline="#16a34a",
                    dash=(4,3),
                    width=2
                )

            # Robot permanentemente centrado.

            canvas.create_oval(
                cx-5,cy-5,cx+5,cy+5,
                fill="#2563eb",
                outline="white"
            )

            largo = max(
                20,
                0.23/m["res"]/m["paso"]*escala
            )

            # Flecha permanentemente hacia arriba.

            canvas.create_line(
                cx,cy,
                cx,cy-largo,
                fill="#2563eb",
                width=4,
                arrow="last"
            )

            canvas.create_text(
                cx,18,
                text="FRENTE DEL ROBOT",
                fill="#111827",
                font=("Arial",11,"bold")
            )

            self.estado.config(
                text="Mapa centrado | Referencia: 39 cm"
            )


        def dibujar(self,m,b):

            if getattr(self, "contenedor", None) is not None:
                return self.dibujar_head_up(m,b)


            w,h = m["w"],m["h"]

            cw = self.canvas.winfo_width()
            ch = self.canvas.winfo_height()

            if min(cw,ch)<2:
                return

            e = min(
                cw/float(w),
                ch/float(h),
                800.0/max(w,h)
            )*self.zoom

            e = min(e,1200.0/max(w,h))

            iw = max(1,int(w*e))
            ih = max(1,int(h*e))

            e = min(
                iw/float(w),
                ih/float(h)
            )

            ox = (cw-iw)/2.0
            oy = (ch-ih)/2.0

            imagen = Image.frombytes(
                "L",(w,h),b
            ).resize(
                (iw,ih),Image.NEAREST
            )

            self.foto = ImageTk.PhotoImage(
                imagen,
                master=self.win
            )

            c = self.canvas
            c.delete("all")

            c.create_image(
                ox,oy,
                image=self.foto,
                anchor="nw"
            )

            def xy(x,y):

                u,v = pixel(m,x,y)

                return (
                    ox+u*iw/w,
                    oy+v*ih/h
                )

            # Trayectoria de YORK.

            puntos = [
                xy(*p) for p in m["ruta"]
            ]

            if self.ajustes["trayectoria"] and len(puntos)>1:

                c.create_line(
                    *[v for p in puntos for v in p],
                    fill="#2563eb",
                    width=2
                )

            p = m.get("pose")

            if p is not None:

                x,y = xy(p[0],p[1])

                # Radio de seguridad 39 cm.

                r = 0.39/m["res"]/m["paso"]*e

                c.create_oval(
                    x-r,y-r,x+r,y+r,
                    state="normal" if self.ajustes["radio"] else "hidden",
                    outline="#16a34a",
                    dash=(4,3),
                    width=2
                )

                x2,y2 = xy(
                    p[0]+0.23*math.cos(p[2]),
                    p[1]+0.23*math.sin(p[2])
                )

                c.create_oval(
                    x-5,y-5,x+5,y+5,
                    fill="#2563eb",
                    outline="white"
                )

                c.create_line(
                    x,y,x2,y2,
                    fill="#2563eb",
                    width=3,
                    arrow="last"
                )

            self.estado.config(
                text=(
                    "Mapa activo | Radio 0.39 m"
                    if p is not None
                    else "Mapa activo | Pose no disponible"
                ),
                fg="#22c55e"
            )

        def actualizar(self):

            try:

                owner = self.obtener()

                if owner is not self.owner:

                    self.detener()

                    self.owner = owner
                    self.auto = self.ajustes["mapa_automatico"]
                    self.intento = 0

                    self.vacio("Esperando mapa")

                    self.destino = (
                        os.path.join(
                            self.carpeta,
                            "mapa_ventana_%s.bin"%owner.pid
                        )
                        if owner else None
                    )

                if owner is None or owner.poll() is not None:

                    self.detener()
                    self.vacio("YORK detenido")
                    return

                if not self.auto and self.win is None:
                    return

                if self.proc is None or self.proc.poll() is not None:

                    if time.monotonic()-self.intento<10:
                        return

                    self.intento = time.monotonic()

                    for p in (
                        self.destino,
                        self.destino+".tmp"
                    ):
                        try:
                            os.unlink(p)
                        except OSError:
                            pass

                    self.proc = subprocess.Popen(
                        [
                            "bash","-c",
                            "source /opt/ros/melodic/setup.bash && "
                            'exec nice -n 10 /usr/bin/python2 "$1" "$2" "$3"',
                            "bash",
                            os.path.abspath(__file__),
                            self.destino,
                            str(os.getpid())
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )

                if (
                    not os.path.isfile(self.destino)
                    or time.time()-os.path.getmtime(self.destino)>4
                ):

                    self.vacio(
                        "Esperando /map - diga YORK mapea"
                    )

                    return

                with open(self.destino,"rb") as f:

                    m = json.loads(
                        f.readline(65536).decode("ascii")
                    )

                    b = f.read(160001)

                if (
                    time.time()-m["map_t"]>8
                    or len(b)!=m["w"]*m["h"]
                    or max(m["w"],m["h"])>400
                ):

                    self.vacio("Mapa no disponible")
                    return

                if (
                    self.win is None
                    and self.auto
                    and m.get("pose") is not None
                ):
                    self.abrir()

                if self.win is not None:
                    self.dibujar(m,b)

            except Exception:

                self.vacio("Mapa no disponible")

            finally:

                if self.padre.winfo_exists():

                    self.tarea = self.padre.after(
                        1000,self.actualizar
                    )
