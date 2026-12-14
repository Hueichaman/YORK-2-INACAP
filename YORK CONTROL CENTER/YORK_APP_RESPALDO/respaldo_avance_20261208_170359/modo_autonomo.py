# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox
import os
import sys
import subprocess
from registro_personas import abrir_registro
import threading
import queue
import signal
import time
import tempfile
from PIL import Image, ImageTk


def abrir_autonomo(ventana_principal, diagnostico=False):

    ruta = os.path.dirname(os.path.abspath(__file__))

    proceso = None
    mensajes = queue.Queue()

    carpeta_monitor = tempfile.TemporaryDirectory(
        prefix="york_monitor_",
        dir="/dev/shm"
    )

    ruta_monitor = os.path.join(
        carpeta_monitor.name, "camara.jpg"
    )

    ultima_vista = 0

    deteniendo = False
    cerrar_pendiente = False
    inicio_parada = 0

    fondo = "#111827"
    panel = "#1e293b"
    verde = "#22c55e"
    amarillo = "#eab308"
    rojo = "#ef4444"

    # =====================================
    # VENTANA
    # =====================================

    anterior = getattr(
        ventana_principal, "ventana_autonoma", None
    )

    if anterior is not None and anterior.winfo_exists():

        anterior.lift()
        anterior.focus_force()
        return

    ventana = tk.Toplevel(ventana_principal)

    ventana_principal.ventana_autonoma = ventana

    ventana.title(
        "YORK - Diagnostico y pruebas"
        if diagnostico else
        "YORK - Modo autonomo V4.0"
    )
    ancho = min(1150, ventana.winfo_screenwidth() - 60)
    alto = min(850, ventana.winfo_screenheight() - 80)

    ventana.geometry("{}x{}".format(ancho, alto))
    ventana.minsize(650, 550)
    ventana.configure(bg=fondo)
    ventana.transient(ventana_principal)
    ventana.grab_set()

    tk.Label(
        ventana,
        text="DIAGNOSTICO Y PRUEBAS"
        if diagnostico else
        "YORK - MODO AUTONOMO",
        font=("Arial", 23, "bold"),
        bg=fondo,
        fg="white"
    ).pack(pady=(15, 5))

    tk.Label(
        ventana,
        text="V4.0 | Voz - Vision - LiDAR - ESP32",
        bg=fondo,
        fg="#94a3b8"
    ).pack(pady=5)

    # =====================================
    # ESTADOS DE LOS COMPONENTES
    # =====================================

    componentes = tk.Frame(ventana, bg=fondo)
    componentes.pack(fill="x", padx=20, pady=10)

    indicadores = {}

    def crear_indicador(nombre, fila, columna):

        tarjeta = tk.Frame(
            componentes,
            bg=panel
        )

        tarjeta.grid(
            row=fila,
            column=columna,
            sticky="nsew",
            padx=4,
            pady=4
        )

        tk.Label(
            tarjeta,
            text=nombre,
            font=("Arial", 12, "bold"),
            bg=panel,
            fg="white"
        ).pack(pady=(8, 3))

        etiqueta = tk.Label(
            tarjeta,
            text="EN ESPERA",
            bg=panel,
            fg=amarillo
        )

        etiqueta.pack(pady=(3, 8))

        indicadores[nombre] = etiqueta

    crear_indicador("ESP32 CFV2", 0, 0)
    crear_indicador("LiDAR de seguridad", 0, 1)
    crear_indicador("Hector y orientación", 2, 0)
    crear_indicador("Inteligencia artificial", 1, 0)
    crear_indicador("Reconocimiento de voz", 1, 1)

    componentes.columnconfigure(0, weight=1)
    componentes.columnconfigure(1, weight=1)

    def indicador(nombre, texto, color):

        indicadores[nombre].config(
            text=texto,
            fg=color
        )

    # =====================================
    # ESTADO GENERAL
    # =====================================

    estado = tk.Label(
        ventana,
        text="DETENIDO",
        font=("Arial", 23, "bold"),
        bg=fondo,
        fg=rojo
    )

    estado.pack(pady=5)

    objetivo = tk.Label(
        ventana,
        text="Objetivo: Ninguno",
        font=("Arial", 13),
        bg=fondo,
        fg="white"
    )

    objetivo.pack()

    movimiento = tk.Label(
        ventana,
        text="Movimiento solicitado: STOP",
        bg=fondo,
        fg=amarillo
    )

    movimiento.pack(pady=5)

    tk.Label(
        ventana,
        text="MOTORES SEGUN MODO SELECCIONADO",
        font=("Arial", 11, "bold"),
        bg=fondo,
        fg="#38bdf8"
    ).pack(pady=3)

    # =====================================
    # BOTONES
    # =====================================

    botones = tk.Frame(ventana, bg=fondo)
    botones.pack(side="bottom", fill="x", padx=20, pady=10)

    # =====================================
    # HISTORIAL
    # =====================================

    contenedor = tk.Frame(ventana, bg=panel)

    contenedor.pack(
        expand=True,
        fill="both",
        padx=20,
        pady=10
    )

    camara_panel = tk.Frame(
        contenedor,
        bg="#030712"
    )

    camara_panel.pack(
        side="left",
        fill="y",
        padx=5,
        pady=5
    )

    tk.Label(
        camara_panel,
        text="VISION EN TIEMPO REAL",
        bg="#030712",
        fg="#38bdf8",
        font=("Arial", 12, "bold")
    ).pack(pady=5)

    pantalla_camara = tk.Label(
        camara_panel,
        bg="black",
        fg="white"
    )

    pantalla_camara.pack(padx=5, pady=5)

    estado_camara = tk.Label(
        camara_panel,
        text="CAMARA EN ESPERA",
        bg="#030712",
        fg=amarillo
    )

    estado_camara.pack(pady=5)

    imagen_negra = ImageTk.PhotoImage(
        Image.new("RGB", (400, 300), "black")
    )

    pantalla_camara.config(image=imagen_negra)

    def actualizar_camara():

        nonlocal ultima_vista

        try:

            fecha = os.path.getmtime(ruta_monitor)

            if (
                proceso is None
                or time.time() - fecha > 1.0
            ):
                raise OSError("Sin imagen reciente")

            if fecha != ultima_vista:

                with Image.open(ruta_monitor) as imagen:

                    imagen = imagen.convert("RGB")
                    imagen = imagen.resize((400, 300))

                    foto = ImageTk.PhotoImage(imagen)

                pantalla_camara.config(image=foto)
                pantalla_camara.image = foto

                ultima_vista = fecha

            estado_camara.config(
                text="CAMARA ACTIVA",
                fg=verde
            )

        except (OSError, ValueError):

            pantalla_camara.config(image=imagen_negra)

            estado_camara.config(
                text="CAMARA EN ESPERA",
                fg=amarillo
            )

            ultima_vista = 0

    barra = tk.Scrollbar(contenedor)
    barra.pack(side="right", fill="y")

    historial = tk.Text(
        contenedor,
        bg="#030712",
        fg="white",
        font=("Courier", 10),
        state="disabled",
        wrap="word",
        yscrollcommand=barra.set
    )

    historial.pack(
        expand=True,
        fill="both"
    )

    barra.config(command=historial.yview)

    def mostrar(texto):

        historial.config(state="normal")
        historial.insert(tk.END, texto + "\n")

        if int(historial.index("end-1c").split(".")[0]) > 1500:
            historial.delete("1.0", "500.0")

        historial.see(tk.END)
        historial.config(state="disabled")

    # =====================================
    # LEER PROGRAMA PRINCIPAL
    # =====================================

    def leer_programa(proc):

        try:

            for linea in proc.stdout:

                mensajes.put(
                    (proc, linea.strip())
                )

        finally:

            proc.wait()

            mensajes.put((proc, None))

    # =====================================
    # INICIAR YORK
    # =====================================

    def iniciar_york(modo="simulacion"):

        nonlocal proceso, deteniendo

        if proceso is not None:
            return

        servicio = subprocess.run(
            ["systemctl", "is-active", "--quiet", "york.service"]
        )

        if servicio.returncode == 0:

            messagebox.showwarning(
                "YORK",
                "El servicio YORK esta activo. "
                "Detenlo antes de iniciar la aplicacion."
            )

            return

        existentes = subprocess.run(
            [
                "pgrep",
                "-f",
                "[p]ython.*(york_continuo|york_autonomo|"
                "reconocimiento_facial|prueba_voz)[.]py"
            ],
            stdout=subprocess.PIPE
        )

        if existentes.returncode != 1:

            messagebox.showwarning(
                "YORK",
                "Comprueba que no haya otro programa YORK activo."
            )

            return

        for nombre in indicadores:

            indicador(nombre, "INICIANDO", amarillo)

        estado.config(
            text="INICIANDO YORK",
            fg=amarillo
        )

        deteniendo = False

        argumentos = [
            sys.executable,
            "-u",
            os.path.join(ruta, "york_continuo.py")
        ]

        if modo != "simulacion":

            permiso = messagebox.askyesno(
                "Prueba de motores",
                "Confirma que las cuatro ruedas estan levantadas "
                "y el corte de alimentacion esta accesible."
            )

            if not permiso:
                return

            if modo == "voz":
                argumentos.append("--prueba-motores")

            elif modo == "seguimiento":
                argumentos.append("--prueba-seguimiento")

            elif modo == "autonomo":
                argumentos.append("--autonomo")

        try:

            proceso = subprocess.Popen(
                argumentos,
                cwd=ruta,
                env=dict(
                    os.environ,
                    YORK_MONITOR=ruta_monitor
                ),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                start_new_session=True
            )

        except OSError as error:

            mostrar("ERROR: " + str(error))

            estado.config(
                text="ERROR DE INICIO",
                fg=rojo
            )

            return

        if modo != "simulacion":
            proceso.stdin.write("SI" + chr(10))
            proceso.stdin.flush()

        boton_voz.config(state="disabled")
        boton_seguimiento.config(state="disabled")

        boton_iniciar.config(state="disabled")
        boton_detener.config(state="normal")
        boton_registro.config(state="normal")
        boton_recargar.config(state="normal")

        hilo = threading.Thread(
            target=leer_programa,
            args=(proceso,),
            daemon=True
        )

        hilo.start()

        mostrar("Iniciando sistema integrado...")

    # =====================================
    # DETENER YORK
    # =====================================

    def detener_york():

        nonlocal deteniendo, inicio_parada

        if proceso is None or deteniendo:
            return

        deteniendo = True
        inicio_parada = time.monotonic()

        estado.config(
            text="DETENIENDO YORK",
            fg=amarillo
        )

        boton_detener.config(state="disabled")

        try:

            os.killpg(
                proceso.pid,
                signal.SIGINT
            )

        except ProcessLookupError:

            pass

        mostrar("Cierre solicitado")

    # =====================================
    # INTERPRETAR MENSAJES
    # =====================================

    def orden_registro(comando):
        if proceso is None or deteniendo:
            return
        try:
            proceso.stdin.write(comando + chr(10))
            proceso.stdin.flush()
            boton_registro.config(state="disabled")
            boton_recargar.config(state="disabled")
        except (OSError, ValueError):
            mostrar("No se pudo comunicar con YORK")

    def procesar(texto):

        mostrar(texto)
        if texto == "[YORK] REGISTRO DISPONIBLE":
            try:
                abrir_registro(ventana, al_cerrar=lambda: orden_registro("RECARGAR_USUARIOS"))
            except Exception as error:
                mostrar("ERROR REGISTRO: " + str(error))
                orden_registro("RECARGAR_USUARIOS")
        elif texto.startswith(("[YORK] REGISTRO RECHAZADO", "[YORK] USUARIOS RECARGADOS",
                               "[YORK] ERROR RECARGA USUARIOS")):
            boton_registro.config(state="normal")
            boton_recargar.config(state="normal")

        if "ESP32 CONECTADA" in texto:

            indicador(
                "ESP32 CFV2", "CONECTADA", verde
            )

        elif texto.startswith("[YORK] LIDAR SEGURIDAD: "):
            estado_lidar = texto.split(": ", 1)[1]
            indicador(
                "LiDAR de seguridad", estado_lidar,
                verde if estado_lidar == "DESPEJADO" else amarillo
            )

        elif texto.startswith("[YORK] HECTOR: "):
            estado_slam = texto.split(": ", 1)[1]
            indicador(
                "Hector y orientación", estado_slam.split(" - ", 1)[0],
                verde if estado_slam == "ORIENTACION DISPONIBLE" else amarillo
            )

        elif "INTELIGENCIA ARTIFICIAL LISTA" in texto:

            indicador(
                "Inteligencia artificial",
                "PREPARADA",
                verde
            )

        elif texto == "[YORK] YORK LISTO":

            indicador(
                "Reconocimiento de voz",
                "ESCUCHANDO",
                verde
            )

            estado.config(
                text="ESPERANDO INSTRUCCIONES",
                fg=verde
            )

        elif texto.startswith("[YORK] BUSCANDO: "):

            objetivo.config(text="Objetivo: " + texto.split(": ", 1)[1])

            estado.config(
                text="BUSCANDO PERSONA",
                fg=amarillo
            )

        elif texto.startswith("[YORK] PERSONA IDENTIFICADA: "):

            objetivo.config(text="Objetivo: " + texto.split(": ", 1)[1])
            estado.config(
                text="PERSONA IDENTIFICADA",
                fg=verde
            )

        elif texto == "[YORK] PERSONA PERDIDA DE VISTA":

            estado.config(
                text="PERSONA PERDIDA",
                fg=amarillo
            )

        elif texto.startswith(("[SUPERVISOR]", "[SUPERVISOR FISICO]")):

            orden = texto.split("]", 1)[1].strip()

            movimiento.config(
                text="Movimiento solicitado: " + orden,
                fg=verde if "AUTORIZADO" in orden else amarillo
            )

        elif "PRUEBA CANCELADA" in texto:

            objetivo.config(text="Objetivo: Ninguno")

            estado.config(
                text="SEGUIMIENTO CANCELADO",
                fg=amarillo
            )

        elif "SEGUIMIENTO CANCELADO" in texto:

            objetivo.config(text="Objetivo: Ninguno")

            estado.config(
                text="ESPERANDO INSTRUCCIONES",
                fg=verde
            )

            movimiento.config(
                text="Movimiento solicitado: STOP"
            )

        elif "PROCESO DE VISION FINALIZADO" in texto:

            indicador(
                "Inteligencia artificial",
                "DESCONECTADA",
                rojo
            )

        elif "RECONOCIMIENTO DE VOZ DESCONECTADO" in texto:

            indicador(
                "Reconocimiento de voz",
                "DESCONECTADO",
                rojo
            )

    # =====================================
    # CERRAR VENTANA
    # =====================================

    protocolo_anterior = ventana_principal.protocol(
        "WM_DELETE_WINDOW"
    )

    def destruir_ventana():

        if protocolo_anterior:

            ventana_principal.protocol(
                "WM_DELETE_WINDOW",
                protocolo_anterior
            )

        else:

            ventana_principal.protocol(
                "WM_DELETE_WINDOW",
                ventana_principal.destroy
            )

        carpeta_monitor.cleanup()

        ventana_principal.ventana_autonoma = None

        ventana.grab_release()
        ventana.destroy()

    def cerrar():

        nonlocal cerrar_pendiente

        cerrar_pendiente = True

        if proceso is not None:

            detener_york()

        else:

            destruir_ventana()

    # =====================================
    # ACTUALIZACION DE INTERFAZ
    # =====================================

    def actualizar():

        nonlocal proceso, deteniendo

        for _ in range(100):

            try:

                origen, texto = mensajes.get_nowait()

            except queue.Empty:

                break

            if origen is not proceso:
                continue

            if texto is None:

                mostrar(
                    "Proceso finalizado. Codigo: "
                    + str(origen.returncode)
                )

                proceso = None
                deteniendo = False

                estado.config(
                    text="DETENIDO",
                    fg=rojo
                )

                objetivo.config(text="Objetivo: Ninguno")

                movimiento.config(
                    text="Movimiento solicitado: STOP"
                )

                for nombre in indicadores:

                    indicador(nombre, "EN ESPERA", amarillo)

                boton_iniciar.config(state="normal")
                boton_voz.config(state="normal")
                boton_seguimiento.config(state="normal")
                boton_detener.config(state="disabled")
                boton_registro.config(state="disabled")
                boton_recargar.config(state="disabled")

                if cerrar_pendiente:

                    destruir_ventana()
                    return

            else:

                procesar(texto)

        if deteniendo and proceso is not None:

            if time.monotonic() - inicio_parada > 15:

                estado.config(
                    text="CIERRE NO CONFIRMADO",
                    fg=rojo
                )

        actualizar_camara()

        ventana.after(100, actualizar)

    # =====================================
    # CONTROLES
    # =====================================

    boton_iniciar = tk.Button(
        botones,
        text="INICIAR SIMULACION"
        if diagnostico else
        "INICIAR YORK",
        font=("Arial", 13, "bold"),
        bg="#166534",
        fg="white",
        command=lambda: iniciar_york(
            "simulacion" if diagnostico else "autonomo"
        )
    )

    boton_iniciar.pack(fill="x", pady=4)

    boton_voz = tk.Button(
        botones,
        text="PRUEBA FISICA - CONTROL POR VOZ",
        bg="#1d4ed8",
        fg="white",
        font=("Arial", 12, "bold"),
        command=lambda: iniciar_york("voz")
    )

    if diagnostico:
        boton_voz.pack(fill="x", pady=4)

    boton_seguimiento = tk.Button(
        botones,
        text="PRUEBA FISICA - SEGUIMIENTO",
        bg="#92400e",
        fg="white",
        font=("Arial", 12, "bold"),
        command=lambda: iniciar_york("seguimiento")
    )

    if diagnostico:
        boton_seguimiento.pack(fill="x", pady=4)


    boton_detener = tk.Button(
        botones,
        text="DETENER YORK",
        font=("Arial", 13, "bold"),
        bg="#991b1b",
        fg="white",
        state="disabled",
        command=detener_york
    )

    boton_detener.pack(fill="x", pady=4)
    boton_registro = tk.Button(
        botones, text="GESTIONAR USUARIOS", state="disabled",
        command=lambda: orden_registro("ABRIR_REGISTRO")
    )
    boton_registro.pack(fill="x", pady=4)
    boton_recargar = tk.Button(
        botones, text="RECARGAR USUARIOS", state="disabled",
        command=lambda: orden_registro("RECARGAR_USUARIOS")
    )
    boton_recargar.pack(fill="x", pady=4)

    tk.Button(
        botones,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(fill="x", pady=4)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    ventana_principal.protocol(
        "WM_DELETE_WINDOW",
        cerrar
    )

    mostrar("YORK CONTROL CENTER V4.0")
    mostrar("Esperando inicio del sistema")

    actualizar()
