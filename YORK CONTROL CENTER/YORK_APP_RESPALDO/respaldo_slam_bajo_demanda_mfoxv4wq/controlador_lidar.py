# -*- coding: utf-8 -*-

import os
import time
import signal
import threading
import subprocess
import queue


class ControladorLidar:

    def __init__(self):

        self.ruta = os.path.dirname(
            os.path.abspath(__file__)
        )

        self.ros = None
        self.monitor = None

        self.mensajes = queue.Queue()

        self.estado = "DESCONECTADO"
        self.distancia = None
        self.ultima = None

    # =====================================
    # INICIAR ROS Y LIDAR
    # =====================================

    def iniciar(self):

        self.detener()

        self.estado = "INICIANDO"

        entorno = (
            'source /opt/ros/melodic/setup.bash && '
            'source ~/ldlidar_ros_ws/devel/setup.bash && '
        )

        try:

            with open(
                os.path.join(self.ruta, "lidar_ros.log"),
                "w"
            ) as registro:

                self.ros = subprocess.Popen(
                    [
                        "bash",
                        "-c",
                        entorno +
                        "exec roslaunch ./york_integrado.launch"
                    ],
                    cwd=self.ruta,
                    stdout=registro,
                    stderr=subprocess.STDOUT,
                    start_new_session=True
                )

            self.monitor = subprocess.Popen(
                [
                    "bash",
                    "-c",
                    entorno +
                    "exec /usr/bin/python -u puente_lidar.py"
                ],
                cwd=self.ruta,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                start_new_session=True
            )

            hilo = threading.Thread(
                target=self.leer,
                args=(self.monitor,),
                daemon=True
            )

            hilo.start()

        except Exception:

            self.detener()
            self.estado = "ERROR"

    # =====================================
    # RECIBIR INFORMACION
    # =====================================

    def leer(self, proceso):

        for linea in proceso.stdout:

            linea = linea.strip()

            if linea.startswith("LIDAR|"):

                datos = linea.split("|")

                if len(datos) != 3:
                    continue

                estado = datos[1]

                try:
                    distancia = float(datos[2])
                except ValueError:
                    distancia = None

                self.mensajes.put(
                    (
                        proceso,
                        estado,
                        distancia,
                        time.monotonic()
                    )
                )

    # =====================================
    # CONSULTAR SEGURIDAD
    # =====================================

    def consultar(self):

        if self.monitor is None:

            return self.estado, None

        if (
            self.monitor.poll() is not None
            or self.ros is None
            or self.ros.poll() is not None
        ):

            return "DESCONECTADO", None

        while not self.mensajes.empty():

            proceso, estado, distancia, tiempo = (
                self.mensajes.get()
            )

            if proceso is self.monitor:

                self.estado = estado
                self.distancia = distancia
                self.ultima = tiempo

        if self.ultima is not None:

            if time.monotonic() - self.ultima > 0.25:

                return "DESCONECTADO", None

        return self.estado, self.distancia

    # =====================================
    # CERRAR PROCESOS
    # =====================================

    def cerrar_proceso(self, proceso):

        if proceso is None:
            return

        try:

            os.killpg(proceso.pid, signal.SIGINT)

            proceso.wait(timeout=2)

        except subprocess.TimeoutExpired:

            try:

                os.killpg(
                    proceso.pid,
                    signal.SIGKILL
                )

            except ProcessLookupError:

                pass

            proceso.wait()

        except ProcessLookupError:

            pass

    def detener(self):

        self.cerrar_proceso(self.monitor)
        self.cerrar_proceso(self.ros)

        self.monitor = None
        self.ros = None

        self.estado = "DESCONECTADO"
        self.distancia = None
        self.ultima = None
