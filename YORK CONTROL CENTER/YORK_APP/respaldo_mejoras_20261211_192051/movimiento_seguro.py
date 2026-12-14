# -*- coding: utf-8 -*-

import time
import math
import threading


class MovimientoSeguro:

    def __init__(self, lidar):

        self.lidar = lidar

        self.velocidad = 15
        self.radio = 0.39
        self.duracion = 0.2
        self.intervalo = 0.05

        self.autorizado = False
        self.moviendo = False

        self.estado = "DETENIDO"

        self.cancelacion = threading.Event()

    def comprobar_seguridad(self):

        estado, distancia = self.lidar.consultar()

        if estado != "DESPEJADO":
            return False, estado

        if distancia is None:
            return False, "SIN DATOS"

        if not math.isfinite(distancia):
            return False, "DISTANCIA INVALIDA"

        if distancia <= self.radio:
            return False, "OBSTACULO"

        return True, "DESPEJADO"

    def autorizar(self):

        if self.moviendo:
            return False

        correcto, motivo = self.comprobar_seguridad()

        self.autorizado = correcto
        self.estado = motivo

        return correcto

    def detener(self):

        self.cancelacion.set()

        self.autorizado = False
        self.moviendo = False
        self.estado = "DETENIDO"

    def calcular_motores(self, accion):

        v = self.velocidad

        movimientos = {

            "AVANZAR": (v, v, v, v),

            "RETROCEDER": (-v, -v, -v, -v),

            "DERECHA": (v, -v, -v, v),

            "IZQUIERDA": (-v, v, v, -v)

        }

        return movimientos.get(accion)

    def ejecutar(self, accion):

        if self.moviendo:
            return "MOVIMIENTO EN CURSO"

        if not self.autorizado:
            return "MOVIMIENTO NO AUTORIZADO"

        motores = self.calcular_motores(accion)

        if motores is None:
            self.detener()
            return "ORDEN INVALIDA"

        correcto, motivo = self.comprobar_seguridad()

        if not correcto:

            self.detener()

            return "BLOQUEADO: " + motivo

        self.cancelacion.clear()
        self.moviendo = True
        self.estado = accion

        print("SIMULACION:", accion)
        print("PWM:", motores)

        inicio = time.monotonic()

        try:

            while time.monotonic() - inicio < self.duracion:

                if self.cancelacion.is_set():
                    return "MOVIMIENTO CANCELADO"

                correcto, motivo = (
                    self.comprobar_seguridad()
                )

                if not correcto:

                    return "BLOQUEADO: " + motivo

                time.sleep(self.intervalo)

            return "MOVIMIENTO SIMULADO CORRECTAMENTE"

        finally:

            self.detener()
            print("STOP SIMULADO")
