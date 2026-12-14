# -*- coding: utf-8 -*-

import os
import sys
import math
import time
import random
import signal
import threading
import subprocess

RADIO = 0.39
UMBRAL_EVASION = 0.43
PWM = 15

MOVIMIENTOS = {
    "AVANZAR": (15,15,15,15),
    "RETROCEDER": (-15,-15,-15,-15),
    "DERECHA": (15,-15,-15,15),
    "IZQUIERDA": (-15,15,15,-15)
}


# Verificacion direccional del mismo LiDAR.
# No inicia otro controlador del sensor.

def monitor_scan():

    import rospy
    from sensor_msgs.msg import LaserScan

    def recibir(scan):

        paso = abs(math.degrees(scan.angle_increment))

        if not 0 < paso <= 2:
            return

        grupos = [0] * 36
        bloqueado = False
        escape = True

        for i,d in enumerate(scan.ranges):

            if math.isnan(d) or math.isinf(d):
                continue

            if not 0 < d <= scan.range_max:
                continue

            a = math.degrees(
                scan.angle_min+i*scan.angle_increment
            )

            a = (a+180)%360-180

            if d >= scan.range_min:
                grupos[int((a+180)/10)] += 1
            else:
                escape = False

            if d <= RADIO:

                bloqueado = True

                # Solo escapar de obstaculos frontales.
                if abs(a)>35:
                    escape = False

        minimo = max(3,int(math.ceil(7.0/paso)))

        cobertura = all(
            n >= minimo for n in grupos
        )

        if scan.header.stamp.is_zero():
            return

        edad = (
            rospy.Time.now()-scan.header.stamp
        ).to_sec()

        if not 0 <= edad <= 0.25:
            return

        print("SCAN|{}|{}|{}|{}".format(
            time.time(),
            edad,
            int(not bloqueado),
            int(cobertura and escape)
        ))

        sys.stdout.flush()

    rospy.init_node(
        "york_exploracion",
        anonymous=True
    )

    rospy.Subscriber(
        "/scan",
        LaserScan,
        recibir,
        queue_size=1
    )

    rospy.spin()


