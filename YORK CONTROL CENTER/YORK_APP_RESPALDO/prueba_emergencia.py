import threading
import time

from movimiento_seguro import MovimientoSeguro


class LidarSimulado:

    def __init__(self):
        self.datos = ("DESPEJADO", 0.80)

    def consultar(self):
        return self.datos


lidar = LidarSimulado()
york = MovimientoSeguro(lidar)

# Duracion ampliada exclusivamente
# para la prueba en simulacion
york.duracion = 3.0


def generar_obstaculo():

    time.sleep(1)

    print("OBSTACULO REPENTINO DETECTADO")

    lidar.datos = ("BLOQUEADO", 0.20)


print("PRUEBA DE PARADA DURANTE MOVIMIENTO")

if york.autorizar():

    hilo = threading.Thread(
        target=generar_obstaculo
    )

    hilo.start()

    print(york.ejecutar("AVANZAR"))

    hilo.join()

    print("Autorizado:", york.autorizado)
    print("Moviendo:", york.moviendo)
