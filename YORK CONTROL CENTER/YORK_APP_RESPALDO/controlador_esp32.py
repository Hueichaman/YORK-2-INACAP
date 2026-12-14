# -*- coding: utf-8 -*-

import serial
import time


class ControladorESP32:

    def __init__(self):

        self.puerto = (
            "/dev/serial/by-id/"
            "usb-1a86_USB_Serial-if00-port0"
        )

        self.conexion = None

    def conectar(self):

        self.conexion = serial.Serial(
            self.puerto,
            115200,
            timeout=1,
            write_timeout=1
        )

        time.sleep(5)

        self.conexion.write(b"\n")
        self.conexion.flush()

        time.sleep(0.3)

        self.conexion.reset_input_buffer()

        if self.enviar("STOP") != "OK STOP":
            self.cerrar()
            return False

        if self.enviar("PING") == "OK YORK":
            return True

        self.cerrar()
        return False

    def enviar(self, comando):

        if self.conexion is None:
            return None

        self.conexion.write(
            (comando + "\n").encode("ascii")
        )

        self.conexion.flush()

        respuesta = self.conexion.readline()

        return respuesta.decode(
            "utf-8",
            errors="ignore"
        ).strip()

    def detener(self):

        return self.enviar("STOP")

    def saludar(self):

        return self.enviar("BEEP")

    def ladrar(self):

        self.enviar("BEEP")
        time.sleep(0.2)
        return self.enviar("BEEP")

    def cerrar(self):

        if self.conexion is not None:

            try:
                self.detener()

            finally:
                self.conexion.close()
                self.conexion = None


if __name__ == "__main__":

    york = ControladorESP32()

    try:

        print("Conectando ESP32...")

        york.conectar()

        print("PING:", york.enviar("PING"))
        print("STOP:", york.detener())
        print("STATUS:", york.enviar("STATUS"))
        print("BEEP:", york.saludar())

    finally:

        york.cerrar()
