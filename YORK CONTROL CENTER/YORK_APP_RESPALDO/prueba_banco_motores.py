# -*- coding: utf-8 -*-

import time
from controlador_esp32 import ControladorESP32

esp32 = ControladorESP32()

PWM = 15
DURACION = 0.20

movimientos = {
    "1": (PWM, 0, 0, 0),
    "2": (0, PWM, 0, 0),
    "3": (0, 0, PWM, 0),
    "4": (0, 0, 0, PWM),
    "5": (PWM, PWM, PWM, PWM),
    "6": (-PWM, -PWM, -PWM, -PWM),
    "7": (PWM, -PWM, -PWM, PWM),
    "8": (-PWM, PWM, PWM, -PWM)
}

try:

    if not esp32.conectar():
        raise RuntimeError("ESP32 no conectada")

    esp32.conexion.timeout = 0.1
    esp32.conexion.write_timeout = 0.1

    print("ESP32 CONECTADA")
    print(esp32.detener())

    while True:

        print("""
--------------------------------
 YORK - PRUEBA DE BANCO
 PWM: 15%
 Duracion: 0.20 segundos
--------------------------------
1 - Motor M1
2 - Motor M2
3 - Motor M3
4 - Motor M4
5 - Avanzar
6 - Retroceder
7 - Girar derecha
8 - Girar izquierda
9 - STOP
0 - Salir
--------------------------------
""")

        opcion = input("Seleccion: ").strip()

        if opcion == "0":
            break

        if opcion == "9":
            print(esp32.detener())
            continue

        if opcion not in movimientos:
            continue

        confirmacion = input(
            "Ruedas libres y suspendidas? Escribe SI: "
        )

        if confirmacion != "SI":
            print("PRUEBA CANCELADA")
            continue

        try:

            if esp32.detener() != "OK STOP":
                raise RuntimeError("Error STOP")

            if esp32.enviar("ARM") != "OK ARM":
                raise RuntimeError("Error ARM")

            comando = "M,{},{},{},{}".format(
                *movimientos[opcion]
            )

            print("Enviando:", comando)

            respuesta = esp32.enviar(comando)
            print("ESP32:", respuesta)

            if respuesta != "OK USB":
                raise RuntimeError("Error de movimiento")

            time.sleep(DURACION)

        finally:

            respuesta = esp32.detener()
            print("ESP32:", respuesta)

            if respuesta != "OK STOP":
                raise RuntimeError("STOP no confirmado")

except KeyboardInterrupt:
    print("\nPARADA MANUAL")

finally:
    esp32.cerrar()
    print("PRUEBA FINALIZADA")

