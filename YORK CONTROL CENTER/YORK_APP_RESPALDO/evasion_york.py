# -*- coding: utf-8 -*-

import math


class EvasionYork:

    def __init__(self):

        self.radio = 0.39
        self.obstaculo_activo = None
        self.separacion = 0.50
        self.espacio_minimo = 0.60
        self.distancia_critica = 0.25

        self.opuestos = {
            "DELANTE": "DETRAS",
            "DETRAS": "DELANTE",
            "IZQUIERDA": "DERECHA",
            "DERECHA": "IZQUIERDA"
        }

        self.alternativas = {
            "DELANTE": ["IZQUIERDA", "DERECHA"],
            "DETRAS": ["IZQUIERDA", "DERECHA"],
            "IZQUIERDA": ["DELANTE", "DETRAS"],
            "DERECHA": ["DELANTE", "DETRAS"]
        }

    def decidir(self, sectores):

        for nombre in self.opuestos:

            distancia = sectores.get(nombre)

            if distancia is None:
                return "STOP", "SIN DATOS"

            if not math.isfinite(distancia):
                return "STOP", "DATOS INVALIDOS"

            if distancia <= 0:
                return "STOP", "DATOS INVALIDOS"

            if distancia <= self.distancia_critica:
                return "STOP", "OBSTACULO CRITICO"

        bloqueados = [
            nombre
            for nombre in self.opuestos
            if sectores[nombre] <= self.radio
        ]

        if self.obstaculo_activo is not None:

            nombre = self.obstaculo_activo

            if sectores[nombre] >= self.separacion:

                self.obstaculo_activo = None

            elif nombre not in bloqueados:

                bloqueados.append(nombre)

        if not bloqueados:

            self.obstaculo_activo = None

            return "STOP", "ENTORNO DESPEJADO"

        if len(bloqueados) != 1:

            self.obstaculo_activo = None

            return "STOP", "MULTIPLES OBSTACULOS"

        obstaculo = bloqueados[0]

        self.obstaculo_activo = obstaculo

        escape = self.opuestos[obstaculo]

        otros = [
            nombre
            for nombre in self.opuestos
            if nombre != obstaculo
        ]

        if sectores[escape] >= self.espacio_minimo:

            if all(
                sectores[n] >= self.separacion
                for n in otros
            ):

                return escape, "ALEJARSE DE " + obstaculo

        candidatos = []

        for nombre in self.alternativas[obstaculo]:

            if sectores[nombre] >= self.espacio_minimo:

                candidatos.append(nombre)

        if candidatos:

            mejor = max(
                candidatos,
                key=lambda n: sectores[n]
            )

            return mejor, "ALTERNATIVA DE " + obstaculo

        return "STOP", "SIN ESCAPE DISPONIBLE"
