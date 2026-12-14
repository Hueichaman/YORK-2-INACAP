# -*- coding: utf-8 -*-

import rospy
import math
import time

from sensor_msgs.msg import LaserScan


def medir_sector(scan, centro, amplitud):
    paso = abs(math.degrees(scan.angle_increment))

    if not 0 < paso <= 2:
        return None

    grupos = [[] for _ in range(int(amplitud * 2 / 10))]

    for i, d in enumerate(scan.ranges):
        if math.isnan(d) or math.isinf(d):
            continue

        if not scan.range_min <= d <= scan.range_max:
            continue

        a = math.degrees(
            scan.angle_min + i * scan.angle_increment
        )

        error = (a - centro + 180) % 360 - 180

        if -amplitud <= error < amplitud:
            indice = int((error + amplitud) / 10)
            grupos[indice].append(d)

    minimo = max(3, int(math.ceil(7.0 / paso)))

    if any(len(g) < minimo for g in grupos):
        return None

    return min(min(g) for g in grupos)


class SeguridadLidar:

    def __init__(self):

        self.radio = 0.39
        self.tiempo_maximo = 0.5
        self.medicion = (None, None, None, None, None, None)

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
        frente = medir_sector(scan, 0, 10)
        atras = medir_sector(scan, 180, 90)
        self.medicion = (
            time.time(), minima, angulo,
            edad_scan, frente, atras
        )

    def detalle(self, medicion=None):
        medicion = self.medicion if medicion is None else medicion
        tiempo, distancia, angulo, edad_scan = medicion[:4]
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
