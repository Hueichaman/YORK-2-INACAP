# -*- coding: utf-8 -*-

import rospy
import math

from sensor_msgs.msg import LaserScan


def recibir(scan):

    puntos = []

    for i, distancia in enumerate(scan.ranges):

        if math.isnan(distancia) or math.isinf(distancia):
            continue

        if distancia <= 0:
            continue

        if distancia > scan.range_max:
            continue

        angulo = math.degrees(
            scan.angle_min + i * scan.angle_increment
        )

        if distancia < 0.25:

            puntos.append((distancia, angulo))

    puntos.sort()

    if puntos:

        print("-----------------------------")

        print("PUNTOS CERCANOS:", len(puntos))

        for distancia, angulo in puntos[:5]:

            print(
                "Distancia: %.1f cm | Angulo: %.1f grados"
                % (distancia * 100, angulo)
            )

    else:

        print("SIN PUNTOS CRITICOS")


rospy.init_node("diagnostico_lidar", anonymous=True)

rospy.Subscriber(
    "/scan",
    LaserScan,
    recibir,
    queue_size=1
)

rospy.spin()
