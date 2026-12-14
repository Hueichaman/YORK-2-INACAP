# -*- coding: utf-8 -*-


class ControladorVelocidad:

    def __init__(self):

        self.inicial = 15.0
        self.velocidad = self.inicial

        self.minima = 0.0
        self.maxima = 25.0

        self.incremento = 0.10

    # Aumentar velocidad un 10%
    def aumentar(self):

        self.velocidad *= 1 + self.incremento

        self.velocidad = min(
            self.velocidad,
            self.maxima
        )

        return self.consultar()

    # Disminuir velocidad un 10%
    def disminuir(self):

        self.velocidad *= 1 - self.incremento

        self.velocidad = max(
            self.velocidad,
            self.minima
        )

        return self.consultar()

    # Recuperar velocidad inicial
    def normal(self):

        self.velocidad = self.inicial

        return self.consultar()

    # Consultar velocidad configurada
    def consultar(self):

        return round(self.velocidad, 2)

    # Convertir a PWM entero para la ESP32
    def obtener_pwm(self):

        return int(round(self.velocidad))
