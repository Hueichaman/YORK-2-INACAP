# -*- coding: utf-8 -*-

import rospy
import time

from seguridad_lidar import SeguridadLidar


rospy.init_node(
    "york_puente_lidar",
    anonymous=True
)

seguridad = SeguridadLidar()

# Mantener radio original de seguridad
seguridad.radio = 0.39

def numero(valor, precision):
    return ("{:.%df}" % precision).format(valor) if valor is not None else "None"


while not rospy.is_shutdown():
    medicion = seguridad.medicion
    estado, distancia, angulo, edad_scan, edad_recepcion = seguridad.detalle(medicion)
    frente, atras = medicion[4:]
    print("LIDAR|{}|{}|{}|{}|{}|{}|{}".format(
        estado, numero(distancia, 3), numero(angulo, 2),
        numero(edad_scan, 4), numero(edad_recepcion, 4),
        numero(frente, 3), numero(atras, 3)
    ))
    time.sleep(0.05)
