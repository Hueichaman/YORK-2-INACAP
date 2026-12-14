# -*- coding: utf-8 -*-

from evasion_york import EvasionYork

evasion = EvasionYork()

pruebas = [
    ("ENTORNO DESPEJADO", [0.70, 0.80, 0.65, 0.90]),
    ("OBSTACULO DELANTE", [0.30, 0.80, 0.65, 0.90]),
    ("OBSTACULO DETRAS", [0.70, 0.30, 0.65, 0.90]),
    ("OBSTACULO IZQUIERDA", [0.70, 0.80, 0.30, 0.90]),
    ("OBSTACULO DERECHA", [0.70, 0.80, 0.65, 0.30]),
    ("ROBOT RODEADO", [0.30, 0.30, 0.30, 0.30]),
    ("OBSTACULO CRITICO", [0.08, 0.80, 0.65, 0.90]),
    ("LIDAR SIN DATOS", [None, 0.80, 0.65, 0.90]),
    ("ESCAPE BLOQUEADO", [0.30, 0.45, 0.65, 0.90])
]

nombres = [
    "DELANTE",
    "DETRAS",
    "IZQUIERDA",
    "DERECHA"
]

for nombre, valores in pruebas:

    sectores = dict(zip(nombres, valores))

    direccion, motivo = evasion.decidir(sectores)

    print("--------------------------------")
    print("PRUEBA:", nombre)
    print("DECISION:", direccion)
    print("MOTIVO:", motivo)

print("--------------------------------")
print("PRUEBAS FINALIZADAS")
print("MOTORES DESACTIVADOS")
