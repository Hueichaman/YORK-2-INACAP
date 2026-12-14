# -*- coding: utf-8 -*-


class CerebroYork:

    def __init__(self):

        self.estado = "ESPERANDO"
        self.objetivo = None

        self.angulo = 0

        # Los motores permanecen desactivados
        self.motores_habilitados = False

    # =====================================
    # RECIBIR INSTRUCCIONES
    # =====================================

    def recibir_orden(self, accion, objetivo=None):

        # Parada prioritaria
        if accion == "DETENER":

            self.estado = "DETENIDO"
            self.objetivo = None
            self.angulo = 0

            return self.consultar_estado()

        # Modo descanso
        if accion == "DESCANSAR":

            self.estado = "DESCANSANDO"
            self.objetivo = None
            self.angulo = 0

            return self.consultar_estado()

        # Despertar
        if accion == "DESPERTAR":

            self.estado = "ESPERANDO"
            self.objetivo = None
            self.angulo = 0

            return self.consultar_estado()

        # Ignorar otras ordenes durante el descanso
        if self.estado == "DESCANSANDO":

            return self.consultar_estado()

        # Limpiar orden anterior
        self.objetivo = None
        self.angulo = 0

        # Seguimiento de persona especifica
        if accion == "SEGUIR" and objetivo:

            self.estado = "BUSCANDO"
            self.objetivo = objetivo

        elif accion == "SEGUIR_USUARIO":

            self.estado = "ESPERANDO_CONFIRMACION"
            self.objetivo = "Usuario autorizado"

        elif accion == "VENIR":

            self.estado = "ESPERANDO_CONFIRMACION"
            self.objetivo = "Usuario autorizado"

        # Giros
        elif accion == "GIRAR":

            self.estado = "GIRANDO"
            self.angulo = objetivo
            self.objetivo = objetivo

        # Movimientos
        elif accion == "AVANZAR":

            self.estado = "AVANZANDO"

        elif accion == "RETROCEDER":

            self.estado = "RETROCEDIENDO"

        # Navegacion
        elif accion == "MAPEAR":

            self.estado = "MAPEANDO"

        elif accion == "EXPLORAR":

            self.estado = "EXPLORANDO"

        elif accion == "GUARDAR_MAPA":

            self.estado = "GUARDANDO_MAPA"

        # Personalidad
        elif accion == "SALUDAR":

            self.estado = "SALUDANDO"

        elif accion == "LADRAR":

            self.estado = "LADRANDO"

        elif accion == "CONTINUAR":

            self.estado = "ESPERANDO_CONFIRMACION"

        else:

            self.estado = "ESPERANDO"

        return self.consultar_estado()

    # =====================================
    # CONSULTAR ESTADO
    # =====================================

    def consultar_estado(self):

        return self.estado, self.objetivo

    # =====================================
    # FINALIZAR COMPORTAMIENTO
    # =====================================

    def finalizar(self):

        self.estado = "ESPERANDO"
        self.objetivo = None
        self.angulo = 0
