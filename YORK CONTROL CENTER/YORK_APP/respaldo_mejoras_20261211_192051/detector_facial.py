import cv2
import numpy as np
import jetson_inference
import jetson_utils


class DetectorFacial:

    def __init__(self):

        self.red = jetson_inference.detectNet(
            "facedetect",
            threshold=0.5
        )

    def detectar(self, frame, gpu=None):

        if gpu is None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb = np.ascontiguousarray(rgb)
            gpu = jetson_utils.cudaFromNumpy(rgb)

        detecciones = self.red.Detect(
            gpu, overlay="none"
        )

        cajas = []
        confianzas = []

        alto, ancho = frame.shape[:2]

        for rostro in detecciones:

            x1 = max(0, int(rostro.Left))
            y1 = max(0, int(rostro.Top))

            x2 = min(ancho, int(rostro.Right))
            y2 = min(alto, int(rostro.Bottom))

            w = x2 - x1
            h = y2 - y1

            if w > 0 and h > 0:

                cajas.append([x1, y1, w, h])
                confianzas.append(
                    float(rostro.Confidence)
                )

        # Eliminar detecciones duplicadas
        resultados = []

        if cajas:

            indices = cv2.dnn.NMSBoxes(
                cajas, confianzas, 0.5, 0.4
            ) if hasattr(cv2, "dnn") else None

            if indices is None:

                # Filtro alternativo para OpenCV 3.2
                orden = sorted(
                    range(len(cajas)),
                    key=lambda i: confianzas[i],
                    reverse=True
                )

                while orden:

                    i = orden.pop(0)
                    resultados.append(cajas[i])

                    x, y, w, h = cajas[i]

                    restantes = []

                    for j in orden:

                        a, b, c, d = cajas[j]

                        iw = max(
                            0, min(x+w, a+c)-max(x, a)
                        )

                        ih = max(
                            0, min(y+h, b+d)-max(y, b)
                        )

                        inter = iw * ih
                        union = w*h + c*d - inter

                        if inter / union < 0.4:
                            restantes.append(j)

                    orden = restantes

            else:

                for i in np.array(indices).flatten():
                    resultados.append(cajas[i])

        return resultados
