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

while not rospy.is_shutdown():

    estado, distancia = seguridad.consultar()

    if distancia is None:

        valor = "None"

    else:

        valor = "{:.3f}".format(distancia)

    print(
        "LIDAR|{}|{}".format(
            estado,
            valor
        )
    )

    time.sleep(0.1)
