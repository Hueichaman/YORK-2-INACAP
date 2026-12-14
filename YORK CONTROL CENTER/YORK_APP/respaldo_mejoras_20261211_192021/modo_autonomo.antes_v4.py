# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk

import cv2
import numpy as np
import jetson_inference
import jetson_utils

import os
import sys
import subprocess
import threading
import queue
import signal
import time
import math

from controlador_velocidad import ControladorVelocidad

from cerebro_york import CerebroYork
from controlador_lidar import ControladorLidar
from controlador_esp32 import ControladorESP32
from interprete_voz import interpretar


def abrir_autonomo(ventana_principal):

    # =====================================
    # CONFIGURACION
    # =====================================

    ruta = os.path.dirname(os.path.abspath(__file__))

    york = CerebroYork()
    lidar = ControladorLidar()
    esp32 = ControladorESP32()
    velocidad = ControladorVelocidad()

    movimiento = False
    autorizado = False
    vence_autorizacion = 0
    fin_movimiento = 0
    tarea_motor = None

    RADIO_SEGURIDAD = 0.39
    DURACION_MOVIMIENTO = 0.20

    proceso = None
    camara = None
    red = None

    activo = False
    tarea = None

    mensajes = queue.Queue()

    ANCHO = 480
    ALTO = 360

    # =====================================
    # INTERFAZ PRINCIPAL
    # =====================================

    ventana = tk.Toplevel(ventana_principal)
    ventana.title("YORK - Modo autonomo V3.3")
    ventana.geometry("1000x650")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    tk.Label(
        ventana,
        text="YORK - MODO AUTONOMO",
        font=("Arial", 22, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=15)

    contenido = tk.Frame(
        ventana,
        bg="#111827"
    )

    contenido.pack(
        fill="both",
        expand=True,
        padx=15
    )

    izquierda = tk.Frame(
        contenido,
        bg="#111827"
    )

    izquierda.pack(
        side="left",
        padx=10
    )

    derecha = tk.Frame(
        contenido,
        bg="#111827"
    )

    derecha.pack(
        side="left",
        fill="both",
        expand=True,
        padx=10
    )

    # =====================================
    # VISUALIZACION DE CAMARA
    # =====================================

    pantalla = tk.Label(
        izquierda,
        bg="black",
        fg="white",
        text="CAMARA EN ESPERA"
    )

    pantalla.pack(pady=5)

    # Imagen negra inicial
    def limpiar_camara():

        imagen = Image.new(
            "RGB",
            (ANCHO, ALTO),
            "black"
        )

        imagen = ImageTk.PhotoImage(imagen)

        pantalla.config(image=imagen)
        pantalla.image = imagen

    limpiar_camara()

    estado_camara = tk.Label(
        izquierda,
        text="Camara en espera",
        bg="#111827",
        fg="#eab308"
    )

    estado_camara.pack(pady=5)

    personas_detectadas = tk.Label(
        izquierda,
        text="Personas detectadas: 0",
        bg="#111827",
        fg="white"
    )

    personas_detectadas.pack()

    # =====================================
    # ESTADO DEL ROBOT
    # =====================================

    etiqueta_estado = tk.Label(
        derecha,
        text="ESPERANDO",
        font=("Arial", 22, "bold"),
        bg="#111827",
        fg="#22c55e"
    )

    etiqueta_estado.pack(pady=5)

    etiqueta_objetivo = tk.Label(
        derecha,
        text="Objetivo: Ninguno",
        font=("Arial", 13),
        bg="#111827",
        fg="white"
    )

    etiqueta_objetivo.pack(pady=5)

    estado_voz = tk.Label(
        derecha,
        text="Microfono desactivado",
        bg="#111827",
        fg="#eab308"
    )

    estado_voz.pack()

    etiqueta_lidar = tk.Label(
        derecha,
        text="LiDAR: DESCONECTADO",
        bg="#111827",
        fg="#eab308",
        font=("Arial", 11, "bold")
    )

    etiqueta_lidar.pack(pady=3)

    etiqueta_distancia = tk.Label(
        derecha,
        text="Distancia minima: --",
        bg="#111827",
        fg="white"
    )

    etiqueta_distancia.pack()

    etiqueta_velocidad = tk.Label(
        derecha,
        text="Velocidad: 15.0 % PWM",
        bg="#111827",
        fg="#38bdf8",
        font=("Arial", 12, "bold")
    )

    etiqueta_velocidad.pack(pady=3)

    etiqueta_motores = tk.Label(
        derecha,
        text="MOTORES DESACTIVADOS",
        font=("Arial", 11, "bold"),
        bg="#111827",
        fg="#ef4444"
    )

    etiqueta_motores.pack(pady=5)

    # =====================================
    # HISTORIAL
    # =====================================

    historial = tk.Text(
        derecha,
        height=10,
        width=35,
        bg="#1e293b",
        fg="white",
        font=("Arial", 11),
        state="disabled"
    )

    historial.pack(
        fill="both",
        expand=True,
        pady=10
    )

    def mostrar(texto):

        historial.config(state="normal")
        historial.insert(tk.END, texto + "\n")
        historial.see(tk.END)
        historial.config(state="disabled")

    # =====================================
    # CONTROL DE CAMARA
    # =====================================

    def iniciar_camara():

        nonlocal camara, red

        if camara is not None:
            return

        try:

            if red is None:

                mostrar("Cargando SSD-MobileNet V2...")

                red = jetson_inference.detectNet(
                    "ssd-mobilenet-v2",
                    threshold=0.5
                )

            camara = cv2.VideoCapture(0)

            camara.set(3, 640)
            camara.set(4, 480)

            if not camara.isOpened():

                camara.release()
                camara = None

                raise RuntimeError(
                    "No se pudo abrir la camara"
                )

            estado_camara.config(
                text="Camara activa",
                fg="#22c55e"
            )

        except Exception as error:

            mostrar(str(error))
            detener_camara()

    def detener_camara():

        nonlocal camara

        if camara is not None:

            camara.release()
            camara = None

        limpiar_camara()

        estado_camara.config(
            text="Camara en espera",
            fg="#eab308"
        )

        personas_detectadas.config(
            text="Personas detectadas: 0"
        )

    # =====================================
    # PROCESAR INSTRUCCIONES
    # =====================================

    def seguridad_movimiento():

        estado, distancia = lidar.consultar()

        return (
            estado == "DESPEJADO"
            and distancia is not None
            and math.isfinite(distancia)
            and distancia > RADIO_SEGURIDAD
        )

    def desarmar():

        nonlocal autorizado

        autorizado = False

        boton_autorizar.config(
            text="AUTORIZAR MOVIMIENTO",
            bg="#334155"
        )

    def autorizar_movimiento():

        nonlocal autorizado, vence_autorizacion

        desarmar()

        if movimiento or not activo:
            return

        if esp32.conexion is None:
            mostrar("ESP32 NO DISPONIBLE")
            return

        if not seguridad_movimiento():
            mostrar("AUTORIZACION RECHAZADA: LIDAR")
            return

        autorizado = True
        vence_autorizacion = time.monotonic() + 10

        boton_autorizar.config(
            text="AUTORIZADO: 10 SEGUNDOS",
            bg="#166534"
        )

        mostrar("Autorizada una instruccion de movimiento")

    def parar_motores():

        nonlocal movimiento, tarea_motor

        desarmar()

        movimiento = False

        if tarea_motor is not None:
            ventana.after_cancel(tarea_motor)
            tarea_motor = None

        confirmado = False

        if esp32.conexion is not None:

            try:
                respuesta = esp32.detener()
                confirmado = respuesta == "OK STOP"

            except Exception as error:
                mostrar(str(error))

        etiqueta_motores.config(
            text="MOTORES DESACTIVADOS" if confirmado
                 else "PARADA NO CONFIRMADA",
            fg="#ef4444"
        )

        etiqueta_estado.config(
            text="DETENIDO",
            fg="#ef4444"
        )

        return confirmado

    def supervisar_motor():

        nonlocal tarea_motor

        tarea_motor = None

        if not movimiento:
            return

        if not seguridad_movimiento():

            parar_motores()
            mostrar("MOVIMIENTO BLOQUEADO POR LIDAR")
            return

        if time.monotonic() >= fin_movimiento:

            parar_motores()
            mostrar("Movimiento finalizado")
            return

        tarea_motor = ventana.after(25, supervisar_motor)

    def mover_motores(sentidos):

        nonlocal movimiento, fin_movimiento

        if not activo or esp32.conexion is None:
            mostrar("ESP32 NO DISPONIBLE")
            return

        permiso = (
            autorizado
            and time.monotonic() < vence_autorizacion
        )

        if not parar_motores():
            return

        if not seguridad_movimiento():

            mostrar("MOVIMIENTO BLOQUEADO POR LIDAR")

            etiqueta_estado.config(
                text="BLOQUEADO",
                fg="#ef4444"
            )

            return

        if not permiso:
            mostrar("MOVIMIENTO NO AUTORIZADO")
            return

        pwm = min(15, max(0, int(velocidad.obtener_pwm())))

        if pwm == 0:
            return

        valores = [pwm * s for s in sentidos]

        comando = "M,{},{},{},{}".format(*valores)

        try:

            if esp32.enviar("ARM") != "OK ARM":
                raise RuntimeError("Error ARM")

            if not seguridad_movimiento():
                parar_motores()
                return

            fin_movimiento = (
                time.monotonic() + DURACION_MOVIMIENTO
            )

            if esp32.enviar(comando) != "OK USB":
                raise RuntimeError("Error de movimiento")

            movimiento = True

            mostrar("ESP32: " + comando)

            etiqueta_motores.config(
                text="MOVIMIENTO ORDENADO",
                fg="#22c55e"
            )

            etiqueta_estado.config(
                text="EN MOVIMIENTO",
                fg="#22c55e"
            )

            supervisar_motor()

        except Exception as error:

            parar_motores()
            mostrar(str(error))

    def procesar_orden(texto):

        accion, objetivo = interpretar(texto)

        if accion in (
            None,
            "DESCONOCIDO",
            "OBJETIVO_NO_CONFIRMADO"
        ):

            mostrar("Instruccion no confirmada")
            return

        orden = texto.lower().strip()

        orden = orden.replace("á", "a")
        orden = orden.replace("é", "e")
        orden = orden.replace("í", "i")
        orden = orden.replace("ó", "o")
        orden = orden.replace("ú", "u")

        if accion == "DETENER":

            parar_motores()
            york.recibir_orden("DETENER")
            detener_camara()
            return

        if orden == "york rapido":

            velocidad.aumentar()

        elif orden == "york lento":

            velocidad.disminuir()

        elif orden == "york normal":

            velocidad.normal()

        if orden in (
            "york rapido",
            "york lento",
            "york normal",
            "york velocidad"
        ):

            etiqueta_velocidad.config(
                text="Velocidad: {:.2f} % PWM".format(
                    velocidad.consultar()
                )
            )

            mostrar("VELOCIDAD: " + str(
                velocidad.consultar()
            ) + " %")

            return

        if accion == "AVANZAR":

            detener_camara()
            mover_motores((1, 1, 1, 1))
            return

        if accion == "RETROCEDER":

            detener_camara()
            mover_motores((-1, -1, -1, -1))
            return

        if accion == "GIRAR":

            detener_camara()

            if objetivo == -90:

                mover_motores((1, -1, -1, 1))

            elif objetivo == 90:

                mover_motores((-1, 1, 1, -1))

            else:

                parar_motores()
                mostrar("Giro pendiente de calibracion")

            return

        if movimiento:

            parar_motores()

        # Seguridad previa al movimiento
        movimientos = (
            "AVANZAR",
            "RETROCEDER",
            "GIRAR",
            "EXPLORAR",
            "SEGUIR",
            "SEGUIR_USUARIO",
            "VENIR",
            "CONTINUAR"
        )

        if accion in movimientos:

            estado_seguridad, distancia = lidar.consultar()

            if estado_seguridad != "DESPEJADO":

                york.recibir_orden("DETENER")

                detener_camara()

                etiqueta_estado.config(
                    text="BLOQUEADO",
                    fg="#ef4444"
                )

                etiqueta_objetivo.config(
                    text="Objetivo: Ninguno"
                )

                mostrar("MOVIMIENTO RECHAZADO")
                mostrar("LiDAR: " + estado_seguridad)

                try:
                    mostrar("ESP32: " + esp32.detener())
                except Exception as error:
                    mostrar("Error STOP: " + str(error))

                return

            mostrar("LiDAR: RADIO DESPEJADO")
            mostrar("Movimiento autorizado en simulacion")

        estado, objetivo_actual = york.recibir_orden(
            accion,
            objetivo
        )

        etiqueta_estado.config(text=estado)

        if objetivo_actual is None:
            objetivo_actual = "Ninguno"

        etiqueta_objetivo.config(
            text="Objetivo: {}".format(objetivo_actual)
        )

        mostrar("ACCION: " + accion)
        mostrar("ESTADO: " + estado)

        if esp32.conexion is not None:

            try:

                if accion == "DETENER":
                    mostrar("ESP32: " + str(esp32.detener()))

                elif estado == "SALUDANDO":
                    mostrar("ESP32: " + str(esp32.saludar()))

                elif estado == "LADRANDO":
                    mostrar("ESP32: " + str(esp32.ladrar()))

            except Exception as error:
                mostrar("Error ESP32: " + str(error))

        # Activar vision cuando sea necesaria

        if estado == "BUSCANDO":

            iniciar_camara()

        else:

            detener_camara()

    # =====================================
    # RECONOCIMIENTO DE VOZ
    # =====================================

    def leer_voz(proc):

        for linea in proc.stdout:

            mensajes.put(
                (proc, linea.strip())
            )

        proc.wait()
        mensajes.put((proc, None))

    def iniciar_york():

        nonlocal proceso, activo, red

        if activo:
            return

        if red is None:

            mostrar("Preparando inteligencia artificial...")

            ventana.update_idletasks()

            try:

                red = jetson_inference.detectNet(
                    "ssd-mobilenet-v2",
                    threshold=0.5
                )

                mostrar("Inteligencia artificial preparada")

            except Exception as error:

                mostrar("Error: " + str(error))
                return

        entorno = os.environ.copy()

        biblioteca = os.path.join(
            ruta,
            "librerias",
            "voz",
            "usr",
            "lib",
            "aarch64-linux-gnu"
        )

        anterior = entorno.get(
            "LD_LIBRARY_PATH", ""
        )

        entorno["LD_LIBRARY_PATH"] = biblioteca

        if anterior:

            entorno["LD_LIBRARY_PATH"] += ":" + anterior

        try:

            proceso = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    os.path.join(ruta, "prueba_voz.py")
                ],
                cwd=ruta,
                env=entorno,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                start_new_session=True
            )

        except OSError as error:

            messagebox.showerror(
                "Error", str(error)
            )

            return

        activo = True

        lidar.iniciar()

        try:
            if esp32.conectar():
                esp32.conexion.timeout = 0.1
                esp32.conexion.write_timeout = 0.1
                mostrar("ESP32 CONECTADA")
            else:
                mostrar("ESP32 NO DISPONIBLE")
        except Exception as error:
            mostrar("Error ESP32: " + str(error))

        mostrar("Iniciando ROS y LiDAR...")

        york.finalizar()

        etiqueta_estado.config(
            text="ESPERANDO",
            fg="#22c55e"
        )

        etiqueta_objetivo.config(
            text="Objetivo: Ninguno"
        )

        estado_voz.config(
            text="Iniciando microfono...",
            fg="#eab308"
        )

        hilo = threading.Thread(
            target=leer_voz,
            args=(proceso,),
            daemon=True
        )

        hilo.start()

        mostrar("Sistema YORK iniciado")

        boton_iniciar.config(state="disabled")

    # =====================================
    # DETENER SISTEMA
    # =====================================

    def detener_york():

        nonlocal proceso, activo

        activo = False

        parar_motores()

        try:
            esp32.cerrar()
        except Exception as error:
            mostrar("Error ESP32: " + str(error))

        lidar.detener()

        york.recibir_orden("DETENER")

        detener_camara()

        if proceso is not None:

            try:

                os.killpg(
                    proceso.pid,
                    signal.SIGINT
                )

                proceso.wait(timeout=2)

            except subprocess.TimeoutExpired:

                try:

                    os.killpg(
                        proceso.pid,
                        signal.SIGKILL
                    )

                except ProcessLookupError:

                    pass

                proceso.wait()

            except ProcessLookupError:

                pass

            proceso = None

        etiqueta_estado.config(
            text="DETENIDO",
            fg="#ef4444"
        )

        etiqueta_objetivo.config(
            text="Objetivo: Ninguno"
        )

        estado_voz.config(
            text="Microfono desactivado",
            fg="#eab308"
        )

        boton_iniciar.config(state="normal")

        mostrar("Sistema detenido")

    # =====================================
    # PROCESAMIENTO DE VISION
    # =====================================

    def procesar_camara():

        if camara is None:
            return

        correcto, frame = camara.read()

        if not correcto:

            mostrar("Error de camara")
            york.recibir_orden("DETENER")

            etiqueta_estado.config(
                text="DETENIDO",
                fg="#ef4444"
            )

            etiqueta_objetivo.config(
                text="Objetivo: Ninguno"
            )

            detener_camara()
            return

        frame = cv2.resize(
            frame,
            (ANCHO, ALTO)
        )

        rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        rgb = np.ascontiguousarray(rgb)

        gpu = jetson_utils.cudaFromNumpy(rgb)

        detecciones = red.Detect(
            gpu,
            overlay="none"
        )

        contador = 0

        for deteccion in detecciones:

            clase = red.GetClassDesc(
                deteccion.ClassID
            )

            if clase.lower() != "person":
                continue

            contador += 1

            x1 = max(0, int(deteccion.Left))
            y1 = max(0, int(deteccion.Top))

            x2 = min(
                ANCHO - 1,
                int(deteccion.Right)
            )

            y2 = min(
                ALTO - 1,
                int(deteccion.Bottom)
            )

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 255),
                2
            )

            cv2.putText(
                frame,
                "Persona",
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 255),
                2
            )

        personas_detectadas.config(
            text="Personas detectadas: {}".format(
                contador
            )
        )

        # Mostrar imagen

        imagen = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        imagen = ImageTk.PhotoImage(
            Image.fromarray(imagen)
        )

        pantalla.config(image=imagen)
        pantalla.image = imagen

    # =====================================
    # CICLO PRINCIPAL
    # =====================================

    def actualizar():

        nonlocal tarea

        while not mensajes.empty():

            origen, texto = mensajes.get()

            if origen is not proceso:
                continue

            if texto is None:

                detener_york()
                break

            if "Escuchando instrucciones" in texto:

                estado_voz.config(
                    text="YORK ESTA ESCUCHANDO",
                    fg="#22c55e"
                )

            elif texto.startswith("YORK escucho:"):

                mostrar(texto)

                orden = texto.split(":", 1)[1].strip()

                procesar_orden(orden)

        estado_lidar, distancia = lidar.consultar()

        if autorizado:

            if (
                not activo
                or time.monotonic() >= vence_autorizacion
                or not seguridad_movimiento()
            ):
                desarmar()
                mostrar("Autorizacion cancelada")

        color_lidar = "#ef4444"

        if estado_lidar == "DESPEJADO":
            color_lidar = "#22c55e"

        elif estado_lidar == "INICIANDO":
            color_lidar = "#eab308"

        etiqueta_lidar.config(
            text="LiDAR: " + estado_lidar,
            fg=color_lidar
        )

        if distancia is None:

            etiqueta_distancia.config(
                text="Distancia minima: --"
            )

        else:

            etiqueta_distancia.config(
                text="Distancia minima: {:.2f} m".format(
                    distancia
                )
            )

        if activo and camara is not None:

            try:

                procesar_camara()

            except Exception as error:

                mostrar("Error de vision: " + str(error))
                detener_york()

        # Limitar frecuencia de procesamiento

        tarea = ventana.after(
            150,
            actualizar
        )

    # =====================================
    # BOTONES
    # =====================================

    boton_autorizar = tk.Button(
        derecha,
        text="AUTORIZAR MOVIMIENTO",
        bg="#334155",
        fg="white",
        font=("Arial", 11, "bold"),
        command=autorizar_movimiento
    )

    boton_autorizar.pack(fill="x", pady=3)

    boton_iniciar = tk.Button(
        derecha,
        text="INICIAR YORK",
        bg="#166534",
        fg="white",
        font=("Arial", 13, "bold"),
        command=iniciar_york
    )

    boton_iniciar.pack(fill="x", pady=5)

    tk.Button(
        derecha,
        text="DETENER YORK",
        bg="#991b1b",
        fg="white",
        font=("Arial", 13, "bold"),
        command=detener_york
    ).pack(fill="x", pady=5)

    def cerrar():

        detener_york()

        if tarea is not None:

            ventana.after_cancel(tarea)

        ventana.destroy()

    tk.Button(
        derecha,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(fill="x", pady=5)

    ventana.protocol(
        "WM_DELETE_WINDOW",
        cerrar
    )

    actualizar()