def ejecutar(motor,lidar,vigente,mostrar,ruta):

    proceso = None
    lectura = [None]

    def recibir_datos():

        for linea in proceso.stdout:

            if not linea.startswith("SCAN|"):
                continue

            try:
                _,t,edad,libre,escape = linea.strip().split("|")

                lectura[0] = (
                    float(t),
                    float(edad),
                    libre=="1",
                    escape=="1"
                )

            except ValueError:
                lectura[0] = None

    def activo():
        return (
            vigente()
            and not motor.cancelar.is_set()
            and not motor.fallo
        )

    def enviar(comando,esperado):

        respuesta = motor.enviar(comando)

        if respuesta != esperado:
            raise RuntimeError(
                comando+": "+str(respuesta)
            )

    def seguridad(accion):

        if not activo():
            return "CANCELADO"

        if proceso is None or proceso.poll() is not None:
            return "SIN DATOS"

        datos = lectura[0]

        if datos is None:
            return "SIN DATOS"

        t,edad,libre,escape = datos

        antiguedad = time.time()-t

        if not 0 <= antiguedad+edad <= 0.25:
            return "SIN DATOS"

        zona,d = lidar.consultar()

        if (
            zona not in ("DESPEJADO","BLOQUEADO")
            or d is None
            or not math.isfinite(d)
            or d <= 0
        ):
            return "SIN DATOS"

        despejado = zona=="DESPEJADO" and d>RADIO

        # Si ambas mediciones discrepan, detenerse.
        if despejado != libre:

            if accion == "AVANZAR":
                return "BLOQUEADO"

            return "MEDICIONES INCIERTAS"

        if accion == "AVANZAR" and d <= UMBRAL_EVASION:
            return "BLOQUEADO"

        # Retroceso: verificar trayectoria de escape.
        if accion=="RETROCEDER":

            if not escape:
                return "RETROCESO INCIERTO O BLOQUEADO"

            if despejado and not motor.seguridad():
                return "SEGURIDAD INHIBIDA"

            return "OK"

        # Avance y giro: proteccion original.
        if not despejado:
            return "BLOQUEADO"

        if not motor.seguridad():
            return "SEGURIDAD INHIBIDA"

        return "OK"

    def pulso(accion,duracion=None):

        inicio = time.monotonic()
        siguiente = 0.0
        armado = False

        mostrar("EXPLORACION: "+accion)

        try:

            while activo():

                ahora = time.monotonic()

                if duracion is not None:
                    if ahora-inicio >= duracion:
                        return "OK"

                permiso = seguridad(accion)

                if permiso!="OK":
                    return permiso

                if ahora>=siguiente:

                    with motor.bloqueo_usb:

                        permiso = seguridad(accion)

                        if permiso!="OK":
                            return permiso

                        if not armado:
                            enviar("ARM","OK ARM")
                            armado = True

                        permiso = seguridad(accion)

                        if permiso!="OK":
                            return permiso

                        comando = "M,{},{},{},{}".format(
                            *MOVIMIENTOS[accion]
                        )

                        enviar(comando,"OK USB")

                    siguiente = ahora+0.10

                motor.cancelar.wait(0.025)

            return "CANCELADO"

        finally:

            with motor.bloqueo_usb:
                enviar("STOP","OK STOP")

    motor.moviendo = True

    try:

        entorno = (
            "source /opt/ros/melodic/setup.bash && "
            "source ~/ldlidar_ros_ws/devel/setup.bash && "
            "exec /usr/bin/python -u exploracion_york.py --scan"
        )

        proceso = subprocess.Popen(
            ["bash","-c",entorno],
            cwd=ruta,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            start_new_session=True
        )

        threading.Thread(
            target=recibir_datos,
            daemon=True
        ).start()

        limite = time.monotonic()+5.0

        while lectura[0] is None and activo():

            if time.monotonic()>limite:
                mostrar("EXPLORACION: LIDAR SIN DATOS")
                return

            motor.cancelar.wait(0.05)

        mostrar("MODO EXPLORACION ACTIVO")

        while activo():

            resultado = pulso("AVANZAR")

            if resultado!="BLOQUEADO":
                mostrar("EXPLORACION: "+resultado)
                break

            mostrar("EXPLORACION: OBSTACULO DETECTADO")

            if motor.cancelar.wait(0.20):
                break

            permiso = seguridad("RETROCEDER")

            # Esperar datos fiables sin mover los motores.
            limite = time.monotonic()+0.8

            while (
                permiso in (
                    "RETROCESO INCIERTO O BLOQUEADO",
                    "MEDICIONES INCIERTAS",
                    "SIN DATOS"
                )
                and activo()
                and time.monotonic()<limite
            ):
                motor.cancelar.wait(0.05)
                permiso = seguridad("RETROCEDER")

            if permiso!="OK":
                mostrar("EXPLORACION: "+permiso)
                break

            if pulso("RETROCEDER",0.5)!="OK":
                break

            if motor.cancelar.wait(0.20):
                break

            direccion = random.choice(
                ("IZQUIERDA","DERECHA")
            )

            if seguridad(direccion)!="OK":
                mostrar("EXPLORACION: GIRO NO SEGURO")
                break

            if pulso(direccion,0.8)!="OK":
                break

            motor.cancelar.wait(0.20)

    except Exception as error:

        motor.fallo = True
        mostrar("ERROR EXPLORACION: "+str(error))

    finally:

        motor.detener()
        motor.moviendo = False

        if proceso is not None:

            try:
                os.killpg(proceso.pid,signal.SIGINT)
                proceso.wait(timeout=2)

            except subprocess.TimeoutExpired:
                os.killpg(proceso.pid,signal.SIGKILL)
                proceso.wait()

            except ProcessLookupError:
                pass

        mostrar("EXPLORACION FINALIZADA")
        mostrar("ESPERANDO INSTRUCCIONES")


if __name__=="__main__" and "--scan" in sys.argv:
    monitor_scan()
