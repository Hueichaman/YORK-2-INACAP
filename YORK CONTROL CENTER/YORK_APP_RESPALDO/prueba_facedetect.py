import cv2
import jetson_inference
import jetson_utils
import numpy as np

# Cargar modelo neuronal
red = jetson_inference.detectNet(
    "facedetect",
    threshold=0.5
)

# Abrir camara
camara = cv2.VideoCapture(0)

camara.set(3, 640)
camara.set(4, 480)

if not camara.isOpened():
    print("Error al abrir la camara")
    exit()

try:

    while True:

        correcto, frame = camara.read()

        if not correcto:
            break

        # Convertir imagen para la GPU
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb = np.ascontiguousarray(rgb)

        imagen_gpu = jetson_utils.cudaFromNumpy(rgb)

        # Detectar rostros
        detecciones = red.Detect(
            imagen_gpu,
            overlay="none"
        )

        # Dibujar recuadros
        for rostro in detecciones:

            x1 = int(rostro.Left)
            y1 = int(rostro.Top)
            x2 = int(rostro.Right)
            y2 = int(rostro.Bottom)

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            texto = "Rostro: {:.1f}%".format(
                rostro.Confidence * 100
            )

            cv2.putText(
                frame,
                texto,
                (x1, max(20, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

        cv2.imshow("YORK - FaceDetect V2", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:

    camara.release()
    cv2.destroyAllWindows()
