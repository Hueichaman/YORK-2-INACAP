# -*- coding: utf-8 -*-

import rospy
import math
from sensor_msgs.msg import LaserScan

def analizar(scan):

    sectores = {}

    for i, d in enumerate(scan.ranges):

        if math.isnan(d) or math.isinf(d):
            continue

        if not scan.range_min <= d <= scan.range_max:
            continue

        angulo = math.degrees(
            scan.angle_min + i * scan.angle_increment
        ) % 360

        sector = int(angulo / 10) * 10

        if d < 0.39:

            if sector not in sectores:
                sectores[sector] = d
            else:
                sectores[sector] = min(sectores[sector], d)

    print("------------------------------")

    if not sectores:
        print("ZONA DESPEJADA")

    for sector in sorted(sectores):

        print("%d a %d grados: %.1f cm" %
              (sector, sector + 10,
               sectores[sector] * 100))

    rospy.sleep(1)

rospy.init_node("diagnostico_sectores")

rospy.Subscriber(
    "/scan",
    LaserScan,
    analizar,
    queue_size=1
)

rospy.spin()
