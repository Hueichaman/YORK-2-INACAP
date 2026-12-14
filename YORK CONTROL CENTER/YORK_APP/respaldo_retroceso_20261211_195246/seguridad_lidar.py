# -*- coding: utf-8 -*-

import rospy
import math
import time

from sensor_msgs.msg import LaserScan


class SeguridadLidar:

    def __init__(self):

        self.radio = 0.39
        self.tiempo_maximo = 0.5
        self.medicion = (None, None, None, None)

        self.suscriptor = rospy.Subscriber(
            "/scan",
            LaserScan,
            self.recibir_scan,
            queue_size=1
        )

    def recibir_scan(self, scan):

        minima = None
        angulo = None
        for indice, distancia in enumerate(scan.ranges):
            if math.isnan(distancia) or math.isinf(distancia):
                continue
            if distancia <= 0 or distancia > scan.range_max:
                continue
            if minima is None or distancia < minima:
                minima = distancia
                angulo = math.degrees(scan.angle_min + indice * scan.angle_increment)
        sello = scan.header.stamp
        edad_scan = (rospy.Time.now() - sello).to_sec() if not sello.is_zero() else None
        self.medicion = (time.time(), minima, angulo, edad_scan)

    def detalle(self):
        tiempo, distancia, angulo, edad_scan = self.medicion
        if tiempo is None:
            return "SIN DATOS", None, None, None, None
        edad = time.time() - tiempo
        edad_scan = edad_scan + edad if edad_scan is not None else None
        if edad > self.tiempo_maximo or edad < 0:
            return "DESCONECTADO", None, None, edad_scan, edad
        if edad_scan is None or not 0 <= edad_scan <= self.tiempo_maximo:
            return "SIN DATOS", None, None, edad_scan, edad
        if distancia is None:
            return "SIN DATOS", None, None, edad_scan, edad
        estado = "BLOQUEADO" if distancia <= self.radio else "DESPEJADO"
        return estado, distancia, angulo, edad_scan, edad

    def consultar(self):
        return self.detalle()[:2]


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
