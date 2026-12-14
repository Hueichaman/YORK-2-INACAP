# -*- coding: utf-8 -*-

import serial
import time

PUERTO = "/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0"

VELOCIDAD = 15
DURACION = 0.2

MOVIMIENTOS = {
    "1": ("AVANZAR", (15, 15, 15, 15)),
    "2": ("RETROCEDER", (-15, -15, -15, -15)),
    "3": ("DERECHA", (15, -15, -15, 15)),
    "4": ("IZQUIERDA", (-15, 15, 15, -15))
}


def enviar(esp32, comando):

    esp32.write((comando + "\n").encode("ascii"))
    esp32.flush()

    respuesta = esp32.readline().decode(
        errors="replace"
    ).strip()

    print(comando + " -> " + respuesta)

    return respuesta


def mover(esp32, motores):

    try:

        if enviar(esp32, "STOP") != "OK STOP":
            raise RuntimeError("Error de parada")

        if enviar(esp32, "ARM") != "OK ARM":
            raise RuntimeError("Error de habilitacion")

        comando = "M,{},{},{},{}".format(*motores)

        if enviar(esp32, comando) != "OK USB":
            raise RuntimeError("Error de movimiento")

        time.sleep(DURACION)

    finally:

        if enviar(esp32, "STOP") != "OK STOP":
            raise RuntimeError("Parada no confirmada")


def main():

    with serial.Serial(
        PUERTO,
        115200,
        timeout=0.1,
        write_timeout=0.1
    ) as esp32:

        time.sleep(3)

        esp32.write(b"\n")
        time.sleep(0.2)
        esp32.reset_input_buffer()

        try:

            if enviar(esp32, "STOP") != "OK STOP":
                raise RuntimeError("ESP32 no confirmada")

            print("YORK - PRUEBA DE LABORATORIO")
            print("RUEDAS LEVANTADAS")
            print("PWM: 15%")

            while True:

                print("----------------------------")
                print("1 - AVANZAR")
                print("2 - RETROCEDER")
                print("3 - DERECHA")
                print("4 - IZQUIERDA")
                print("0 - DETENER")
                print("Q - SALIR")
                print("----------------------------")

                opcion = input("Seleccionar: ").lower()

                if opcion == "q":
                    break

                elif opcion == "0":
                    enviar(esp32, "STOP")

                elif opcion in MOVIMIENTOS:

                    nombre, motores = MOVIMIENTOS[opcion]

                    print("Movimiento:", nombre)

                    confirmar = input(
                        "Escribe SI para ejecutar: "
                    )

                    if confirmar == "SI":
                        mover(esp32, motores)

        except KeyboardInterrupt:

            print("Prueba interrumpida")

        finally:

            enviar(esp32, "STOP")


if __name__ == "__main__":
    main()
