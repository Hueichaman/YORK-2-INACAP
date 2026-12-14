# -*- coding: utf-8 -*-

import math

RADIO_SEGURIDAD = 0.39
ZONA_MUERTA = 0.17

LARGO = 0.38
ANCHO = 0.28
MARGEN = 0.01

# Orientacion frontal provisional del LiDAR.
ANGULO_FRONTAL = 0.0


def posible_reflexion_propia(distancia, angulo):

    if math.isnan(distancia) or math.isinf(distancia):
        return False

    if not 0 < distancia <= ZONA_MUERTA:
        return False

    angulo -= math.radians(ANGULO_FRONTAL)

    x = distancia * math.cos(angulo)
    y = distancia * math.sin(angulo)

    return (
        abs(x) < LARGO / 2 - MARGEN
        and abs(y) < ANCHO / 2 - MARGEN
    )


if __name__ == "__main__":

    import rospy
    from sensor_msgs.msg import LaserScan

    def revisar(scan):

        propios = []
        externos = []

        for i, d in enumerate(scan.ranges):

            if math.isnan(d) or math.isinf(d):
                continue

            if not 0 < d <= RADIO_SEGURIDAD:
                continue

            a = scan.angle_min + i * scan.angle_increment

            if posible_reflexion_propia(d, a):
                propios.append(d)
            else:
                externos.append(d)

        if propios or externos:
            print(
                "POSIBLES REFLEXIONES: %d | "
                "OTROS OBSTACULOS: %d"
                % (len(propios), len(externos))
            )

    rospy.init_node("york_filtro_geometrico", anonymous=True)

    rospy.Subscriber(
        "/scan", LaserScan, revisar, queue_size=1
    )

    print("FILTRO GEOMETRICO EN DIAGNOSTICO")
    print("RADIO DE SEGURIDAD: 39 CM")

    rospy.spin()
