import time

from controlador_esp32 import ControladorESP32
from controlador_lidar import ControladorLidar
from movimiento_fisico import MovimientoFisico


esp32 = ControladorESP32()
lidar = ControladorLidar()

try:

    if not esp32.conectar():
        raise RuntimeError("ESP32 NO DISPONIBLE")

    esp32.conexion.timeout = 0.1
    esp32.conexion.write_timeout = 0.1

    print("ESP32 CONECTADA")

    lidar.iniciar()

    print("INICIANDO LIDAR")

    time.sleep(5)

    movimiento = MovimientoFisico(esp32, lidar)

    print("LIDAR:", lidar.consultar())

    permiso = input(
        "Escribe SI para autorizar avance de prueba: "
    )

    if permiso == "SI":

        if movimiento.autorizar():

            print(movimiento.ejecutar("AVANZAR"))

        else:

            print("AUTORIZACION RECHAZADA")
            print("LIDAR:", lidar.consultar())

finally:

    try:
        esp32.cerrar()
    finally:
        lidar.detener()

    print("PRUEBA FINALIZADA")
