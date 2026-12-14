# -*- coding: utf-8 -*-

import time
import math
import threading


class MovimientoContinuo:

    def __init__(self, esp32, lidar, angular):

        self.esp32 = esp32
        self.lidar = lidar
        self.angular = angular

        self.tolerancia = 3.0
        self.pwm_giro = 20

        self.pwm = 20
        self.radio = 0.39

        self.intervalo = 0.025
        self.renovacion = 0.10

        self.cancelar = threading.Event()
        self.bloqueo_usb = threading.RLock()

        self.hilo = None
        self.moviendo = False
        self.fallo = False

    def seguridad(self):

        estado, distancia = self.lidar.consultar()

        return (
            estado == "DESPEJADO"
            and distancia is not None
            and math.isfinite(distancia)
            and distancia > self.radio
        )

    def enviar(self, comando):

        with self.bloqueo_usb:
            return self.esp32.enviar(comando)

    def detener(self):

        self.cancelar.set()

        try:

            respuesta = self.enviar("STOP")

            print("[MOTOR] STOP:", respuesta, flush=True)

            if respuesta != "OK STOP":
                self.fallo = True

        except Exception as error:

            self.fallo = True
            print("[MOTOR] ERROR:", error, flush=True)

    def iniciar(self, accion, objetivo=None):

        if self.fallo:
            return "FALLO: REINICIO NECESARIO"

        if self.hilo is not None and self.hilo.is_alive():
            return "DETEN PRIMERO EL MOVIMIENTO"

        if not self.seguridad():
            self.detener()
            return "BLOQUEADO POR LIDAR"

        v = self.pwm

        movimientos = {

            "AVANZAR": (v, v, v, v),

            "RETROCEDER": (-v, -v, -v, -v),

            "DERECHA": (v, -v, -v, v),

            "IZQUIERDA": (-v, v, v, -v)

        }

        if accion == "GIRAR":

            if objetivo not in (-45, 45, -90, 90, -180, 180, 360):
                return "ANGULO INVALIDO"

            if self.angular.consultar() is None:
                return "BLOQUEADO: SIN ORIENTACION"

            if objetivo > 0:
                motores = (-v, v, v, -v)
            else:
                motores = (v, -v, -v, v)

        else:

            motores = movimientos.get(accion)
            objetivo = None

        if motores is None:
            return "ORDEN INVALIDA"

        self.cancelar.clear()

        self.hilo = threading.Thread(
            target=self.ejecutar,
            args=(motores, objetivo),
            daemon=True
        )

        self.hilo.start()

        return "MOVIMIENTO SOLICITADO: " + accion

    def corregir_giro(self, inicial, objetivo, plazo):

        tolerancia = 2.0
        pwm = 15
        max_correcciones = 4

        for intento in range(max_correcciones + 1):

            # Frenar sin cancelar la orden angular
            with self.bloqueo_usb:

                if self.enviar("STOP") != "OK STOP":
                    raise RuntimeError("ERROR STOP")

            # Esperar estabilizacion
            fin_espera = time.monotonic() + 0.4

            while time.monotonic() < fin_espera:

                if self.cancelar.is_set():
                    return

                if time.monotonic() >= plazo:
                    return

                if not self.seguridad():
                    return

                if self.angular.consultar() is None:
                    return

                self.cancelar.wait(0.025)

            actual = self.angular.consultar()

            if actual is None:
                return

            recorrido = actual - inicial
            error = objetivo - recorrido

            print(
                "[AJUSTE] Giro: %.2f | Error: %.2f"
                % (recorrido, error),
                flush=True
            )

            if abs(error) <= tolerancia:

                print(
                    "[GIRO] ANGULO FINAL: %.2f"
                    % recorrido,
                    flush=True
                )

                return

            if intento >= max_correcciones:

                print(
                    "[GIRO] MAXIMO DE CORRECCIONES",
                    flush=True
                )

                return

            if abs(error) > 15:

                print(
                    "[GIRO] ERROR EXCESIVO",
                    flush=True
                )

                return

            if error > 0:

                motores = (-pwm, pwm, pwm, -pwm)
                sentido = "IZQUIERDA"

            else:

                motores = (pwm, -pwm, -pwm, pwm)
                sentido = "DERECHA"

            duracion = 0.15

            print(
                "[AJUSTE] Correccion %d: %s"
                % (intento + 1, sentido),
                flush=True
            )

            comando = "M,{},{},{},{}".format(*motores)

            with self.bloqueo_usb:

                if self.cancelar.is_set():
                    return

                if time.monotonic() + duracion >= plazo:
                    return

                if not self.seguridad():
                    return

                if self.angular.consultar() is None:
                    return

                if self.enviar("ARM") != "OK ARM":
                    raise RuntimeError("ERROR ARM")

                if self.cancelar.is_set():
                    return

                if time.monotonic() + duracion >= plazo:
                    return

                if not self.seguridad():
                    return

                if self.angular.consultar() is None:
                    return

                if self.enviar(comando) != "OK USB":
                    raise RuntimeError("ERROR USB")

            fin_pulso = time.monotonic() + duracion

            try:

                while time.monotonic() < fin_pulso:

                    if self.cancelar.is_set():
                        return

                    if time.monotonic() >= plazo:
                        return

                    if not self.seguridad():
                        return

                    if self.angular.consultar() is None:
                        return

                    self.cancelar.wait(0.025)

            finally:

                with self.bloqueo_usb:

                    if self.enviar("STOP") != "OK STOP":
                        raise RuntimeError("ERROR STOP")


    def ejecutar(self, motores, objetivo=None):

        comando = "M,{},{},{},{}".format(*motores)

        self.moviendo = True
        inicial = None
        anterior = None

        try:

            with self.bloqueo_usb:

                if self.cancelar.is_set():
                    return

                if self.enviar("STOP") != "OK STOP":
                    raise RuntimeError("ERROR STOP")

                if not self.seguridad():
                    return

                if objetivo is not None:
                    inicial = self.angular.consultar()
                    if inicial is None:
                        print("[GIRO] SIN ORIENTACION", flush=True)
                        return
                    anterior = inicial

                if self.enviar("ARM") != "OK ARM":
                    raise RuntimeError("ERROR ARM")

            if objetivo is not None:

                print(
                    "[GIRO] OBJETIVO:", objetivo,
                    "grados", flush=True
                )

            siguiente = 0
            inicio = time.monotonic()

            limite = 3.0

            if objetivo is not None:

                if abs(objetivo) == 180:
                    limite = 5.0

                elif abs(objetivo) == 360:
                    limite = 9.0

            print(
                "[MOTOR] LIMITE: %.1f segundos" % limite,
                flush=True
            )

            while not self.cancelar.is_set():

                if time.monotonic() - inicio >= limite:

                    print("[MOTOR] LIMITE DE PRUEBA", flush=True)
                    break

                if not self.seguridad():

                    print(
                        "[MOTOR] OBSTACULO O FALLO LIDAR",
                        flush=True
                    )

                    break

                if objetivo is not None:

                    actual = self.angular.consultar()

                    if actual is None:

                        print(
                            "[GIRO] ORIENTACION PERDIDA",
                            flush=True
                        )

                        break

                    if abs(actual - anterior) > 15:

                        print(
                            "[GIRO] SALTO ANGULAR",
                            flush=True
                        )

                        break

                    anterior = actual

                    recorrido = actual - inicial

                    sentido = 1 if objetivo > 0 else -1

                    progreso = recorrido * sentido

                    restante = abs(objetivo) - progreso

                    if progreso < -8:

                        print(
                            "[GIRO] SENTIDO INCORRECTO",
                            flush=True
                        )

                        break

                    if restante <= 12.0:

                        print(
                            "[GIRO] INICIANDO AJUSTE FINO",
                            flush=True
                        )

                        self.corregir_giro(
                            inicial,
                            objetivo,
                            inicio + limite
                        )

                        break

                    if restante > 30:
                        pwm = self.pwm_giro

                    elif restante > 10:
                        pwm = 15

                    else:
                        pwm = 15

                    valores = tuple(
                        pwm if m > 0 else -pwm
                        for m in motores
                    )

                    comando = "M,{},{},{},{}".format(
                        *valores
                    )

                ahora = time.monotonic()

                if ahora >= siguiente:

                    with self.bloqueo_usb:

                        if self.cancelar.is_set():
                            break

                        if not self.seguridad():
                            break

                        if objetivo is not None:

                            if self.angular.consultar() is None:
                                break

                            print(
                                "[GIRO] Recorrido: %.2f | Restante: %.2f | PWM: %d"
                                % (recorrido, restante, pwm),
                                flush=True
                            )

                        respuesta = self.enviar(comando)

                        if respuesta != "OK USB":
                            raise RuntimeError(
                                "ERROR COMUNICACION ESP32"
                            )

                    siguiente = ahora + self.renovacion

                self.cancelar.wait(self.intervalo)

        except Exception as error:

            self.fallo = True

            print("[MOTOR] ERROR:", error, flush=True)

        finally:

            self.detener()
            self.moviendo = False

            print("[MOTOR] DETENIDO", flush=True)

    def cerrar(self):

        self.detener()

        if self.hilo is not None:

            self.hilo.join(timeout=1)

            if self.hilo.is_alive():
                self.fallo = True
                raise RuntimeError("CONTROLADOR NO FINALIZADO")
