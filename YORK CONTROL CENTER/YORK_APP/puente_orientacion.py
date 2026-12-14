# -*- coding: utf-8 -*-

import rospy
import math

from geometry_msgs.msg import PoseStamped
from tf.transformations import euler_from_quaternion


def recibir(datos):

    q = datos.pose.orientation

    roll, pitch, yaw = euler_from_quaternion(
        [q.x, q.y, q.z, q.w]
    )

    angulo = math.degrees(yaw)

    antiguedad = (
        rospy.Time.now() - datos.header.stamp
    ).to_sec()

    print("ANGULO|%.4f|%.4f" % (angulo, antiguedad))


rospy.init_node("puente_orientacion_york")

rospy.Subscriber(
    "/slam_out_pose",
    PoseStamped,
    recibir,
    queue_size=1
)

rospy.spin()
