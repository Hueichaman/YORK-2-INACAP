# -*- coding: utf-8 -*-
from __future__ import print_function

import os
import sys
import time
import numpy as np


def convertir(datos, ancho, alto):

    if min(ancho, alto) <= 0:
        raise ValueError("MAPA VACIO")

    if ancho * alto > 4194304:
        raise ValueError("MAPA DEMASIADO GRANDE")

    matriz = np.asarray(
        datos, dtype=np.int8
    ).reshape(alto, ancho)

    filas = np.where(
        np.any(matriz >= 0, axis=1)
    )[0]

    columnas = np.where(
        np.any(matriz >= 0, axis=0)
    )[0]

    if filas.size and columnas.size:

        matriz = matriz[
            max(0, filas[0]-10):filas[-1]+11,
            max(0, columnas[0]-10):columnas[-1]+11
        ]

    paso = max(
        1, int(np.ceil(max(matriz.shape)/320.0))
    )

    matriz = matriz[::-paso, ::paso]

    imagen = np.full(
        matriz.shape, 128, dtype=np.uint8
    )

    imagen[matriz == 0] = 235
    imagen[matriz > 0] = 20

    return imagen


def guardar(imagen, destino):

    temporal = destino + ".tmp"

    with open(temporal, "wb") as f:

        f.write(
            ("P5\\n{} {}\\n255\\n".format(
                imagen.shape[1],
                imagen.shape[0]
            )).encode("ascii")
        )

        f.write(imagen.tostring())

    os.rename(temporal, destino)


if __name__ == "__main__":

    import rospy
    from nav_msgs.msg import OccupancyGrid

    if sys.argv[1] == "--prueba":

        imagen = convertir(
            [-1, 0, 100, 0], 2, 2
        )

        assert imagen.shape == (2, 2)
        assert imagen[0, 0] == 20
        assert imagen[1, 0] == 128
        assert imagen[1, 1] == 235

        print("PRUEBA MAPA ROS: OK")
        sys.exit(0)

    destino = sys.argv[1]
    ultima = [0.0]

    def recibir(mensaje):

        ahora = time.time()

        if ahora - ultima[0] < 1.0:
            return

        ultima[0] = ahora

        try:

            imagen = convertir(
                mensaje.data,
                mensaje.info.width,
                mensaje.info.height
            )

            guardar(imagen, destino)

        except Exception as error:

            rospy.logwarn_throttle(
                5, str(error)
            )

    rospy.init_node(
        "york_panel_mapa",
        anonymous=True
    )

    suscriptor = rospy.Subscriber(
        "/map",
        OccupancyGrid,
        recibir,
        queue_size=1,
        buff_size=8388608
    )

    rospy.spin()
