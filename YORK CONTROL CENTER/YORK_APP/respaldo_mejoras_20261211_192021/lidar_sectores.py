# -*- coding: utf-8 -*-

import rospy
import math

from sensor_msgs.msg import LaserScan


RADIO = 0.39

OFFSET = 0.0

sectores = {
    "DELANTE": 0,
    "IZQUIERDA": 90,
    "DETRAS": 180,
    "DERECHA": -90
}


def recibir(scan):

    distancias = {
        nombre: [] for nombre in sectores
    }

    for i, distancia in enumerate(scan.ranges):

        if math.isnan(distancia):
            continue

        if math.isinf(distancia):
            continue

        if distancia <= 0:
            continue

        if distancia < scan.range_min:
            continue

        if distancia > scan.range_max:
            continue

        angulo = math.degrees(
            scan.angle_min +
            i * scan.angle_increment
        )

        angulo += OFFSET

        for nombre, centro in sectores.items():

            diferencia = (
                angulo - centro + 180
            ) % 360 - 180

            if abs(diferencia) <= 45:

                distancias[nombre].append(
                    distancia
                )

    resultados = {}

    for nombre, valores in distancias.items():

        if valores:
            resultados[nombre] = min(valores)

        else:
            resultados[nombre] = None

    salida = []

    for nombre in (
        "DELANTE",
        "DETRAS",
        "IZQUIERDA",
        "DERECHA"
    ):

        distancia = resultados[nombre]

        if distancia is None:

            texto = nombre + ": SIN DATOS"

        elif distancia <= RADIO:

            texto = "%s: %.2f m BLOQUEADO" % (
                nombre,
                distancia
            )

        else:

            texto = "%s: %.2f m" % (
                nombre,
                distancia
            )

        salida.append(texto)

    print(" | ".join(salida))


rospy.init_node(
    "york_lidar_sectores",
    anonymous=True
)

rospy.Subscriber(
    "/scan",
    LaserScan,
    recibir,
    queue_size=1
)

print("DETECTOR DE SECTORES INICIADO")

rospy.spin()
