# -*- coding: utf-8 -*-

import rospy
import numpy as np
import math
import time
import json
import base64
import zlib

from nav_msgs.msg import OccupancyGrid
from geometry_msgs.msg import PoseStamped

mapa = None
pose = None
ultima_pose = 0

def recibir_mapa(msg):
    global mapa
    mapa = msg

def recibir_pose(msg):
    global pose, ultima_pose
    pose = msg
    ultima_pose = time.time()

def yaw(q):
    return math.atan2(
        2*(q.w*q.z+q.x*q.y),
        1-2*(q.y*q.y+q.z*q.z)
    )

rospy.init_node(
    "york_mapa_pasivo",
    anonymous=True
)

rospy.Subscriber(
    "/map",
    OccupancyGrid,
    recibir_mapa,
    queue_size=1
)

rospy.Subscriber(
    "/slam_out_pose",
    PoseStamped,
    recibir_pose,
    queue_size=1
)

while not rospy.is_shutdown():

    time.sleep(1.5)

    m = mapa
    p = pose

    if m is None or p is None:
        continue

    if time.time()-ultima_pose > 1.0:
        continue

    if (
        m.header.frame_id.lstrip("/") !=
        p.header.frame_id.lstrip("/")
    ):
        continue

    w = m.info.width
    h = m.info.height
    res = m.info.resolution

    if res <= 0:
        continue

    datos = np.asarray(
        m.data, dtype=np.int8
    ).reshape(h, w)

    ys, xs = np.where(datos >= 0)

    if len(xs) == 0:
        continue

    x0 = max(0, int(xs.min())-8)
    x1 = min(w, int(xs.max())+9)
    y0 = max(0, int(ys.min())-8)
    y1 = min(h, int(ys.max())+9)

    zona = datos[y0:y1, x0:x1]

    imagen = np.zeros(
        zona.shape,
        dtype=np.uint8
    )

    imagen[(zona >= 0) & (zona < 50)] = 1
    imagen[zona >= 50] = 2

    origen = m.info.origin
    a = yaw(origen.orientation)

    dx = p.pose.position.x-origen.position.x
    dy = p.pose.position.y-origen.position.y

    rx = (
        dx*math.cos(a)+dy*math.sin(a)
    )/res-x0

    ry = (
        -dx*math.sin(a)+dy*math.cos(a)
    )/res-y0

    print(json.dumps({
        "w": x1-x0,
        "h": y1-y0,
        "res": res,
        "robot": [
            rx,
            ry,
            yaw(p.pose.orientation)-a
        ],
        "imagen": base64.b64encode(
            zlib.compress(imagen.tostring())
        ).decode("ascii")
    }))
