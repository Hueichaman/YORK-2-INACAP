# -*- coding: utf-8 -*-

import subprocess
import time
import re

from evasion_york import EvasionYork

evasion = EvasionYork()

comando = (
    "source /opt/ros/melodic/setup.bash && "
    "source ~/ldlidar_ros_ws/devel/setup.bash && "
    "exec /usr/bin/python -u lidar_sectores.py"
)

proceso = subprocess.Popen(
    ["bash", "-c", comando],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    universal_newlines=True
)

ultima_decision = None

candidato = None
confirmaciones = 0
MIN_CONFIRMACIONES = 5

print("--------------------------------")
print("YORK - EVASION EN TIEMPO REAL")
print("MOTORES DESACTIVADOS")
print("--------------------------------")

try:

    for linea in proceso.stdout:

        sectores = {}

        datos = re.findall(
            r"(DELANTE|DETRAS|IZQUIERDA|DERECHA):\s*([0-9.]+)\s*m",
            linea
        )

        for nombre, distancia in datos:

            sectores[nombre] = float(distancia)

        if len(sectores) != 4:

            direccion = "STOP"
            motivo = "DATOS INCOMPLETOS"

        else:

            direccion, motivo = evasion.decidir(
                sectores
            )

        if direccion == "STOP":

            candidato = None
            confirmaciones = 0

        else:

            if direccion == candidato:

                confirmaciones += 1

            else:

                candidato = direccion
                confirmaciones = 1

            if confirmaciones < MIN_CONFIRMACIONES:

                direccion = "STOP"
                motivo = "CONFIRMANDO TRAYECTORIA"

        decision = (direccion, motivo)

        if decision != ultima_decision:

            print("--------------------------------")
            print("SECTORES:", sectores)
            print("DECISION:", direccion)
            print("MOTIVO:", motivo)
            print("--------------------------------", flush=True)

            ultima_decision = decision

except KeyboardInterrupt:

    print("\nEVASION CANCELADA")

finally:

    if proceso.poll() is None:

        proceso.terminate()
        proceso.wait()

    print("STOP")
    print("EVASION FINALIZADA")
