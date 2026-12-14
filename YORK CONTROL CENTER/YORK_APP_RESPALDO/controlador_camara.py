# -*- coding: utf-8 -*-

import cv2
import numpy as np
import jetson_inference
import jetson_utils

import threading
import queue

from controlador_facial import ControladorFacial


class ControladorCamara:

    def __init__(self):

        self.hilo = None
        self.parada = threading.Event()
        self.imagenes = queue.Queue(maxsize=1)

        self.estado = "EN ESPERA"
        self.reconocidos = []

    def iniciar(self):

        if self.hilo is not None and self.hilo.is_alive():
            return False

        self.parada.clear()
        self.estado = "INICIANDO"

        self.hilo = threading.Thread(
            target=self.procesar,
            daemon=True
        )

        self.hilo.start()

        return True

    def procesar(self):

        camara = None

        try:

            # Cargar deteccion de personas

            self.estado = "CARGANDO SSD-MOBILENET"

            red = jetson_inference.detectNet(
                "ssd-mobilenet-v2",
                threshold=0.5
            )

            if self.parada.is_set():
                return

            # Cargar reconocimiento facial

            facial = None

            try:

                self.estado = "CARGANDO FACEDETECT"

                facial = ControladorFacial()

                self.estado = "ENTRENANDO ROSTROS"

                cantidad = facial.entrenar(self.parada)

                print("Personas entrenadas:", cantidad)

            except Exception as error:

                print("Error facial:", error)
                facial = None

            if self.parada.is_set():
                return

            # Abrir una sola camara

            self.estado = "ABRIENDO CAMARA"

            camara = cv2.VideoCapture(0)

            camara.set(3, 640)
            camara.set(4, 480)
            camara.set(5, 15)

            if not camara.isOpened():
                raise RuntimeError("Camara no disponible")

            self.estado = "ACTIVA"

            while not self.parada.is_set():

                correcto, frame = camara.read()

                if not correcto:
                    raise RuntimeError("Error de imagen")

                frame = cv2.resize(frame, (640, 480))

                rgb = cv2.cvtColor(
                    frame, cv2.COLOR_BGR2RGB
                )

                rgb = np.ascontiguousarray(rgb)

                gpu = jetson_utils.cudaFromNumpy(rgb)

                detecciones = red.Detect(
                    gpu,
                    overlay="none"
                )

                contador = 0
                personas = []

                # Detectar cuerpos

                for deteccion in detecciones:

                    clase = red.GetClassDesc(
                        deteccion.ClassID
                    )

                    if clase.lower() != "person":
                        continue

                    contador += 1

                    x1 = max(0, int(deteccion.Left))
                    y1 = max(0, int(deteccion.Top))

                    x2 = min(639, int(deteccion.Right))
                    y2 = min(479, int(deteccion.Bottom))

                    personas.append((x1, y1, x2, y2))

                # Reconocer rostros sobre imagen original

                caras = []

                if facial is not None:
                    caras = facial.reconocer(frame)

                if self.parada.is_set():
                    break

                # Dibujar cuerpos

                for x1, y1, x2, y2 in personas:

                    cv2.rectangle(
                        frame,
                        (x1, y1),
                        (x2, y2),
                        (0, 255, 255),
                        2
                    )

                    cv2.putText(
                        frame,
                        "Persona",
                        (x1, max(20, y1-10)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (0, 255, 255),
                        2
                    )

                # Dibujar rostros

                reconocidos = []

                for x, y, w, h, nombre, distancia in caras:

                    if nombre == "Desconocido":

                        color = (0, 0, 255)

                    else:

                        color = (0, 255, 0)
                        reconocidos.append(nombre)

                    cv2.rectangle(
                        frame,
                        (x, y),
                        (x+w, y+h),
                        color,
                        2
                    )

                    texto = nombre

                    if distancia is not None:

                        texto += " - {:.1f}".format(
                            distancia
                        )

                    cv2.putText(
                        frame,
                        texto,
                        (x, max(20, y-10)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        color,
                        2
                    )

                self.reconocidos = reconocidos

                # Preparar imagen para interfaz

                frame = cv2.resize(frame, (480, 360))

                imagen = cv2.cvtColor(
                    frame, cv2.COLOR_BGR2RGB
                )

                # Eliminar imagen anterior

                try:
                    self.imagenes.get_nowait()
                except queue.Empty:
                    pass

                self.imagenes.put_nowait(
                    (imagen.copy(), contador)
                )

                self.parada.wait(0.20)

        except Exception as error:

            self.estado = "ERROR: " + str(error)
            print(self.estado)

        finally:

            if camara is not None:
                camara.release()

            self.reconocidos = []

            if self.parada.is_set():
                self.estado = "EN ESPERA"

    def consultar(self):

        try:
            return self.imagenes.get_nowait()
        except queue.Empty:
            return None

    def detener(self):

        self.parada.set()
        self.reconocidos = []
        self.estado = "EN ESPERA"

        try:
            self.imagenes.get_nowait()
        except queue.Empty:
            pass

