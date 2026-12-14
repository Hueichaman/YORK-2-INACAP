# -*- coding: utf-8 -*-

import os
import sys
import cv2
import time
import threading

salir = threading.Event()
ultima = [time.monotonic()]
ruta = os.environ["YORK_MONITOR"]


def control():

    for linea in sys.stdin:
        if linea.strip() == "SALIR":
            break

    salir.set()


def vigilancia():

    while not salir.wait(0.05):

        if time.monotonic()-ultima[0] > 0.5:

            print("ERROR CAMARA: IMAGEN VENCIDA",flush=True)
            os._exit(2)


def main():

    cap = cv2.VideoCapture(0)

    try:

        cap.set(3,640)
        cap.set(4,480)
        cap.set(5,15)

        if not cap.isOpened():
            raise RuntimeError("CAMARA NO DISPONIBLE")

        threading.Thread(
            target=control,daemon=True
        ).start()

        listo = False

        while not salir.is_set():

            inicio = time.monotonic()

            ok,frame = cap.read()

            if not ok or frame is None:
                raise RuntimeError("CAPTURA FALLIDA")

            frame = cv2.resize(frame,(640,480))

            ok,jpg = cv2.imencode(
                ".jpg",frame,
                [int(cv2.IMWRITE_JPEG_QUALITY),65]
            )

            if not ok:
                raise RuntimeError("JPEG FALLIDO")

            with open(ruta+".tmp","wb") as f:
                f.write(jpg.tobytes())

            os.replace(ruta+".tmp",ruta)

            ultima[0] = time.monotonic()

            if not listo:

                listo = True

                threading.Thread(
                    target=vigilancia,daemon=True
                ).start()

                print("CAMARA LIGERA LISTA",flush=True)

            salir.wait(
                max(0,0.10-(time.monotonic()-inicio))
            )

    finally:

        salir.set()
        cap.release()


if __name__ == "__main__":
    main()
