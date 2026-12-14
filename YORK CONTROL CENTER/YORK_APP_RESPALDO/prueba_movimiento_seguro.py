from movimiento_seguro import MovimientoSeguro


class LidarSimulado:

    def __init__(self):

        self.estado = "DESPEJADO"
        self.distancia = 0.80

    def consultar(self):

        return self.estado, self.distancia


lidar = LidarSimulado()

york = MovimientoSeguro(lidar)


print("\nPRUEBA 1: ZONA DESPEJADA")

york.autorizar()

print(york.ejecutar("AVANZAR"))


print("\nPRUEBA 2: OBSTACULO")

lidar.estado = "BLOQUEADO"
lidar.distancia = 0.20

print("Autorizacion:", york.autorizar())

print(york.ejecutar("AVANZAR"))


print("\nPRUEBA 3: LIDAR DESCONECTADO")

lidar.estado = "DESCONECTADO"
lidar.distancia = None

print("Autorizacion:", york.autorizar())

print(york.ejecutar("DERECHA"))


print("\nPRUEBA 4: OBSTACULO DESPUES DE AUTORIZAR")

lidar.estado = "DESPEJADO"
lidar.distancia = 0.80

york.autorizar()

lidar.estado = "BLOQUEADO"
lidar.distancia = 0.25

print(york.ejecutar("AVANZAR"))


print("\nPRUEBA 5: RETIRAR OBSTACULO")

lidar.estado = "DESPEJADO"
lidar.distancia = 0.80

print(york.ejecutar("AVANZAR"))


print("\nPRUEBAS FINALIZADAS")
