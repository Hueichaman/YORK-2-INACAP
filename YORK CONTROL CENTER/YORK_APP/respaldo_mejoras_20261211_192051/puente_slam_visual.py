# -*- coding: utf-8 -*-

import rospy
import subprocess
import numpy as np
import json
import math
import time
import base64
import zlib
import os

from sensor_msgs.msg import LaserScan
from nav_msgs.msg import OccupancyGrid
from geometry_msgs.msg import PoseStamped

mapa = None
pose = None
fecha_pose = 0
fecha_scan = 0

rospy.init_node("york_visual", anonymous=True)

def recibir_mapa(msg):
    global mapa
    mapa = msg

def recibir_pose(msg):
    global pose, fecha_pose
    pose = msg
    fecha_pose = time.time()

def recibir_scan(msg):
    global fecha_scan

    ahora = time.time()

    if ahora-fecha_scan >= 0.20:
        fecha_scan = ahora
        salida.publish(msg)

# Esperar el LiDAR existente.
# No iniciar otro controlador LD06.

rospy.wait_for_message("/scan", LaserScan)

salida = rospy.Publisher(
    "/york_visual/scan",
    LaserScan,
    queue_size=1
)

rospy.Subscriber(
    "/scan",
    LaserScan,
    recibir_scan,
    queue_size=1
)

rospy.Subscriber(
    "/york_visual/map",
    OccupancyGrid,
    recibir_mapa,
    queue_size=1
)

rospy.Subscriber(
    "/york_visual/slam_out_pose",
    PoseStamped,
    recibir_pose,
    queue_size=1
)

# Hector independiente del controlador de YORK

nulo = open(os.devnull, "w")

hector = subprocess.Popen([
    "rosrun", "hector_mapping", "hector_mapping",
    "__name:=hector_visual",
    "__ns:=/york_visual",
    "_base_frame:=base_laser",
    "_map_frame:=york_visual_map",
    "_odom_frame:=base_laser",
    "_scan_topic:=/york_visual/scan",
    "_use_tf_scan_transformation:=false",
    "_pub_map_odom_transform:=false",
    "_pub_map_scanmatch_transform:=false",
    "_map_resolution:=0.03",
    "_map_size:=512",
    "_map_pub_period:=1.0",
    "/tf:=/york_visual/tf",
    "/tf_static:=/york_visual/tf_static"
], stdout=nulo, stderr=nulo)

def cerrar():
    if hector.poll() is None:
        hector.terminate()

rospy.on_shutdown(cerrar)

def yaw(q):
    return math.atan2(
        2*(q.w*q.z+q.x*q.y),
        1-2*(q.y*q.y+q.z*q.z)
    )

try:

    while not rospy.is_shutdown():

        time.sleep(0.8)

        if hector.poll() is not None:
            break

        m = mapa

        if m is None or time.time()-fecha_scan > 2:
            continue

        w = m.info.width
        h = m.info.height
        res = m.info.resolution

        datos = np.asarray(
            m.data, dtype=np.int16
        ).reshape(h, w)

        ys, xs = np.where(datos >= 0)

        if len(xs) == 0:
            continue

        origen = m.info.origin
        angulo = yaw(origen.orientation)

        robot = None

        if pose is not None and time.time()-fecha_pose < 2:

            p = pose.pose.position

            dx = p.x-origen.position.x
            dy = p.y-origen.position.y

            rx = (
                dx*math.cos(angulo)
                + dy*math.sin(angulo)
            ) / res

            ry = (
                -dx*math.sin(angulo)
                + dy*math.cos(angulo)
            ) / res

            robot = [
                rx, ry,
                yaw(pose.pose.orientation)-angulo
            ]

        x0 = int(xs.min())
        x1 = int(xs.max())+1
        y0 = int(ys.min())
        y1 = int(ys.max())+1

        if robot is not None:
            x0 = min(x0, int(robot[0]))
            x1 = max(x1, int(robot[0])+1)
            y0 = min(y0, int(robot[1]))
            y1 = max(y1, int(robot[1])+1)

        x0 = max(0, x0-12)
        y0 = max(0, y0-12)
        x1 = min(w, x1+12)
        y1 = min(h, y1+12)

        zona = datos[y0:y1, x0:x1]

        imagen = np.zeros(
            zona.shape, dtype=np.uint8
        )

        # 0 = desconocido
        # 1 = espacio libre
        # 2 = ocupado

        imagen[(zona >= 0) & (zona < 50)] = 1
        imagen[zona >= 50] = 2

        if robot is not None:
            robot[0] -= x0
            robot[1] -= y0

        print(json.dumps({
            "w": x1-x0,
            "h": y1-y0,
            "res": res,
            "robot": robot,
            "imagen": base64.b64encode(
                zlib.compress(imagen.tostring())
            )
        }))

finally:
    cerrar()
