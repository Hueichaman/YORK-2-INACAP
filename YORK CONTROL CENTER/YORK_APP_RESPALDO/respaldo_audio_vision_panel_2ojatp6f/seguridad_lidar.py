# -*- coding: utf-8 -*-

import rospy
import math
import time

from sensor_msgs.msg import LaserScan


class SeguridadLidar:

    def __init__(self):

        self.radio = 0.39
        self.tiempo_maximo = 0.5
        self.medicion = (None, None)

        self.suscriptor = rospy.Subscriber(
            "/scan",
            LaserScan,
            self.recibir_scan,
            queue_size=1
        )

    def recibir_scan(self, scan):

        distancias = []

        for distancia in scan.ranges:

            if math.isnan(distancia):
                continue

            if math.isinf(distancia):
                continue

            if distancia <= 0:
                continue

            if distancia > scan.range_max:
                continue

            distancias.append(distancia)

        if distancias:
            minima = min(distancias)
        else:
            minima = None

        self.medicion = (time.time(), minima)

    def consultar(self):

        tiempo, distancia = self.medicion

        if tiempo is None:
            return "SIN DATOS", None

        antiguedad = time.time() - tiempo

        if antiguedad > self.tiempo_maximo or antiguedad < 0:
            return "DESCONECTADO", None

        if distancia is None:
            return "SIN DATOS", None

        if distancia <= self.radio:
            return "BLOQUEADO", distancia

        return "DESPEJADO", distancia


if __name__ == "__main__":

    rospy.init_node(
        "york_seguridad_lidar",
        anonymous=True
    )

    seguridad = SeguridadLidar()

    print("--------------------------------")
    print("YORK - SEGURIDAD LIDAR")
    print("Radio de seguridad: 39 cm")
    print("Motores desactivados")
    print("--------------------------------")

    while not rospy.is_shutdown():

        estado, distancia = seguridad.consultar()

        print("ESTADO: " + estado)

        if distancia is not None:
            print("Distancia minima: {:.2f} m".format(distancia))

        if estado == "BLOQUEADO":
            print("OBSTACULO DENTRO DEL RADIO")

        elif estado == "DESPEJADO":
            print("SIN OBSTACULOS CERCANOS DETECTADOS")

        else:
            print("SEGURIDAD NO DISPONIBLE")

        print("--------------------------------")

        time.sleep(0.5)
