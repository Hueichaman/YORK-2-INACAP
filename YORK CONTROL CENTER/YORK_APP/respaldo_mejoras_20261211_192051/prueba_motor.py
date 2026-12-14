import serial
import time

puerto = "/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0"

with serial.Serial(
    puerto,
    115200,
    timeout=0.2,
    write_timeout=0.2
) as esp32:

    time.sleep(3)

    esp32.write(b"\n")
    time.sleep(0.2)
    esp32.reset_input_buffer()

    try:

        esp32.write(b"STOP\n")

        if esp32.readline().strip() != b"OK STOP":
            raise RuntimeError("Error de comunicacion")

        print("ESP32 CONECTADA")
        print("PRUEBA DEL MOTOR M1")

        input("Presiona ENTER para probar M1: ")

        esp32.write(b"ARM\n")

        if esp32.readline().strip() != b"OK ARM":
            raise RuntimeError("Error de habilitacion")

        esp32.write(b"M,15,0,0,0\n")

        time.sleep(0.2)

    finally:

        esp32.write(b"STOP\n")
        esp32.flush()

        print("Respuesta:", esp32.readline().decode().strip())
        print("Orden de parada enviada")
