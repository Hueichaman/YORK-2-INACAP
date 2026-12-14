# -*- coding: utf-8 -*-

import time
import math


class MovimientoFisico:

    def __init__(self, esp32, lidar):

        self.esp32 = esp32
        self.lidar = lidar

        self.pwm = 20
        self.radio = 0.39
        self.duracion = 0.25

        self.autorizado = False

    def seguridad(self):

        estado, distancia = self.lidar.consultar()

        return (
            estado == "DESPEJADO"
            and distancia is not None
            and math.isfinite(distancia)
            and distancia > self.radio
        )

    def autorizar(self):

        self.autorizado = (
            self.esp32.conexion is not None
            and self.seguridad()
        )

        return self.autorizado

    def detener(self):

        self.autorizado = False

        respuesta = self.esp32.detener()

        print("STOP:", respuesta)

        if respuesta != "OK STOP":
            raise RuntimeError("PARADA NO CONFIRMADA")

    def ejecutar(self, accion):

        permiso = self.autorizado
        self.autorizado = False

        if not permiso:
            return "SIN AUTORIZACION"

        v = self.pwm

        movimientos = {
            "AVANZAR": (v, v, v, v),
            "RETROCEDER": (-v, -v, -v, -v),
            "DERECHA": (v, -v, -v, v),
            "IZQUIERDA": (-v, v, v, -v)
        }

        motores = movimientos.get(accion)

        try:

            if motores is None:
                return "ORDEN INVALIDA"

            if not self.seguridad():
                return "BLOQUEADO POR LIDAR"

            if self.esp32.detener() != "OK STOP":
                raise RuntimeError("ERROR STOP")

            if self.esp32.enviar("ARM") != "OK ARM":
                raise RuntimeError("ERROR ARM")

            if not self.seguridad():
                return "BLOQUEADO POR LIDAR"

            comando = "M,{},{},{},{}".format(*motores)

            inicio = time.monotonic()

            if self.esp32.enviar(comando) != "OK USB":
                raise RuntimeError("ERROR DE MOVIMIENTO")

            while time.monotonic() - inicio < self.duracion:

                if not self.seguridad():
                    return "OBSTACULO DETECTADO"

                time.sleep(0.025)

            return "MOVIMIENTO FINALIZADO"

        finally:

            self.detener()
