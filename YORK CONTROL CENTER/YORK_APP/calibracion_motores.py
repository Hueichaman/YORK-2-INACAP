# -*- coding: utf-8 -*-

import time
from controlador_esp32 import ControladorESP32

esp32 = ControladorESP32()

try:
    if not esp32.conectar():
        raise RuntimeError("ESP32 no conectada")

    print("CALIBRACION DE MOTORES")
    print("Mantener las ruedas suspendidas")
    print("ESP32:", esp32.detener())

    while True:

        print("\n1 - Consultar estado")
        print("2 - Comprobar parada")
        print("3 - Comprobar watchdog")
        print("0 - Salir")

        opcion = input("Seleccion: ").strip()

        if opcion == "0":
            break

        elif opcion == "1":
            print(esp32.enviar("STATUS"))

        elif opcion == "2":
            print(esp32.detener())

        elif opcion == "3":
            print(esp32.detener())
            print(esp32.enviar("ARM"))
            time.sleep(0.5)
            print(esp32.conexion.readline().decode().strip())
            print(esp32.enviar("STATUS"))

finally:
    esp32.cerrar()
    print("YORK DETENIDO")
