# -*- coding: utf-8 -*-

import tkinter as tk
from PIL import Image, ImageTk
import os
import time
import subprocess


class PanelMapaYorkSeguro(tk.Frame):

    def __init__(self, padre, obtener_proceso, carpeta):

        super().__init__(padre, bg="#1e293b")

        self.obtener_proceso = obtener_proceso
        self.carpeta = carpeta
        self.lector = None
        self.propietario = None
        self.destino = None
        self.foto = None
        self.fecha = None
        self.tarea = None

        tk.Label(
            self,
            text="MAPA LIDAR - HECTOR SLAM",
            bg="#1e293b",
            fg="white",
            font=("Arial", 10, "bold")
        ).pack(fill="x")

        self.canvas = tk.Canvas(
            self,
            height=130,
            width=220,
            bg="#030712",
            highlightthickness=0
        )

        self.canvas.pack(fill="x", padx=4)

        self.figura = self.canvas.create_image(
            0, 0, anchor="center"
        )

        self.estado = tk.Label(
            self,
            text="Esperando mapa",
            bg="#1e293b",
            fg="#eab308",
            font=("Arial", 9)
        )

        self.estado.pack(fill="x")

        self.bind("<Destroy>", self.cerrar)

        self.tarea = self.after(
            1000, self.actualizar
        )

    def limpiar(self, texto):

        self.canvas.itemconfigure(
            self.figura, image=""
        )

        self.foto = None
        self.fecha = None

        self.estado.config(
            text=texto,
            fg="#eab308"
        )

    def detener_lector(self):

        if self.lector is not None:

            if self.lector.poll() is None:
                self.lector.kill()

            self.lector = None

    def actualizar(self):

        try:

            proceso = self.obtener_proceso()

            if proceso is not self.propietario:

                self.detener_lector()

                self.propietario = proceso

                self.limpiar("Esperando mapa")

                if proceso is not None:

                    self.destino = os.path.join(
                        self.carpeta,
                        "mapa_{}.pgm".format(
                            proceso.pid
                        )
                    )

                    ruta = os.path.join(
                        os.path.dirname(
                            os.path.abspath(__file__)
                        ),
                        "lector_mapa_york.py"
                    )

                    self.lector = subprocess.Popen(
                        [
                            "bash", "-c",
                            "source /opt/ros/melodic/setup.bash && "
                            "exec nice -n 10 /usr/bin/python2 "
                            '"$1" "$2"',
                            "bash",
                            ruta,
                            self.destino
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )

            if proceso is None or proceso.poll() is not None:

                self.detener_lector()
                self.limpiar("Mapa en espera")
                return

            if self.lector is None or self.lector.poll() is not None:

                self.limpiar("Lector no disponible")
                return

            if not os.path.isfile(self.destino):

                self.limpiar("Esperando /map")
                return

            fecha = os.path.getmtime(
                self.destino
            )

            if time.time() - fecha > 6:

                self.limpiar("Mapa no disponible")
                return

            if fecha == self.fecha:
                return

            ancho = self.canvas.winfo_width()
            alto = self.canvas.winfo_height()

            if min(ancho, alto) < 2:
                return

            with Image.open(self.destino) as original:

                imagen = original.convert("RGB")

                imagen.thumbnail(
                    (ancho, alto),
                    Image.NEAREST
                )

            self.foto = ImageTk.PhotoImage(
                imagen
            )

            self.canvas.coords(
                self.figura,
                ancho / 2,
                alto / 2
            )

            self.canvas.itemconfigure(
                self.figura,
                image=self.foto
            )

            self.fecha = fecha

            self.estado.config(
                text="MAPA ACTIVO",
                fg="#22c55e"
            )

        except Exception:

            self.limpiar("Mapa no disponible")

        finally:

            if self.winfo_exists():

                self.tarea = self.after(
                    1000, self.actualizar
                )

    def cerrar(self, evento):

        if evento.widget is not self:
            return

        if self.tarea is not None:

            try:
                self.after_cancel(self.tarea)
            except tk.TclError:
                pass

        self.detener_lector()
