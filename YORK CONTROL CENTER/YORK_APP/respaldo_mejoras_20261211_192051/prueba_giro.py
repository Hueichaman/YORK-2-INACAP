# -*- coding: utf-8 -*-

import time

from controlador_angular import ControladorAngular
from interprete_voz import interpretar


angular = ControladorAngular()

TOLERANCIA = 3.0


try:

    angular.iniciar()

    print("INICIANDO CONTROL ANGULAR")

    limite = time.monotonic() + 10

    while angular.consultar() is None:

        if time.monotonic() > limite:
            raise RuntimeError("SIN ORIENTACION SLAM")

        time.sleep(0.1)

    print("CONTROL ANGULAR LISTO")
    print("MOTORES DESACTIVADOS")

    while True:

        texto = input("\nInstruccion: ")

        accion, objetivo = interpretar(texto)

        if accion == "DETENER":
            print("STOP")
            continue

        if accion != "GIRAR":

            print("INSTRUCCION NO DISPONIBLE")
            continue

        if objetivo == 180:
            objetivo = -180

        inicial = angular.consultar()

        if inicial is None:
            print("ERROR ORIENTACION")
            continue

        print("OBJETIVO: {} grados".format(objetivo))

        inicio = time.monotonic()

        while True:

            actual = angular.consultar()

            if actual is None:

                print("STOP: ORIENTACION PERDIDA")
                break

            recorrido = actual - inicial

            error = objetivo - recorrido

            if abs(objetivo) == 180:
                error = (error + 180) % 360 - 180

            restante = abs(error)

            if restante <= TOLERANCIA:

                print("STOP: OBJETIVO ALCANZADO")
                print("GIRO ESTIMADO: %.2f" % recorrido)
                break

            if time.monotonic() - inicio > 30:

                print("STOP: TIEMPO AGOTADO")
                break

            if restante > 30:
                pwm = 20

            elif restante > 10:
                pwm = 15

            else:
                pwm = 10

            sentido = (
                "IZQUIERDA" if error > 0
                else "DERECHA"
            )

            print(
                "Giro: %7.2f | Error: %7.2f | %s | PWM: %d"
                % (recorrido, error, sentido, pwm)
            )

            time.sleep(0.1)

except KeyboardInterrupt:

    print("\nSTOP")

finally:

    angular.detener()

    print("CONTROL ANGULAR CERRADO")
