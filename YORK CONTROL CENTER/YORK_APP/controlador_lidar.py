# -*- coding: utf-8 -*-

import os
import math
import time
import signal
import threading
import subprocess


class ControladorLidar:

    def __init__(self):
        self.al_bloquear = None

        self.ruta = os.path.dirname(
            os.path.abspath(__file__)
        )

        self.ros = None
        self.monitor = None

        self.bloqueo = threading.RLock()
        self.sectores = (None, None, None)

        self.estado = "DESCONECTADO"
        self.distancia = None
        self.ultima = None

    # =====================================
    # INICIAR ROS Y LIDAR
    # =====================================

    def iniciar(self, con_hector=True):

        if (
            self.ros is not None and self.ros.poll() is None
            and self.monitor is not None and self.monitor.poll() is None
        ):
            return True

        self.detener()
        self.estado = "INICIANDO"
        lanzamiento = (
            "./york_integrado.launch" if con_hector else "ldlidar_stl_ros ld06.launch"
        )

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
                        "exec roslaunch " + lanzamiento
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
            return True

        except Exception:

            self.detener()
            self.estado = "ERROR"
            return False

    # =====================================
    # RECIBIR INFORMACION
    # =====================================

    def leer(self, proceso):

        for linea in proceso.stdout:

            linea = linea.strip()

            if linea.startswith("LIDAR|"):

                datos = linea.split("|")

                if len(datos) not in (3, 6, 8):
                    continue

                estado = datos[1]

                try:
                    distancia = float(datos[2])
                except ValueError:
                    distancia = None

                sectores = (None, None, None)

                if len(datos) == 8:

                    def convertir(valor):
                        try:
                            numero = float(valor)
                            return numero if math.isfinite(numero) else None
                        except (ValueError, TypeError):
                            return None

                    sectores = (
                        convertir(datos[6]),
                        convertir(datos[7]),
                        convertir(datos[4])
                    )

                nuevo_bloqueo = False
                with self.bloqueo:
                    if proceso is self.monitor:
                        nuevo_bloqueo = estado == "BLOQUEADO" and self.estado != estado
                        self.estado = estado
                        self.distancia = distancia
                        self.ultima = time.monotonic()
                        self.sectores = sectores
                if nuevo_bloqueo and self.al_bloquear is not None:
                    angulo, edad_scan, edad_recepcion = datos[3:6] if len(datos) >= 6 else ("None",) * 3
                    self.al_bloquear(distancia, angulo, edad_scan, edad_recepcion)

    # =====================================
    # CONSULTAR SEGURIDAD
    # =====================================

    def consultar(self):
        with self.bloqueo:
            if self.monitor is None:
                return self.estado, None

            if (
                self.monitor.poll() is not None
                or self.ros is None
                or self.ros.poll() is not None
            ):
                return "DESCONECTADO", None

            if self.ultima is not None and time.monotonic() - self.ultima > 0.25:
                return "DESCONECTADO", None

            return self.estado, self.distancia

    # =====================================
    # CERRAR PROCESOS
    # =====================================

    def retroceso_seguro(self):

        with self.bloqueo:

            permitido = self.retroceso_seguro_original()

            if permitido:
                return True

            ahora = time.monotonic()

            if ahora-getattr(self,"ultimo_diag_retroceso",0) >= 1.0:

                self.ultimo_diag_retroceso = ahora

                estado,minima = self.consultar()
                frente,atras,edad = self.sectores

                if edad is not None and self.ultima is not None:
                    edad += ahora-self.ultima

                print(
                    "[YORK] RETROCESO RECHAZADO: "
                    "estado={} minima={} frente={} "
                    "atras={} edad={}".format(
                        estado,minima,frente,atras,edad
                    ),
                    flush=True
                )

            return False

    def retroceso_seguro_original(self):
        with self.bloqueo:

            estado, minima = self.consultar()

            if estado != "DESPEJADO" or minima is None:
                return False

            frente, atras, edad = self.sectores

            if any(
                v is None or not math.isfinite(v)
                for v in (minima, frente, atras, edad)
            ):
                return False

            if self.ultima is None:
                return False

            edad += time.monotonic() - self.ultima

            return (
                0 <= edad <= 0.25
                and minima > 0.39
                and frente > 0.39
                and atras > 0.39
            )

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

        with self.bloqueo:
            monitor, ros = self.monitor, self.ros
            self.monitor = None
            self.ros = None
            self.estado = "DESCONECTADO"
            self.distancia = None
            self.ultima = None

        try:
            self.cerrar_proceso(monitor)
        finally:
            self.cerrar_proceso(ros)
