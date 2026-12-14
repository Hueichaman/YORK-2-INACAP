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
        self.hector = None
        self.requiere_hector = False
        self.ciclo = threading.RLock()
        self.angulo = None
        self.acumulado = 0.0
        self.ultima = None
        self.bloqueo = threading.Lock()

    def _abrir(self, orden, salida):
        entorno = (
            "source /opt/ros/melodic/setup.bash && "
            "source ~/ldlidar_ros_ws/devel/setup.bash && exec "
        )
        return subprocess.Popen(
            ["bash", "-c", entorno + orden],
            cwd=self.ruta,
            stdout=salida,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            start_new_session=True
        )

    def iniciar(self, con_hector=False):
        with self.ciclo:
            if self.en_ejecucion() and self.requiere_hector == con_hector:
                return

            self.detener()
            hector = None
            try:
                if con_hector:
                    # El maestro pertenece al arranque permanente del LD06.
                    with open(
                        os.path.join(self.ruta,"hector_york.log"),
                        "a"
                    ) as registro:
                        registro.write("\\nARRANQUE HECTOR\\n".replace("\\\\n",chr(10)))
                        registro.flush()
                        hector = self._abrir(
                            "roslaunch --wait ldlidar_stl_ros york_slam.launch",
                            registro
                        )
                proceso = self._abrir("/usr/bin/python -u puente_orientacion.py", subprocess.PIPE)
            except Exception:
                self._cerrar(hector)
                raise

            with self.bloqueo:
                self.hector = hector
                self.proceso = proceso
                self.requiere_hector = con_hector

            threading.Thread(target=self.leer, args=(proceso,), daemon=True).start()

    def _vivos(self):
        return (
            self.proceso is not None and self.proceso.poll() is None
            and (not self.requiere_hector or (
                self.hector is not None and self.hector.poll() is None
            ))
        )

    def en_ejecucion(self):
        with self.bloqueo:
            return self._vivos()

    def leer(self, proceso):

        for linea in proceso.stdout:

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

                    if proceso is not self.proceso or not self._vivos():
                        return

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

            if not self._vivos():
                return None

            if self.ultima is None:
                return None

            if time.monotonic() - self.ultima > 0.35:
                return None

            return self.acumulado

    @staticmethod
    def _cerrar(proceso):
        if proceso is None or proceso.poll() is not None:
            return
        try:
            os.killpg(proceso.pid, signal.SIGINT)
            proceso.wait(timeout=8)
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proceso.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proceso.wait(timeout=3)

    def detener(self):
        with self.ciclo:
            with self.bloqueo:
                puente, hector = self.proceso, self.hector
                self.proceso = self.hector = None
                self.angulo = self.ultima = None
                self.acumulado = 0.0
                self.requiere_hector = False

            try:
                self._cerrar(puente)
            finally:
                self._cerrar(hector)
