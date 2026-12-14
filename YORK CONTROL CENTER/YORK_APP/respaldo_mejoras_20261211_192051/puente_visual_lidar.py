# -*- coding: utf-8 -*-

import rospy
import math
import json
import sys

from sensor_msgs.msg import LaserScan

ultimo = 0.0

def recibir(scan):

    global ultimo

    ahora = rospy.get_time()

    if ahora - ultimo < 0.30:
        return

    ultimo = ahora

    puntos = []

    for n, r in enumerate(scan.ranges):

        if math.isnan(r) or math.isinf(r):
            continue

        if not scan.range_min <= r <= scan.range_max:
            continue

        if r > 3.0:
            continue

        a = scan.angle_min + n * scan.angle_increment

        puntos.append([
            round(r * math.cos(a), 3),
            round(r * math.sin(a), 3)
        ])

    sys.stdout.write(json.dumps(puntos) + "\n")
    sys.stdout.flush()

rospy.init_node("york_mapa_solo_visual", anonymous=True)

rospy.Subscriber(
    "/scan",
    LaserScan,
    recibir,
    queue_size=1
)

rospy.spin()
