# -*- coding: utf-8 -*-

import os
import math
import time
import signal
import threading
import subprocess


class ControladorAngular:

    def __init__(self):

        self.ruta = os.path.dirname(
            os.path.abspath(__file__)
        )

        self.proceso = None
        self.angulo = None
        self.acumulado = 0.0
        self.ultima = None
        self.bloqueo = threading.Lock()

    def iniciar(self):

        comando = (
            "source /opt/ros/melodic/setup.bash && "
            "source ~/ldlidar_ros_ws/devel/setup.bash && "
            "exec /usr/bin/python -u puente_orientacion.py"
        )

        self.proceso = subprocess.Popen(
            ["bash", "-c", comando],
            cwd=self.ruta,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            start_new_session=True
        )

        threading.Thread(
            target=self.leer,
            daemon=True
        ).start()

    def leer(self):

        for linea in self.proceso.stdout:

            if not linea.startswith("ANGULO|"):
                continue

            try:

                _, valor, edad = linea.strip().split("|")

                nuevo = float(valor)
                edad = float(edad)

                if not math.isfinite(nuevo):
                    continue

                if not math.isfinite(edad):
                    continue

                if not 0 <= edad <= 0.25:
                    continue

                with self.bloqueo:

                    if self.angulo is not None:

                        diferencia = (
                            nuevo - self.angulo + 180
                        ) % 360 - 180

                        self.acumulado += diferencia

                    self.angulo = nuevo
                    self.ultima = time.monotonic() - edad

            except ValueError:

                continue

    def consultar(self):

        with self.bloqueo:

            if self.proceso is None:
                return None

            if self.proceso.poll() is not None:
                return None

            if self.ultima is None:
                return None

            if time.monotonic() - self.ultima > 0.35:
                return None

            return self.acumulado

    def detener(self):

        if self.proceso is not None:

            if self.proceso.poll() is None:

                os.killpg(
                    self.proceso.pid,
                    signal.SIGINT
                )

                try:
                    self.proceso.wait(timeout=2)

                except subprocess.TimeoutExpired:
                    self.proceso.kill()
                    self.proceso.wait()
