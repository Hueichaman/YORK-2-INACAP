# -*- coding: utf-8 -*-

import time

from controlador_esp32 import ControladorESP32

esp32 = ControladorESP32()

try:

    if not esp32.conectar():
        raise RuntimeError("ESP32 NO DISPONIBLE")

    esp32.conexion.timeout = 0.1
    esp32.conexion.write_timeout = 0.1

    permiso = input(
        "Ruedas levantadas. Escribe SI: "
    )

    if permiso != "SI":
        raise RuntimeError("PRUEBA CANCELADA")

    print("1 - Rotacion izquierda")
    print("2 - Rotacion derecha")

    opcion = input("Seleccion: ")

    if opcion == "1":
        comando = "M,-15,15,15,-15"

    elif opcion == "2":
        comando = "M,15,-15,-15,15"

    else:
        raise RuntimeError("OPCION INVALIDA")

    if esp32.enviar("STOP") != "OK STOP":
        raise RuntimeError("ERROR STOP")

    if esp32.enviar("ARM") != "OK ARM":
        raise RuntimeError("ERROR ARM")

    print("ENVIANDO:", comando)

    inicio = time.monotonic()

    while time.monotonic() - inicio < 0.5:

        respuesta = esp32.enviar(comando)

        if respuesta != "OK USB":
            raise RuntimeError("ERROR COMUNICACION")

        time.sleep(0.05)

except KeyboardInterrupt:

    print("PRUEBA CANCELADA")

finally:

    if esp32.conexion is not None:

        try:
            print("STOP:", esp32.enviar("STOP"))

        finally:
            esp32.cerrar()

    print("PRUEBA FINALIZADA")
