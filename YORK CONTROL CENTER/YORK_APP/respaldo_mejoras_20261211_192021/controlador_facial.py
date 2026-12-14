# -*- coding: utf-8 -*-

import os
import cv2
import numpy as np

from detector_facial import DetectorFacial
from usuarios_york import archivos_foto


class ControladorFacial:

    def __init__(self):

        self.umbral = 75
        self.detector = DetectorFacial()
        self.modelo = None
        self.nombres = {}

        self.ruta = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "personas"
        )

    def preparar(self, imagen):

        imagen = cv2.resize(imagen, (150, 150))
        return cv2.equalizeHist(imagen)

    def entrenar(self, parada=None):

        face = getattr(cv2, "face", None)

        if face is None:
            raise RuntimeError("OpenCV sin modulo facial")

        if hasattr(face, "LBPHFaceRecognizer_create"):

            modelo = face.LBPHFaceRecognizer_create()

        elif hasattr(face, "createLBPHFaceRecognizer"):

            modelo = face.createLBPHFaceRecognizer()

        else:
            raise RuntimeError("LBPH no disponible")

        rostros = []
        etiquetas = []

        if not os.path.isdir(self.ruta):
            return 0

        for identificador, persona in enumerate(
            sorted(os.listdir(self.ruta))
        ):

            carpeta = os.path.join(self.ruta, persona)

            if not os.path.isdir(carpeta):
                continue

            self.nombres[identificador] = persona

            for archivo in archivos_foto(carpeta):

                if parada is not None and parada.is_set():
                    return 0

                foto = cv2.imread(
                    os.path.join(carpeta, archivo)
                )

                if foto is None:
                    continue

                caras = self.detector.detectar(foto)

                if len(caras) != 1:
                    continue

                x, y, w, h = caras[0]

                if w < 60 or h < 60:
                    continue

                gris = cv2.cvtColor(
                    foto, cv2.COLOR_BGR2GRAY
                )

                rostro = gris[y:y+h, x:x+w]

                if rostro.size == 0:
                    continue

                rostros.append(self.preparar(rostro))
                etiquetas.append(identificador)

        if not rostros:
            return 0

        modelo.train(
            rostros,
            np.array(etiquetas, dtype=np.int32)
        )

        self.modelo = modelo

        print("Fotografias entrenadas:", len(rostros))

        return len(set(etiquetas))

    def reconocer(self, frame):

        caras = self.detector.detectar(frame)

        gris = cv2.cvtColor(
            frame, cv2.COLOR_BGR2GRAY
        )

        resultados = []

        for x, y, w, h in caras:

            if w < 60 or h < 60:
                continue

            rostro = gris[y:y+h, x:x+w]

            if rostro.size == 0:
                continue

            nombre = "Desconocido"
            distancia = None

            if self.modelo is not None:

                identificador, distancia = self.modelo.predict(
                    self.preparar(rostro)
                )

                if (
                    distancia < self.umbral
                    and identificador in self.nombres
                ):

                    nombre = self.nombres[identificador]

            resultados.append(
                (x, y, w, h, nombre, distancia)
            )

        return resultados

