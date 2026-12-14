# -*- coding: utf-8 -*-

import rospy
import math

from geometry_msgs.msg import PoseStamped
from tf.transformations import euler_from_quaternion

angulo_anterior = None
giro_acumulado = 0.0


def recibir(datos):

    global angulo_anterior
    global giro_acumulado

    q = datos.pose.orientation

    roll, pitch, yaw = euler_from_quaternion(
        [q.x, q.y, q.z, q.w]
    )

    angulo = math.degrees(yaw)

    if angulo_anterior is not None:

        diferencia = (
            angulo - angulo_anterior + 180
        ) % 360 - 180

        giro_acumulado += diferencia

    angulo_anterior = angulo

    print(
        "Orientacion: %7.2f | Giro acumulado: %7.2f grados"
        % (angulo, giro_acumulado)
    )


rospy.init_node("orientacion_york")

rospy.Subscriber(
    "/slam_out_pose",
    PoseStamped,
    recibir,
    queue_size=1
)

rospy.spin()
