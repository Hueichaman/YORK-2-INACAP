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


def abrir_autonomo(ventana_principal, diagnostico=False, panel_especial=None, desde_voz=False):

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
    tarea_actualizacion = None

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
        "YORK - Modo Control General V4.0"
    )
    ancho = min(1440, ventana.winfo_screenwidth() - 40)
    alto = min(950, ventana.winfo_screenheight() - 50)

    ventana.geometry("{}x{}".format(ancho, alto))
    ventana.minsize(
        min(650, max(460, ventana.winfo_screenwidth() - 20)),
        min(520, max(380, ventana.winfo_screenheight() - 50))
    )
    ventana.configure(bg=fondo)
    ventana.resizable(True, True)
    ventana.update_idletasks()
    ventana.deiconify()
    ventana.wait_visibility()
    ventana.grab_set()
    ventana.columnconfigure(0, weight=1)
    ventana.rowconfigure(1, weight=1)

    cabecera = tk.Frame(ventana, bg=fondo)
    cabecera.grid(row=0, column=0, sticky="ew", padx=12, pady=(9, 4))
    tk.Label(
        cabecera,
        text=(
            "Diagnóstico y pruebas" if diagnostico
            else "Seguimiento de personas"
            if panel_especial == "seguimiento"
            else "Control por voz"
            if panel_especial == "voz"
            else "Modo Control General"
        ),
        font=("Arial", 17, "bold"), bg=fondo, fg="white"
    ).pack(anchor="w")
    componentes = tk.Frame(cabecera, bg=fondo)
    componentes.pack(fill="x", pady=(5, 4))
    indicadores = {}

    nombres_componentes = (
        "ESP32 CFV2", "LiDAR de seguridad", "Hector y orientación",
        "Inteligencia artificial", "Reconocimiento de voz"
    )
    tarjetas = []
    for nombre in nombres_componentes:
        tarjeta = tk.Frame(componentes, bg=panel)
        tk.Label(tarjeta, text={
                "ESP32 CFV2": "Placa de control",
                "LiDAR de seguridad": "Detección de obstáculos",
                "Hector y orientación": "Orientación y mapeo",
                "Hector y orientacion": "Orientación y mapeo"
            }.get(nombre, nombre), bg=panel, fg="#cbd5e1").pack(pady=(4, 0))
        etiqueta = tk.Label(tarjeta, text="EN ESPERA", bg=panel, fg=amarillo)
        etiqueta.pack(pady=(0, 4))
        tarjetas.append(tarjeta)
        indicadores[nombre] = etiqueta

    columnas_componentes = 0

    def adaptar_indicadores(evento):
        nonlocal columnas_componentes
        columnas = 5 if evento.width >= 860 else 3
        if columnas == columnas_componentes:
            return
        columnas_componentes = columnas
        for i in range(5):
            componentes.columnconfigure(i, weight=int(i < columnas), uniform="indicadores")
        for i, tarjeta in enumerate(tarjetas):
            fila, columna = divmod(i, columnas)
            tarjeta.grid(row=fila, column=columna, sticky="nsew", padx=2, pady=2)

    componentes.bind("<Configure>", adaptar_indicadores)


    def indicador(nombre, texto, color):
        indicadores[nombre].config(text=texto, fg=color)

    resumen = tk.Frame(cabecera, bg=fondo)
    resumen.pack(fill="x")
    estado = tk.Label(resumen, text="DETENIDO", font=("Arial", 12, "bold"), bg=fondo, fg=rojo)
    objetivo = tk.Label(resumen, text="Objetivo: Ninguno", bg=fondo, fg="white")
    fps = tk.Label(resumen, text="FPS: —", bg=fondo, fg="#38bdf8")
    estado.grid(row=0, column=0, sticky="w")
    objetivo.grid(row=0, column=1, sticky="w", padx=12)
    fps.grid(row=0, column=2, sticky="e")
    resumen.columnconfigure(2, weight=1)
    movimiento = tk.Label(
        resumen, text="Movimiento solicitado: STOP", bg=fondo, fg=amarillo
    )
    movimiento.grid(row=1, column=0, columnspan=3, sticky="w")

    contenedor = tk.Frame(ventana, bg=fondo)
    contenedor.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)
    contenedor.columnconfigure(0, weight=3, uniform="centro")
    contenedor.columnconfigure(1, weight=2, uniform="centro")
    contenedor.rowconfigure(0, weight=1)

    camara_panel = tk.Frame(contenedor, bg="#030712")
    camara_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
    camara_panel.columnconfigure(0, weight=1)
    camara_panel.rowconfigure(0, weight=1)
    pantalla_camara = tk.Canvas(
        camara_panel, width=1, height=1, bg="#030712", highlightthickness=0
    )
    pantalla_camara.grid(row=0, column=0, sticky="nsew")
    figura = pantalla_camara.create_image(0, 0, anchor="center")
    estado_camara = tk.Label(camara_panel, text="Cámara en espera", bg="#030712", fg=amarillo)
    estado_camara.grid(row=1, column=0, pady=3)

    original = None
    tamano_vista = None
    ultima_camara_activa = False

    def actualizar_camara():
        nonlocal ultima_vista, original, tamano_vista, ultima_camara_activa
        try:
            fecha = os.path.getmtime(ruta_monitor)
            activa = proceso is not None and time.time() - fecha <= 1.0
        except OSError:
            activa = False

        if not activa:
            if ultima_camara_activa:
                pantalla_camara.itemconfigure(figura, image="")
                pantalla_camara.image = None
                original = None
                ultima_vista = 0
                estado_camara.config(text="Cámara en espera", fg=amarillo)
            ultima_camara_activa = False
            return

        ancho_area = pantalla_camara.winfo_width()
        alto_area = pantalla_camara.winfo_height()
        if min(ancho_area, alto_area) < 2:
            return
        area = ancho_area, alto_area
        nueva = fecha != ultima_vista
        if nueva:
            try:
                with Image.open(ruta_monitor) as imagen:
                    original = imagen.convert("RGB")
            except (OSError, ValueError):
                return
        if original is not None and (nueva or area != tamano_vista):
            escala = min(ancho_area / original.width, alto_area / original.height)
            tamano = max(1, int(original.width * escala)), max(1, int(original.height * escala))
            foto = ImageTk.PhotoImage(original.resize(tamano, Image.BILINEAR))
            pantalla_camara.coords(figura, ancho_area / 2, alto_area / 2)
            pantalla_camara.itemconfigure(figura, image=foto)
            pantalla_camara.image = foto
            ultima_vista = fecha
            tamano_vista = area
        if not ultima_camara_activa:
            estado_camara.config(text="Cámara activa", fg=verde)
            ultima_camara_activa = True

    actividad = tk.Frame(contenedor, bg=panel)
    actividad.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
    cabecera_actividad = tk.Frame(actividad, bg=panel)
    cabecera_actividad.pack(fill="x", padx=6, pady=4)

    titulo_actividad = tk.Label(
        cabecera_actividad,
        text="Actividad de YORK",
        bg=panel,
        fg="white",
        font=("Arial", 11, "bold")
    )
    titulo_actividad.pack(side="left")

    # VENTANA DE MAPA INDEPENDIENTE

    if not diagnostico and panel_especial != "seguimiento":

        try:

            from mapa_ventana_york import VentanaMapaYork

            mapa_ventana = VentanaMapaYork(
                ventana,
                cabecera_actividad,
                lambda: proceso,
                carpeta_monitor.name
            )

        except Exception as error:

            print("MAPA NO DISPONIBLE:",error)

    barra = tk.Scrollbar(actividad)
    barra.pack(side="right", fill="y")
    historial = tk.Text(
        actividad, width=1, height=1, bg="#030712", fg="white",
        font=("Courier", 10), state="disabled", wrap="word", yscrollcommand=barra.set
    )
    historial.pack(expand=True, fill="both")
    barra.config(command=historial.yview)




    botones = tk.Frame(ventana, bg=fondo)
    botones.grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 9))
    for columna in range(2):
        botones.columnconfigure(columna, weight=1, uniform="botones")

    from collections import deque

    eventos_usuario = deque(maxlen=200)
    eventos_tecnicos = deque(maxlen=2000)
    ultimos_eventos = {}
    vista_tecnica = False
    ultimo_texto = None
    ultimo_instante = 0.0

    historial.tag_configure("correcto", foreground="#22c55e")
    historial.tag_configure("orden", foreground="#38bdf8")
    historial.tag_configure("advertencia", foreground="#facc15")
    historial.tag_configure("error", foreground="#f87171")
    historial.tag_configure("normal", foreground="#94a3b8")
    historial.tag_configure("hora", foreground="#64748b")

    def color_evento(texto):
        t = texto.lower()

        if any(p in t for p in (
            "alerta", "error", "fallo", "desconect",
            "critica", "perdida de vista",
            "inhibido", "bloqueado por seguridad"
        )):
            return "error"

        if "orden recibida" in t:
            return "orden"

        if any(p in t for p in (
            "obstaculo", "buscando", "busqueda",
            "retrasado", "verificando",
            "confirmando", "demasiado cerca",
            "bloqueado", "detenido", "cancelado"
        )):
            return "advertencia"

        if any(p in t for p in (
            "preparado", "reconocida", "recuperada",
            "seguimiento corporal",
            "identidad conservada", "despejado",
            "avanzando", "manteniendo distancia"
        )):
            return "correcto"

        return "normal"

    def insertar_coloreado(texto):
        etiqueta = color_evento(texto)

        if len(texto) >= 10 and texto[2] == ":" and texto[5] == ":":
            historial.insert(tk.END, texto[:10], "hora")
            historial.insert(tk.END, texto[10:] + "\n", etiqueta)
        else:
            historial.insert(tk.END, texto + "\n", etiqueta)

    def agregar_linea(texto):
        al_final = historial.yview()[1] >= 0.999
        historial.config(state="normal")
        insertar_coloreado(texto)

        if int(historial.index("end-1c").split(".")[0]) > 2000:
            historial.delete("1.0", "200.0")

        if al_final:
            historial.see(tk.END)

        historial.config(state="disabled")

    def registrar_tecnico(texto):

        if "[AUDIO]" in texto or "DIAGNOSTICO PARADA:" in texto:
            from pathlib import Path
            try:
                with (Path.home() / "york_audio.log").open("a") as archivo:
                    archivo.write(
                        time.strftime("%H:%M:%S") + " " + texto + "\n"
                    )
            except OSError:
                pass

        if "[TRACKING]" in texto:
            from pathlib import Path
            try:
                with (Path.home() / "york_tracking.log").open("a") as archivo:
                    archivo.write(time.strftime("%H:%M:%S") + " " + texto + "\n")
            except OSError:
                pass

        linea = time.strftime("%H:%M:%S") + "  " + texto
        eventos_tecnicos.append(linea)

        if vista_tecnica:
            agregar_linea(linea)

    def traducir_movimiento(orden):
        traducciones = {
            "INICIANDO BUSQUEDA": "Iniciando busqueda de la persona",
            "ANALIZANDO IMAGEN": "Analizando imagen",
            "ESPERANDO PERSONA": "Esperando a la persona",
            "WATCHDOG VISION": "Procesamiento de camara retrasado",
            "PERSONA NO IDENTIFICADA": "Verificando identidad",
            "RECONFIRMANDO OBJETIVO": "Confirmando nuevamente la identidad",
            "BLOQUEADO POR LIDAR": "Obstaculo detectado",
            "MANTENER POSICION": "Manteniendo distancia",
            "SIN DATOS DE VISION": "Esperando imagen de la camara",
            "SEGUIMIENTO INACTIVO": "Esperando instrucciones",
            "CONTROL INHIBIDO": "Movimiento bloqueado por seguridad",
            "STOP - MUY CERCA": "Persona demasiado cerca",
            "FALLO MOTOR": "Fallo de comunicacion con motores",
            "ERROR DE VISION": "Error del sistema de vision",
            "VOZ DESCONECTADA": "Reconocimiento de voz desconectado",
            "BUSCANDO PERSONA": "Buscando a la persona",
            "GIRAR DERECHA": "Girando a la derecha",
            "GIRAR IZQUIERDA": "Girando a la izquierda",
            "AVANZAR": "Avanzando"
        }

        for clave, valor in traducciones.items():
            if clave in orden:
                return valor

        return orden

    def mostrar(texto):
        nonlocal ultimo_texto, ultimo_instante

        ahora = time.monotonic()

        if texto == ultimo_texto and ahora - ultimo_instante < 0.2:
            return

        ultimo_texto = texto
        ultimo_instante = ahora

        mensaje = None
        supervisor = texto.startswith(
            ("[SUPERVISOR]", "[SUPERVISOR FISICO]")
        )

        if supervisor:
            orden = texto.split("]", 1)[1].strip()
            mensaje = traducir_movimiento(orden)

            # Evitar llenar el historial con estados repetitivos.
            if ahora - ultimos_eventos.get(mensaje, -1000) < 5:
                return

            ultimos_eventos[mensaje] = ahora

        elif texto == "[YORK] YORK LISTO":
            mensaje = "YORK preparado. Esperando instrucciones."

        elif "DIAGNOSTICO PARADA: AUDIO | " in texto:

            razon = texto.split(
                "DIAGNOSTICO PARADA: AUDIO | ", 1
            )[1].split(" | ", 1)[0]

            mensaje = "ALERTA: Parada por seguridad de audio - " + razon

        elif "DIAGNOSTICO PARADA: VOZ | " in texto and " | frase=" in texto:

            frase = texto.split(" | frase=", 1)[1]
            mensaje = "Orden recibida: " + frase

        elif texto == "[YORK] INSTRUCCION: york para":

            return

        elif texto.startswith("[YORK] INSTRUCCION: "):
            mensaje = "Orden recibida: " + texto.split(": ", 1)[1]

        elif texto.startswith("[YORK] PERSONA IDENTIFICADA: "):
            mensaje = "Persona reconocida: " + texto.split(": ", 1)[1]

        elif texto.startswith("[YORK] BUSCANDO: "):
            mensaje = "Buscando a " + texto.split(": ", 1)[1]

        elif texto == "[YORK] PERSONA PERDIDA DE VISTA":
            mensaje = "Persona perdida de vista"

        elif "SEGUIMIENTO CANCELADO" in texto:
            mensaje = "Seguimiento detenido: " + texto.split(
                "SEGUIMIENTO CANCELADO", 1
            )[1].lstrip(": ")

        elif texto == "[YORK] HECTOR: INICIANDO":
            mensaje = "Preparando orientacion"

        elif texto == "[YORK] HECTOR: ORIENTACION DISPONIBLE":
            mensaje = "Orientacion disponible"

        elif texto.startswith("[YORK] HECTOR: SIN ORIENTACION"):
            mensaje = "Advertencia: Orientacion no disponible"

        elif texto.startswith("[YORK] HECTOR: APAGADO"):
            mensaje = "Sistema de orientacion detenido"

        elif texto.startswith("[YORK] GIRO PENDIENTE:"):
            mensaje = "Preparando orientacion para girar"

        elif texto.startswith("[YORK] GIRO CANCELADO:"):
            mensaje = texto.replace("[YORK] ", "")

        elif texto.startswith("[YORK] GIRO SOLICITADO:"):
            mensaje = texto.replace("[YORK] ", "")

        elif texto.startswith("[YORK] BLOQUEADO: SIN ORIENTACION"):
            mensaje = "Giro bloqueado. Espera la orientacion y repite la orden"

        elif texto.startswith("[YORK] BLOQUEADO:"):
            mensaje = texto.replace("[YORK] ", "")

        elif texto.startswith("[YORK] MOVIMIENTO SOLICITADO:"):
            mensaje = texto.replace("[YORK] ", "")

        elif texto == "[YORK] MOTORES DESHABILITADOS":
            mensaje = "Advertencia: Motores deshabilitados"

        elif texto.startswith("[YORK] LIDAR SEGURIDAD: "):
            valor = texto.split(": ", 1)[1]
            estados_lidar = {
                "INICIANDO": "Iniciando LiDAR",
                "SIN DATOS": "Esperando datos del LiDAR",
                "BLOQUEADO": "Obstaculo detectado",
                "DESPEJADO": "Zona despejada"
            }

            mensaje = estados_lidar.get(
                valor, "Seguridad LiDAR: " + valor
            )

            if ultimos_eventos.get("estado_lidar") == valor:
                return

            ultimos_eventos["estado_lidar"] = valor

        elif "INTELIGENCIA ARTIFICIAL LISTA" in texto:
            mensaje = "Sistema de vision preparado"

        elif "DESCONEXION CRITICA" in texto:
            mensaje = "ALERTA: " + texto.replace("[YORK] ", "")

        elif "CONTROL INHIBIDO" in texto:
            mensaje = "Sistema bloqueado por seguridad"

        elif "IDENTIDAD CONSERVADA TEMPORALMENTE" in texto:
            mensaje = "Seguimiento corporal temporal"

            if ahora - ultimos_eventos.get(mensaje, -1000) < 10:
                return

            ultimos_eventos[mensaje] = ahora

        elif "PROCESO DE VISION FINALIZADO" in texto:
            mensaje = "ALERTA: Sistema de vision desconectado"

        elif "RECONOCIMIENTO DE VOZ DESCONECTADO" in texto:
            mensaje = "ALERTA: Reconocimiento de voz desconectado"

        elif texto.startswith("[YORK]") and any(
            palabra in texto for palabra in (
                "FALLO", "ERROR", "RECHAZADO", "CANCELADA"
            )
        ) and not any(
            etiqueta in texto for etiqueta in (
                "[AUDIO]", "[CAMARA]", "[TIEMPOS"
            )
        ):
            mensaje = texto.replace("[YORK] ", "")

        elif not texto.startswith("["):
            mensaje = texto

        if mensaje is None:
            return

        linea = time.strftime("%H:%M:%S") + "  " + mensaje
        # YORK_HISTORIAL_LIMPIO
        ocultar = (
            "STOP | PAUSA TEMPORAL TRACKID",
            "STOP | BUSCANDO TRACKID",
            "STOP | GIRO - ANALIZANDO",
            "STOP | DISTANCIA - REEVALUANDO",
            "STOP | ESPERANDO IMAGEN TRAS AVISO",
        )
        contenido = linea[10:].strip().upper()
        if contenido not in ocultar:
            if contenido == "MANTENIENDO DISTANCIA":
                if eventos_usuario and eventos_usuario[-1][10:].strip().upper() == contenido:
                    return
        else:
            return
        eventos_usuario.append(linea)

        if not vista_tecnica:
            agregar_linea(linea)

    def alternar_actividad():
        nonlocal vista_tecnica

        vista_tecnica = not vista_tecnica

        titulo_actividad.config(
            text="Diagnostico tecnico"
            if vista_tecnica else "Actividad de YORK"
        )

        boton_diagnostico.config(
            text="Vista normal"
            if vista_tecnica else "Diagnostico"
        )

        historial.config(state="normal")
        historial.delete("1.0", tk.END)

        datos = eventos_tecnicos if vista_tecnica else eventos_usuario

        for linea in datos:
            insertar_coloreado(linea)

        historial.see(tk.END)
        historial.config(state="disabled")

    boton_diagnostico = tk.Button(
        cabecera_actividad,
        text="Diagnostico",
        command=alternar_actividad,
        bg="#334155",
        fg="white",
        font=("Arial", 9)
    )

    boton_diagnostico.pack(side="right")

    # =====================================
    # LEER PROGRAMA PRINCIPAL
    # =====================================

    carga = {"ventana": None, "lista": False}

    def carga_iniciar():

        import tkinter as tk
        from tkinter import ttk
        import time

        anterior = carga["ventana"]

        if anterior is not None and anterior.winfo_exists():
            anterior.destroy()

        dialogo = tk.Toplevel(estado.winfo_toplevel())
        dialogo.title("Inicializando YORK")
        dialogo.geometry("460x260")
        dialogo.configure(bg="#111827")
        dialogo.resizable(False, False)
        dialogo.transient(estado.winfo_toplevel())

        carga["ventana"] = dialogo
        carga["lista"] = False

        inicio = time.monotonic()

        tk.Label(
            dialogo,
            text="YORK",
            bg="#111827",
            fg="#38bdf8",
            font=("Arial", 26, "bold")
        ).pack(pady=(18, 4))

        mensaje = tk.Label(
            dialogo,
            text="Inicializando componentes...",
            bg="#111827",
            fg="white",
            font=("Arial", 12),
            wraplength=420
        )
        mensaje.pack(pady=10)

        barra = ttk.Progressbar(
            dialogo,
            mode="indeterminate",
            length=400,
            maximum=100
        )
        barra.pack(pady=8)
        barra.start(20)

        tiempo = tk.Label(
            dialogo,
            bg="#111827",
            fg="#94a3b8"
        )
        tiempo.pack(pady=5)

        tk.Button(
            dialogo,
            text="Ocultar",
            command=dialogo.destroy
        ).pack(pady=8)

        carga["mensaje"] = mensaje
        carga["barra"] = barra

        def actualizar_carga():

            if not dialogo.winfo_exists():
                return

            if carga["lista"]:
                return

            segundos = int(time.monotonic() - inicio)

            tiempo.config(
                text="Tiempo transcurrido: {} s".format(segundos)
            )

            if proceso is None or proceso.poll() is not None:

                barra.stop()
                mensaje.config(
                    text="No se pudo completar la inicializacion",
                    fg="#ef4444"
                )
                return

            dialogo.after(250, actualizar_carga)

        dialogo.after(250, actualizar_carga)

    def carga_hito(hito):

        dialogo = carga["ventana"]

        if dialogo is None or not dialogo.winfo_exists():
            return

        if hito == "IA":

            carga["mensaje"].config(
                text="IA preparada. Esperando al sistema..."
            )

        elif hito == "LISTO":

            carga["lista"] = True

            carga["barra"].stop()
            carga["barra"].config(
                mode="determinate",
                value=100
            )

            carga["mensaje"].config(
                text="YORK LISTO - 100%",
                fg="#22c55e"
            )

            dialogo.after(1200, dialogo.destroy)

    cambio_manual = {
        "pedido": False,
        "apagado": False,
        "correcto": False
    }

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
            os.path.join(ruta, '/home/robot-york/Desktop/YORK CONTROL CENTER/YORK_APP/york_continuo.py')
        ]

        if modo != "simulacion":

            if not diagnostico and modo in ("autonomo", "seguimiento"):
                permiso = True
            else:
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

            try:
                carga_iniciar()
            except Exception as error:
                print("[CARGA] ERROR:", error)

            proceso = subprocess.Popen(
                argumentos + (
                    ["--panel-seguimiento"]
                    if panel_especial == "seguimiento"
                    else ["--panel-voz"]
                    if panel_especial == "voz"
                    else []
                ),
                cwd=ruta,
                env=dict(
                    os.environ,
                    YORK_MONITOR=ruta_monitor,
                    YORK_CORPORAL_PRUEBA=(
                        "1" if modo == "simulacion" else "0"
                    )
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


    carga_registro = {"win": None}

    def carga_registro_cerrar():

        dialogo = carga_registro["win"]
        carga_registro["win"] = None

        if dialogo is not None:
            if dialogo.winfo_exists():
                dialogo.destroy()

    def carga_registro_iniciar(comando):

        from tkinter import ttk

        carga_registro_cerrar()

        dialogo = tk.Toplevel(ventana)
        dialogo.title("YORK - Cargando")
        dialogo.geometry("480x280")
        dialogo.configure(bg="#111827")
        dialogo.resizable(False, False)
        dialogo.transient(ventana)

        carga_registro["win"] = dialogo

        dialogo.protocol(
            "WM_DELETE_WINDOW",
            carga_registro_cerrar
        )

        inicio = time.monotonic()
        proceso_carga = proceso

        if comando == "ABRIR_REGISTRO":
            titulo = "Preparando registro"
            detalle = "Inicializando camara facial"
        else:
            titulo = "Actualizando usuarios"
            detalle = "Restableciendo camara y reconocimiento de voz"

        tk.Label(
            dialogo,
            text="YORK",
            bg="#111827",
            fg="#38bdf8",
            font=("Arial",28,"bold")
        ).pack(pady=(20,12))

        mensaje = tk.Label(
            dialogo,
            text=titulo+"...",
            bg="#111827",
            fg="white",
            font=("Arial",16,"bold")
        )

        mensaje.pack(pady=5)

        descripcion = tk.Label(
            dialogo,
            text=detalle,
            bg="#111827",
            fg="#94a3b8",
            wraplength=420,
            font=("Arial",11)
        )

        descripcion.pack(pady=8)

        barra = ttk.Progressbar(
            dialogo,
            mode="indeterminate",
            length=400
        )

        barra.pack(pady=12)
        barra.start(15)

        reloj = tk.Label(
            dialogo,
            text="Tiempo transcurrido: 0 s",
            bg="#111827",
            fg="#94a3b8",
            font=("Arial",10)
        )

        reloj.pack(pady=5)

        def animar(n=1):

            if carga_registro["win"] is not dialogo:
                return

            if (
                proceso is not proceso_carga
                or proceso_carga is None
                or proceso_carga.poll() is not None
                or deteniendo
            ):
                carga_registro_cerrar()
                return

            segundos = int(
                time.monotonic()-inicio
            )

            mensaje.config(
                text=titulo+"."*n
            )

            reloj.config(
                text="Tiempo transcurrido: {} s".format(
                    segundos
                )
            )

            if segundos >= 60:

                descripcion.config(
                    text="Sin confirmacion del sistema. "
                         "Revisa el diagnostico.",
                    fg="#eab308"
                )

            dialogo.after(
                300,
                lambda: animar(n%7+1)
            )

        tk.Button(
            dialogo,
            text="Ocultar",
            command=carga_registro_cerrar,
            bg="#334155",
            fg="white",
            relief="flat"
        ).pack(pady=8)

        dialogo.lift()
        dialogo.update_idletasks()
        animar()

    def abrir_registro_con_carga(*args, **kwargs):

        dialogo = carga_registro["win"]

        try:
            return abrir_registro(*args, **kwargs)

        finally:

            if carga_registro["win"] is dialogo:
                carga_registro_cerrar()

    def carga_registro_evento(texto):

        texto = texto.strip()

        if texto.startswith((
            "[YORK] USUARIOS RECARGADOS",
            "[YORK] REGISTRO RECHAZADO",
            "[YORK] ERROR RECARGA USUARIOS",
            "[YORK] YORK APAGADO"
        )):
            carga_registro_cerrar()

    def orden_registro(comando):

        if (
            comando in (
                "ABRIR_REGISTRO",
                "RECARGAR_USUARIOS"
            )
            and proceso is not None
            and proceso.poll() is None
            and not deteniendo
        ):

            carga_registro_iniciar(comando)

        if proceso is None or deteniendo:
            return
        try:
            proceso.stdin.write(comando + chr(10))
            proceso.stdin.flush()
            boton_registro.config(state="disabled")
            boton_recargar.config(state="disabled")
        except (OSError, ValueError):
            mostrar("No se pudo comunicar con YORK")

    rescate_ui = {"modo":"off"}
    visor_rescate = [None]

    def procesar(texto):

        carga_registro_evento(texto)


        if not diagnostico and panel_especial in (None,"voz"):

            if auxiliar_recibir(texto):
                return


        if panel_especial == "seguimiento":

            if texto.strip() in (
                "[YORK] RESCATE PROTECCION ACTIVA",
                "[YORK] RESCATE PROTECCION DESACTIVADA"
            ):

                activa = (
                    texto.strip() ==
                    "[YORK] RESCATE PROTECCION ACTIVA"
                )

                proteccion_rescate.set(activa)
                proteccion_pendiente[0] = False

                estado_rescate(
                    "PROTECCION LIDAR ACTIVA"
                    if activa else
                    "RESCATE EXCEPCIONAL"
                )

                return


        if (
            panel_especial == "seguimiento"
            and texto.startswith("[YORK] RESCATE BLOQUEADO:")
        ):
            estado_rescate(
                texto.replace("[YORK] ", "", 1)
            )
            mostrar(texto)
            return


        if panel_especial == "seguimiento":

            if texto.strip() == "[YORK] RESCATE LISTO":

                rescate_ui["modo"] = "activo"
                estado_rescate("CONTROL MANUAL | LIDAR INFORMATIVO")

                ventana.after_idle(mostrar_mapa_rescate)
                return

            if texto.strip() == "[YORK] RESCATE CERRADO":

                rescate_ui["modo"] = "off"

                ocultar_rescate()

                boton_rescate.config(
                    text="MODO MANUAL",
                    state="normal"
                )

                boton_seguir_panel.config(state="normal")

                mostrar("Haz clic sobre una persona")

                return

            if texto.strip() == "[YORK] RESCATE RECHAZADO":

                rescate_ui["modo"] = "off"
                ocultar_rescate()

                boton_rescate.config(
                    text="MODO MANUAL",
                    state="normal"
                )

                mostrar("Control manual no disponible")
                return


        if (
            panel_especial == "seguimiento"
            and texto.strip() == "[YORK] PANEL MANUAL LISTO"
        ):

            procesar("[YORK] YORK LISTO")

            indicador(
                "Reconocimiento de voz",
                "NO REQUERIDO",
                amarillo
            )

            indicador(
                "Hector y orientación",
                "NO REQUERIDO",
                amarillo
            )

            indicador(
                "Inteligencia artificial",
                "TRACKID LISTO",
                verde
            )

            estado.config(
                text="SELECCIONA UNA PERSONA",
                fg=verde
            )

            mostrar(
                "Demostracion preparada. "
                "Haz clic sobre una persona."
            )

            return


        if panel_especial == "seguimiento":

            if texto.strip() == "[YORK] YORK LISTO":

                panel_estado["listo"] = proceso

                selector_persona.config(state="readonly")
                boton_seguir_panel.config(state="normal")
                boton_parar_panel.config(state="normal")

            elif texto.strip() in (
                "[YORK] PANEL OBJETIVO RECHAZADO",
                "[YORK] PANEL SEGUIMIENTO DETENIDO"
            ):

                selector_persona.config(state="readonly")
                boton_seguir_panel.config(state="normal")


        if texto.strip() in (
            "[YORK] MAPEO SOLICITADO",
            "MAPEO SOLICITADO"
        ):
            if not diagnostico:
                try:
                    mapa_ventana.abrir()
                except Exception as error:
                    print("MAPA:",error)


        if texto.startswith("[YORK] [CAMARA] [VISION] FPS "):
            fps.config(text="FPS: " + texto.split("FPS ", 1)[1].split(" ", 1)[0])
        if (
            texto.startswith("[YORK] SEGUIMIENTO CANCELADO:")
            or texto.startswith("[YORK] [CAMARA] [VISION] STOP")
        ):
            fps.config(text="FPS: —")
        mostrar(texto)
        if texto == "[YORK] REGISTRO DISPONIBLE":
            try:
                abrir_registro_con_carga(ventana, al_cerrar=lambda: orden_registro("RECARGAR_USUARIOS"))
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

            carga_hito("IA")

            indicador(
                "Inteligencia artificial",
                "PREPARADA",
                verde
            )

        elif texto == "[YORK] YORK LISTO":

            carga_hito("LISTO")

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
                text="Movimiento: " + traducir_movimiento(orden),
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
        if tarea_actualizacion is not None:
            ventana.after_cancel(tarea_actualizacion)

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

        if cambio_manual["correcto"]:
            from control_manual_york import abrir_control_manual
            ventana_principal.after(
                150,
                lambda: abrir_control_manual(ventana_principal)
            )
        elif cambio_manual["pedido"]:
            messagebox.showwarning(
                "YORK",
                "Cambio cancelado: cierre autonomo no confirmado."
            )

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

        nonlocal proceso, deteniendo, tarea_actualizacion
        tarea_actualizacion = None

        for _ in range(100):

            try:

                origen, texto = mensajes.get_nowait()

            except queue.Empty:

                break

            if origen is not proceso:
                continue

            if texto == "YORK_CAMBIO_MODO_MANUAL":

                if (
                    not cerrar_pendiente
                    and not deteniendo
                    and not diagnostico
                    and panel_especial in (None,"voz")
                ):
                    abrir_auxiliar("manual")

                continue

            if texto == "YORK_VOLVER_AUTONOMO":

                if (
                    not diagnostico
                    and panel_especial in (None,"voz")
                    and auxiliar["win"] is not None
                    and auxiliar["modo"] == "manual"
                ):
                    auxiliar_cerrar()

                continue

            if texto == "YORK_PARADA_MANUAL_VOZ":

                if (
                    not diagnostico
                    and panel_especial in (None,"voz")
                    and auxiliar["win"] is not None
                    and auxiliar["modo"] == "manual"
                ):
                    auxiliar["parada_voz"] = True
                    auxiliar["activo"] = False

                    auxiliar["parar_voz"]()

                    auxiliar["estado"].config(
                        text="PARADA POR VOZ - VUELVE AL AUTONOMO"
                    )

                continue

            if texto is not None and texto.endswith("YORK APAGADO"):
                cambio_manual["apagado"] = True

            if texto is None:
                cambio_manual["correcto"] = (
                    cambio_manual["pedido"]
                    and cambio_manual["apagado"]
                    and origen.returncode == 0
                )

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
                fps.config(text="FPS: —")
                boton_registro.config(state="disabled")
                boton_recargar.config(state="disabled")

                if cerrar_pendiente:

                    destruir_ventana()
                    return

            else:

                registrar_tecnico(texto)
                mostrar(texto)
                procesar(texto)

        if deteniendo and proceso is not None:

            if time.monotonic() - inicio_parada > 15:

                estado.config(
                    text="CIERRE NO CONFIRMADO",
                    fg=rojo
                )

        actualizar_camara()

        tarea_actualizacion = ventana.after(100, actualizar)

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

    boton_iniciar.grid(row=0, column=0, sticky="ew", padx=3, pady=2)

    boton_voz = tk.Button(
        botones,
        text="PRUEBA FÍSICA DE VOZ",
        bg="#1d4ed8",
        fg="white",
        font=("Arial", 12, "bold"),
        command=lambda: iniciar_york("voz")
    )

    if diagnostico:
        boton_voz.grid(row=2, column=0, sticky="ew", padx=3, pady=2)

    boton_seguimiento = tk.Button(
        botones,
        text="PRUEBA FÍSICA DE SEGUIMIENTO",
        bg="#92400e",
        fg="white",
        font=("Arial", 12, "bold"),
        command=lambda: iniciar_york("seguimiento")
    )

    if diagnostico:
        boton_seguimiento.grid(row=2, column=1, sticky="ew", padx=3, pady=2)


    boton_detener = tk.Button(
        botones,
        text="DETENER YORK",
        font=("Arial", 13, "bold"),
        bg="#991b1b",
        fg="white",
        state="disabled",
        command=detener_york
    )

    boton_detener.grid(row=0, column=1, sticky="ew", padx=3, pady=2)
    boton_registro = tk.Button(
        botones, text="GESTIONAR USUARIOS", state="disabled",
        command=lambda: orden_registro("ABRIR_REGISTRO")
    )
    boton_registro.grid(row=1, column=0, sticky="ew", padx=3, pady=2)
    boton_recargar = tk.Button(
        botones, text="RECARGAR USUARIOS", state="disabled",
        command=lambda: orden_registro("RECARGAR_USUARIOS")
    )
    boton_recargar.grid(row=1, column=1, sticky="ew", padx=3, pady=2)

    # YORK_HUD_VOZ_FINAL

    if panel_especial == "voz":

        boton_registro.grid_remove()
        boton_recargar.grid_remove()

        def adaptar_hud_voz(contenedor):

            for widget in contenedor.winfo_children():

                if isinstance(widget, tk.Label):

                    texto = str(
                        widget.cget("text")
                    ).strip()

                    if texto == "Inteligencia artificial":

                        widget.config(
                            text="Cámara y visión"
                        )

                    elif texto.startswith("Objetivo:"):

                        if widget.winfo_manager() == "pack":
                            widget.pack_forget()

                        elif widget.winfo_manager() == "grid":
                            widget.grid_remove()

                adaptar_hud_voz(widget)

        adaptar_hud_voz(ventana)


    tk.Button(
        botones,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).grid(row=3 if diagnostico else 2, column=0, columnspan=2, sticky="ew", padx=3, pady=2)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)

    ventana_principal.protocol(
        "WM_DELETE_WINDOW",
        cerrar
    )

    mostrar("YORK CONTROL CENTER V4.0")
    mostrar("Esperando inicio del sistema")

    actualizar()

    # YORK_ARRANQUE_AUTOMATICO
    from configuracion_york import cargar_ajustes


    if panel_especial is not None:

        ventana.title(
            "YORK - Seguimiento de personas"
            if panel_especial == "seguimiento"
            else "YORK - Control por voz"
        )

        panel_estado = {"listo": None}

        def latido_consola_manual():

            try:

                if (
                    proceso is not None
                    and proceso.poll() is None
                    and not deteniendo
                    and panel_estado["listo"] is proceso
                ):

                    proceso.stdin.write(
                        "PANEL_LATIDO " +
                        str(time.monotonic()) +
                        chr(10)
                    )

                    if rescate_ui["modo"] != "off":

                        edad = time.time()-ultima_vista

                        if 0 <= edad <= 0.5:

                            proceso.stdin.write(
                                "PANEL_RESCATE VIDEO "+
                                str(time.monotonic()-edad)+
                                chr(10)
                            )

                    proceso.stdin.flush()

            except (OSError,ValueError):

                detener_york()

            finally:

                if ventana.winfo_exists():

                    ventana.after(
                        200,
                        latido_consola_manual
                    )

        if panel_especial == "seguimiento":

            ventana.after(
                200,
                latido_consola_manual
            )


        boton_iniciar.config(
            text="ACTIVAR MOTORES"
        )

        boton_detener.config(
            text="DESACTIVAR MOTORES"
        )

        def activar_panel():

            panel_estado["listo"] = None

            if panel_especial == "seguimiento":

                selector_persona.config(state="readonly")

                boton_seguir_panel.config(
                    state="disabled"
                )

                boton_parar_panel.config(
                    state="disabled"
                )

            iniciar_york("autonomo")

        boton_iniciar.config(command=activar_panel)

        if panel_especial == "seguimiento":

            from tkinter import ttk
            from usuarios_york import usuarios_por_nombre
            import json

            nombres = sorted({
                grupo[0]
                for grupo in usuarios_por_nombre().values()
                if len(grupo) == 1
            }, key=str.casefold)

            controles_persona = tk.Frame(
                actividad,
                bg="#1e293b"
            )

            controles_persona.pack(
                fill="x",
                padx=5,
                pady=5,
                before=historial
            )

            tk.Label(
                controles_persona,
                text="HAZ CLIC DIRECTAMENTE SOBRE LA PERSONA",
                bg="#1e293b",
                fg="white",
                font=("Arial",11,"bold")
            ).pack(anchor="w")

            selector_persona = ttk.Combobox(
                controles_persona,
                values=("Seleccion manual",),
                state="readonly"
            )

            selector_persona.pack_forget()

            def enviar_panel(comando):

                if (
                    proceso is None
                    or proceso.poll() is not None
                    or deteniendo
                    or panel_estado["listo"] is not proceso
                ):

                    mostrar(
                        "Activa los motores y espera "
                        "que YORK este preparado."
                    )

                    return False

                try:

                    proceso.stdin.write(
                        comando + chr(10)
                    )

                    proceso.stdin.flush()

                    return True

                except (OSError, ValueError):

                    mostrar(
                        "ERROR COMUNICACION CON YORK"
                    )

                    return False


            def seguir_seleccion():
                mostrar(
                    "Haz clic sobre la persona en la camara"
                )

            def seleccionar_en_camara(evento):

                if rescate_ui["modo"] != "off":
                    return


                if (
                    proceso is None
                    or proceso.poll() is not None
                    or deteniendo
                    or panel_estado["listo"] is not proceso
                    or boton_seguir_panel.cget("state") != "normal"
                ):
                    return

                try:

                    from pathlib import Path

                    meta = json.loads(
                        Path(
                            ruta_monitor+".seleccion.json"
                        ).read_text(encoding="utf-8")
                    )

                    if meta["fecha"] != ultima_vista:

                        meta = next(
                            (
                                m for m in meta.get("frames", [])
                                if m["fecha"] == ultima_vista
                            ),
                            None
                        )

                    if meta is None:
                        mostrar("Seleccion: imagen desincronizada")
                        return

                    if not 0 <= time.monotonic()-meta["tiempo"] <= 0.8:
                        mostrar("Seleccion: imagen vencida")
                        return

                    if not meta["personas"]:
                        mostrar("Seleccion: objetivos ambiguos")
                        return

                    foto = pantalla_camara.image

                    iw = foto.width()
                    ih = foto.height()

                    cx,cy = pantalla_camara.coords(figura)

                    x = (evento.x-cx+iw/2.0)/iw
                    y = (evento.y-cy+ih/2.0)/ih

                    ids = [
                        tid
                        for tid,caja in meta["detectadas"].items()
                        if caja[0]<=x<=caja[2]
                        and caja[1]<=y<=caja[3]
                    ]

                    if (
                        len(ids)!=1
                        or ids[0] not in meta["personas"]
                    ):
                        mostrar("Selecciona dentro del recuadro.")
                        return

                    tid = ids[0]

                    objetivo = "MANUAL:{}:{}".format(
                        tid,meta["tiempo"]
                    )

                    if enviar_panel(
                        "PANEL_SEGUIR "+json.dumps(objetivo)
                    ):

                        selector_persona.set("ID "+tid)

                        selector_persona.config(state="disabled")

                        boton_seguir_panel.config(
                            state="disabled"
                        )

                        mostrar("OBJETIVO MANUAL: ID "+tid)

                except Exception as error:

                    mostrar("SELECCION: "+str(error))

            pantalla_camara.bind(
                "<Button-1>",seleccionar_en_camara
            )

            boton_seguir_panel = tk.Button(
                controles_persona,
                text="SELECCIONAR PERSONA EN CAMARA",
                command=seguir_seleccion,
                state="disabled",
                bg="#1d4ed8",
                fg="white"
            )

            boton_seguir_panel.pack_forget()

            boton_parar_panel = tk.Button(
                controles_persona,
                text="DETENER SEGUIMIENTO",
                command=lambda: enviar_panel(
                    "PANEL_PARAR"
                ),
                state="disabled",
                bg="#991b1b",
                fg="white"
            )

            boton_parar_panel.pack(
                fill="x",
                pady=3
            )


    if panel_especial == "seguimiento":

        def estado_rescate(texto):
            etiqueta_rescate.config(text=texto)

        def alternar_rescate():

            if rescate_ui["modo"] == "saliendo":
                return

            if rescate_ui["modo"] == "off":

                if enviar_panel("PANEL_RESCATE INICIAR"):

                    rescate_ui["modo"] = "entrando"

                    boton_rescate.config(
                        text="MODO MANUAL"
                    )

                    boton_seguir_panel.config(
                        state="disabled"
                    )

                    mostrar_rescate()

                    estado_rescate("PREPARANDO CONTROL")

            else:

                if enviar_panel("PANEL_RESCATE SALIR"):

                    rescate_ui["modo"] = "saliendo"

                    estado_rescate("DETENIENDO MOTORES")


        def mover_rescate(direccion, limite=None):

            if rescate_ui["modo"] != "activo":
                return False

            if (
                limite is None
                and teclado_rescate["tecla"] is not None
            ):
                return False

            edad = time.time()-ultima_vista

            if not 0 <= edad <= 0.5:
                estado_rescate("CAMARA NO DISPONIBLE")
                return False

            if not enviar_panel(
                "PANEL_RESCATE VIDEO "+
                str(time.monotonic()-edad)
            ):
                return False

            ahora = time.monotonic()

            plazo = (
                ahora+0.35
                if limite is None
                else min(limite, ahora+0.35)
            )

            if plazo <= ahora:
                return False

            return enviar_panel(
                "PANEL_RESCATE MOVER {} {} {}".format(
                    direccion, ahora, plazo
                )
            )

        def parar_rescate():

            enviar_panel("PANEL_RESCATE STOP")

        def parar_seguimiento_o_rescate():

            if rescate_ui["modo"] != "off":
                parar_rescate()
            else:
                enviar_panel("PANEL_PARAR")

        boton_parar_panel.config(
            command=parar_seguimiento_o_rescate
        )

        boton_rescate = tk.Button(
            cabecera_actividad,
            text="MODO MANUAL",
            command=alternar_rescate,
            bg="#334155",
            fg="white",
            font=("Arial",11,"bold")
        )

        boton_rescate.pack(side="right",padx=4)

        ventana_rescate = tk.Toplevel(ventana)

        ventana_rescate.title("YORK - Modo manual")
        ventana_rescate.geometry("940x500")
        ventana_rescate.resizable(True,True)
        ventana_rescate.configure(bg="#111827")
        ventana_rescate.transient(ventana)
        ventana_rescate.withdraw()

        panel_rescate = tk.Frame(
            ventana_rescate,
            bg="#111827"
        )

        panel_rescate.pack(
            side="left",
            fill="y",
            padx=12,
            pady=8
        )

        contenedor_mapa_rescate = tk.Frame(
            ventana_rescate,
            bg="#030712",
            width=460
        )

        contenedor_mapa_rescate.pack(
            side="right",
            fill="both",
            expand=True,
            padx=(0,10),
            pady=10
        )

        etiqueta_rescate = tk.Label(
            panel_rescate,
            text="MODO MANUAL",
            bg="#111827",
            fg="#eab308"
        )

        etiqueta_rescate.grid(
            row=0,column=0,columnspan=3,
            pady=5
        )

        for texto,direccion,fila,columna in (
            ("AVANZAR","AVANZAR",1,1),
            ("IZQUIERDA","IZQUIERDA",2,0),
            ("RETROCEDER","RETROCEDER",2,1),
            ("DERECHA","DERECHA",2,2)
        ):

            tk.Button(
                panel_rescate,
                text=texto,
                command=lambda d=direccion:mover_rescate(d),
                bg="#334155",
                fg="white"
            ).grid(
                row=fila,
                column=columna,
                sticky="nsew",
                padx=3,pady=3,
                ipady=6
            )

        for columna in range(3):
            panel_rescate.columnconfigure(
                columna,weight=1
            )

        tk.Button(
            panel_rescate,
            text="PARAR",
            command=lambda: detener_teclado_rescate(),
            bg="#991b1b",
            fg="white"
        ).grid(
            row=3,column=0,columnspan=3,
            sticky="ew",padx=3,pady=5
        )


        teclas_rescate = {
            "w": "AVANZAR",
            "up": "AVANZAR",
            "s": "RETROCEDER",
            "down": "RETROCEDER",
            "a": "IZQUIERDA",
            "left": "IZQUIERDA",
            "d": "DERECHA",
            "right": "DERECHA"
        }

        teclado_rescate = {
            "tecla": None,
            "inicio": 0.0,
            "liberacion": None,
            "bloqueado": False
        }

        grab_anterior = [None]

        def cancelar_liberacion_rescate():

            tarea = teclado_rescate["liberacion"]

            if tarea is not None:

                ventana_rescate.after_cancel(tarea)
                teclado_rescate["liberacion"] = None

        def detener_teclado_rescate():

            teclado_rescate["bloqueado"] = True

            parar_rescate()


        teclado_rescate["vence"] = 0.0

        def renovar_teclado_rescate():

            if (
                rescate_ui["modo"] == "activo"
                and teclado_rescate["tecla"] is not None
                and not teclado_rescate["bloqueado"]
            ):

                ahora = time.monotonic()

                limite = min(
                    teclado_rescate["vence"],
                    teclado_rescate["inicio"]+1.5
                )

                foco = ventana_rescate.focus_get()

                if (
                    ahora >= limite
                    or foco is None
                    or foco.winfo_toplevel() != ventana_rescate
                ):

                    detener_teclado_rescate()

                elif not mover_rescate(
                    teclas_rescate[teclado_rescate["tecla"]],
                    limite=limite
                ):

                    detener_teclado_rescate()

            ventana_rescate.after(
                100, renovar_teclado_rescate
            )

        def teclado_rescate_presionar(evento):

            tecla = evento.keysym.lower()

            if tecla in ("space","escape"):

                detener_teclado_rescate()
                return "break"

            if tecla not in teclas_rescate:
                return

            if rescate_ui["modo"] != "activo":
                return "break"

            actual = teclado_rescate["tecla"]

            if actual is not None and actual != tecla:

                detener_teclado_rescate()
                return "break"

            cancelar_liberacion_rescate()

            ahora = time.monotonic()

            if actual is None:

                teclado_rescate["tecla"] = tecla
                teclado_rescate["inicio"] = ahora
                teclado_rescate["vence"] = ahora+0.55
                teclado_rescate["bloqueado"] = False

            else:

                teclado_rescate["vence"] = ahora+0.30

            limite = min(
                teclado_rescate["vence"],
                teclado_rescate["inicio"]+1.5
            )

            if (
                teclado_rescate["bloqueado"]
                or ahora >= limite
            ):

                detener_teclado_rescate()
                return "break"

            if actual is None:

                if not mover_rescate(
                    teclas_rescate[tecla],
                    limite=limite
                ):
                    detener_teclado_rescate()

            return "break"

        def confirmar_liberacion_rescate():

            teclado_rescate["liberacion"] = None

            parar_rescate()

            teclado_rescate["tecla"] = None
            teclado_rescate["bloqueado"] = False

        def teclado_rescate_soltar(evento):

            tecla = evento.keysym.lower()

            if tecla not in teclas_rescate:
                return

            if tecla == teclado_rescate["tecla"]:

                cancelar_liberacion_rescate()

                teclado_rescate["liberacion"] = (
                    ventana_rescate.after(
                        35,
                        confirmar_liberacion_rescate
                    )
                )

            return "break"

        def comprobar_foco_rescate():

            if rescate_ui["modo"] != "activo":
                return

            foco = ventana_rescate.focus_get()

            if (
                foco is None
                or foco.winfo_toplevel() != ventana_rescate
            ):

                detener_teclado_rescate()

        def mostrar_rescate():

            grab_anterior[0] = ventana.grab_current()

            ventana_rescate.deiconify()
            ventana_rescate.lift()

            if grab_anterior[0] is not None:
                ventana_rescate.grab_set()

            mostrar_mapa_rescate()
            ventana_rescate.focus_set()

        def ocultar_rescate():

            proteccion_rescate.set(True)
            proteccion_pendiente[0] = False

            if visor_rescate[0] is not None:

                visor_rescate[0].cerrar()
                visor_rescate[0].owner = None


            cancelar_liberacion_rescate()

            teclado_rescate.update(
                tecla=None,
                inicio=0.0,
                bloqueado=False
            )

            if ventana_rescate.grab_current() == ventana_rescate:
                ventana_rescate.grab_release()

            ventana_rescate.withdraw()

            anterior = grab_anterior[0]
            grab_anterior[0] = None

            if anterior is not None and anterior.winfo_exists():
                anterior.grab_set()

            ventana.focus_set()

        def cerrar_rescate():

            if rescate_ui["modo"] in ("activo","entrando"):

                detener_teclado_rescate()
                alternar_rescate()

            elif rescate_ui["modo"] == "off":

                ocultar_rescate()

        ventana_rescate.bind(
            "<KeyPress>",
            teclado_rescate_presionar
        )

        ventana_rescate.bind(
            "<KeyRelease>",
            teclado_rescate_soltar
        )

        ventana_rescate.bind(
            "<FocusOut>",
            lambda e: ventana_rescate.after_idle(
                comprobar_foco_rescate
            )
        )

        ventana_rescate.protocol(
            "WM_DELETE_WINDOW",
            cerrar_rescate
        )

        ventana_rescate.after(
            100, renovar_teclado_rescate
        )

        tk.Label(
            panel_rescate,
            text="WASD / FLECHAS | ESPACIO: PARAR",
            bg="#111827",
            fg="#94a3b8"
        ).grid(
            row=4,
            column=0,
            columnspan=3,
            pady=8
        )

        tk.Button(
            panel_rescate,
            text="VOLVER A SEGUIMIENTO",
            command=cerrar_rescate,
            bg="#166534",
            fg="white",
            font=("Arial",11,"bold")
        ).grid(
            row=5,
            column=0,
            columnspan=3,
            sticky="ew",
            padx=3,
            pady=5
        )


        barra_mapa_rescate = tk.Frame(
            panel_rescate,
            bg="#111827"
        )

        barra_mapa_rescate.grid(
            row=6,
            column=0,
            columnspan=3,
            sticky="ew",
            pady=5
        )
        barra_mapa_rescate.grid_remove()

        def mostrar_mapa_rescate():

            if rescate_ui["modo"] not in ("entrando","activo"):
                return

            try:

                if visor_rescate[0] is None:

                    from mapa_ventana_york import VentanaMapaYork

                    visor_rescate[0] = VentanaMapaYork(
                        ventana,
                        barra_mapa_rescate,
                        lambda: (
                            proceso
                            if rescate_ui["modo"] == "activo"
                            and not deteniendo
                            else None
                        ),
                        carpeta_monitor.name,
                        contenedor=contenedor_mapa_rescate
                    )

                    visor_rescate[0].boton.pack_forget()

                visor_rescate[0].abrir()


            except Exception as error:

                mostrar("ERROR MAPA RESCATE: "+str(error))
                estado_rescate("ERROR AL ABRIR MAPA")

        tk.Button(
            barra_mapa_rescate,
            text="ABRIR MAPA",
            command=mostrar_mapa_rescate,
            bg="#1d4ed8",
            fg="white",
            font=("Arial",11,"bold")
        ).pack(
            fill="x",
            padx=3,
            pady=4
        )



        # Compatibilidad con los estados internos.
        # La proteccion ya no se cambia desde esta ventana.

        proteccion_rescate = tk.BooleanVar(
            master=ventana_rescate,
            value=True
        )

        proteccion_pendiente = [False]


    if not diagnostico and panel_especial in (None,"voz"):

        auxiliar = {
            "win":None,
            "modo":None,
            "listo":None,
            "activo":False,
            "cerrando":False,
            "visor":None
        }

        def auxiliar_enviar(orden):

            if (
                proceso is None
                or proceso.poll() is not None
                or deteniendo
            ):
                return False

            try:

                proceso.stdin.write(
                    "PANEL_AUX "+orden+chr(10)
                )

                proceso.stdin.flush()
                return True

            except (OSError,ValueError):
                return False

        def auxiliar_recibir(texto):

            texto = texto.strip()

            if texto=="[YORK] YORK LISTO":
                auxiliar["listo"] = proceso

            if auxiliar["win"] is None:
                return False

            if texto.startswith("[YORK] AUX AVISO:"):

                auxiliar["estado"].config(
                    text=texto.replace("[YORK] AUX AVISO: ","",1)
                )

                return True

            if texto.startswith("[YORK] AUX LISTO "):

                auxiliar["audio_ok"] = True

                if auxiliar["cerrando"]:
                    return True

                indicador(
                    "Reconocimiento de voz",
                    "ESCUCHA LIMITADA"
                    if auxiliar["modo"] == "manual"
                    else "PAUSADO",
                    amarillo
                )

                if auxiliar["modo"]=="manual":

                    auxiliar_enviar("ACTIVAR")

                else:

                    auxiliar["activo"] = True

                    for boton_orden in auxiliar.get(
                        "botones_voz", []
                    ):
                        boton_orden.config(state="normal")

                    auxiliar["estado"].config(
                        text="RECONOCIMIENTO DE VOZ PAUSADO"
                    )

                return True

            if texto=="[YORK] RESCATE LISTO":

                if auxiliar.get("parada_voz", False):
                    return True

                auxiliar["activo"] = True

                auxiliar["estado"].config(
                    text="CONTROL MANUAL ACTIVO",
                    fg="#22c55e"
                )

                auxiliar_mapa()

                return True

            if texto.startswith("[YORK] RESCATE BLOQUEADO:"):

                auxiliar["estado"].config(
                    text=texto.replace("[YORK] ","",1)
                )

                return True

            if texto=="[YORK] AUX CERRADO":

                indicador(
                    "Reconocimiento de voz",
                    "ESCUCHANDO",
                    verde
                )

                auxiliar_destruir()

                return True

            if texto=="[YORK] AUX RECHAZADO":

                auxiliar_destruir()
                mostrar("PANEL AUXILIAR NO DISPONIBLE")

                return True

            if texto=="[YORK] RESCATE RECHAZADO":

                auxiliar["estado"].config(
                    text="CONTROL MANUAL NO DISPONIBLE"
                )

                return True

            if texto.startswith("[YORK] AUX ERROR:"):

                auxiliar["activo"] = False
                auxiliar["cerrando"] = False

                auxiliar["estado"].config(
                    text=texto.replace("[YORK] ","",1)
                )

                return True

            return False

        def auxiliar_destruir():

            auxiliar["activo"] = False

            visor = auxiliar["visor"]

            if visor is not None:

                try:
                    visor.cerrar()
                except Exception:
                    pass

            win = auxiliar["win"]

            auxiliar.update(
                win=None,
                modo=None,
                activo=False,
                cerrando=False,
                visor=None
            )

            if win is not None and win.winfo_exists():
                win.destroy()

        def auxiliar_cerrar():

            if auxiliar["cerrando"]:
                return

            auxiliar["activo"] = False
            auxiliar["cerrando"] = True

            auxiliar["estado"].config(
                text="DETENIENDO Y REACTIVANDO VOZ..."
            )

            auxiliar_enviar("STOP")

            win_cierre = auxiliar["win"]

            def cierre_seguro():

                if auxiliar["win"] is not win_cierre:
                    return

                mostrar(
                    "CIERRE AUXILIAR SIN CONFIRMACION: "
                    "DETENIENDO YORK"
                )

                detener_york()
                auxiliar_destruir()

                messagebox.showwarning(
                    "YORK",
                    "No se confirmo la reactivacion de voz. "
                    "YORK fue solicitado a detenerse. "
                    "Reinicia el sistema antes de continuar.",
                    parent=ventana
                )

            if not auxiliar_enviar("CERRAR"):

                cierre_seguro()
                return

            win_cierre.after(8000, cierre_seguro)

        def auxiliar_mapa():

            if auxiliar["modo"]!="manual":
                return

            try:

                from mapa_ventana_york import VentanaMapaYork

                visor = VentanaMapaYork(
                    auxiliar["win"],
                    auxiliar["barra"],
                    lambda: (
                        proceso if auxiliar["activo"] else None
                    ),
                    carpeta_monitor.name,
                    contenedor=auxiliar["mapa"]
                )

                auxiliar["visor"] = visor

                visor.boton.pack_forget()
                visor.abrir()

                ventana_mapa = auxiliar["win"]

                def animar_mapa(n=1):

                    if (
                        auxiliar["win"] is not ventana_mapa
                        or auxiliar["visor"] is not visor
                    ):
                        return

                    try:

                        if not visor.estado.winfo_exists():
                            return

                        texto = str(
                            visor.estado.cget("text")
                        )

                        if texto.startswith((
                            "Esperando",
                            "Cargando mapa"
                        )):

                            visor.estado.config(
                                text="Cargando mapa"+"."*n
                            )

                        ventana_mapa.after(
                            300,
                            lambda:animar_mapa(n%7+1)
                        )

                    except tk.TclError:
                        return

                animar_mapa()

            except Exception as error:

                mostrar("ERROR MAPA AUXILIAR: "+str(error))

            auxiliar["win"].focus_set()

        def abrir_auxiliar(modo):

            if auxiliar["win"] is not None:

                auxiliar["win"].lift()
                return

            if (
                proceso is None
                or auxiliar["listo"] is not proceso
                or deteniendo
            ):

                mostrar("ESPERA A QUE YORK ESTE PREPARADO")
                return

            import struct
            from types import SimpleNamespace

            auxiliar["parada_voz"] = False

            joy = {
                "fd": None,
                "ejes": {},
                "tecla": None,
                "neutro": False,
                "reintento": 0.0
            }

            if panel_especial == "voz" and modo == "manual":

                try:
                    mapa_ventana.cerrar()
                except NameError:
                    pass
                except Exception as error:
                    mostrar("ERROR MAPA: "+str(error))
                    return

            win = tk.Toplevel(ventana)

            win.title(
                "YORK - Modo manual"
                if modo=="manual" else
                "YORK - Comandos de voz manuales"
            )

            win.geometry(
                "900x470" if modo=="manual"
                else "650x520"
            )

            win.configure(bg="#111827")
            win.transient(ventana)

            auxiliar.update(
                win=win,
                modo=modo,
                activo=False,
                cerrando=False,
                visor=None
            )

            panel = tk.Frame(win,bg="#111827")

            panel.pack(
                side="left",
                fill="both",
                expand=modo=="voz",
                padx=12,
                pady=12
            )

            etiqueta = tk.Label(
                panel,
                text="PAUSANDO RECONOCIMIENTO DE VOZ...",
                fg="#eab308",
                bg="#111827",
                font=("Arial",14,"bold"),
                wraplength=440,
                pady=12
            )

            etiqueta.pack(fill="x",pady=8)
            auxiliar["estado"] = etiqueta
            auxiliar["audio_ok"] = False
            auxiliar["botones_voz"] = []

            botones = tk.Frame(panel,bg="#111827")
            botones.pack(fill="x",pady=6)

            def boton(texto,accion,fila,columna,ancho=1):

                tk.Button(
                    botones,
                    text=texto,
                    command=accion,
                    bg="#334155",
                    fg="white",
                    font=("Arial",10,"bold")
                ).grid(
                    row=fila,column=columna,
                    columnspan=ancho,
                    sticky="nsew",
                    padx=3,pady=4,ipady=10
                )

            def ordenar(orden):

                if auxiliar["activo"]:

                    if auxiliar_enviar("ORDEN "+orden):

                        etiqueta.config(
                            text="ORDEN: "+orden.upper(),
                            fg="#38bdf8"
                        )

            def seleccionar_usuario():

                if not auxiliar["activo"]:
                    return

                from usuarios_york import usuarios_por_nombre

                nombres = sorted(
                    {
                        grupo[0]
                        for grupo in usuarios_por_nombre().values()
                        if len(grupo)==1
                    },
                    key=str.casefold
                )

                selector = tk.Toplevel(win)

                selector.title("YORK - Sigue a")
                selector.geometry("380x400")
                selector.configure(bg="#111827")
                selector.transient(win)

                tk.Label(
                    selector,
                    text="PERSONAS REGISTRADAS",
                    font=("Arial",14,"bold"),
                    fg="#38bdf8",
                    bg="#111827"
                ).pack(pady=15)

                lista = tk.Listbox(
                    selector,
                    font=("Arial",14),
                    bg="#1e293b",
                    fg="white",
                    selectbackground="#1d4ed8",
                    activestyle="none"
                )

                lista.pack(
                    fill="both",
                    expand=True,
                    padx=15,pady=5
                )

                for persona in nombres:
                    lista.insert("end",persona)

                def elegir(evento=None):

                    seleccion = lista.curselection()

                    if not seleccion:
                        return

                    persona = nombres[seleccion[0]]

                    import json

                    if auxiliar_enviar(
                        "SEGUIR "+json.dumps(persona)
                    ):

                        etiqueta.config(
                            text="OBJETIVO: "+persona,
                            fg="#38bdf8"
                        )

                        selector.destroy()

                lista.bind(
                    "<Double-Button-1>",elegir
                )

                tk.Button(
                    selector,
                    text="SEGUIR PERSONA",
                    command=elegir,
                    bg="#166534",
                    fg="white",
                    font=("Arial",12,"bold")
                ).pack(
                    fill="x",padx=15,pady=10
                )

                tk.Button(
                    selector,
                    text="CANCELAR",
                    command=selector.destroy,
                    bg="#334155",
                    fg="white"
                ).pack(
                    fill="x",padx=15,pady=5
                )

                if not nombres:

                    etiqueta.config(
                        text="NO HAY PERSONAS REGISTRADAS"
                    )


            teclas = {
                "w":"AVANZAR","up":"AVANZAR",
                "s":"RETROCEDER","down":"RETROCEDER",
                "a":"IZQUIERDA","left":"IZQUIERDA",
                "d":"DERECHA","right":"DERECHA"
            }

            teclado = {
                "tecla":None,
                "inicio":0.0,
                "vence":0.0,
                "liberacion":None,
                "bloqueado":False
            }

            def mover(direccion,limite=None):

                if not auxiliar["activo"]:
                    return False

                edad = time.time()-ultima_vista

                if not 0 <= edad <= 0.5:

                    auxiliar_enviar("STOP")
                    etiqueta.config(text="CAMARA NO DISPONIBLE")
                    return False

                ahora = time.monotonic()

                limite = (
                    ahora+0.35 if limite is None
                    else min(limite,ahora+0.35)
                )

                if limite<=ahora:
                    return False

                if not auxiliar_enviar(
                    "VIDEO "+str(ahora-edad)
                ):
                    return False

                return auxiliar_enviar(
                    "MOVER {} {} {}".format(
                        direccion,ahora,limite
                    )
                )

            def parar():

                joy["tecla"] = None
                joy["neutro"] = False

                teclado["bloqueado"] = True

                if teclado["liberacion"] is not None:

                    win.after_cancel(
                        teclado["liberacion"]
                    )

                    teclado["liberacion"] = None

                teclado["tecla"] = None
                teclado["vence"] = 0.0

                etiqueta.config(
                    text="DETENIENDO YORK...",
                    fg="#f87171"
                )

                auxiliar_enviar("STOP")

            def soltar_confirmado():

                teclado["liberacion"] = None
                teclado["tecla"] = None
                teclado["bloqueado"] = False

                auxiliar_enviar("STOP")

            def presionar(evento, desde_joy=False):

                tecla = evento.keysym.lower()

                if tecla in ("space","escape"):

                    parar()
                    return "break"

                if modo!="manual" or tecla not in teclas:
                    return

                if not auxiliar["activo"]:
                    return "break"

                if teclado["liberacion"] is not None:

                    win.after_cancel(teclado["liberacion"])
                    teclado["liberacion"] = None

                if joy["tecla"] is not None and not desde_joy:
                    return "break"

                actual = teclado["tecla"]
                ahora = time.monotonic()

                if actual is not None and actual!=tecla:

                    parar()
                    return "break"

                if actual is None:

                    teclado.update(
                        tecla=tecla,
                        inicio=ahora,
                        vence=ahora+0.55,
                        bloqueado=False
                    )

                    mover(
                        teclas[tecla],
                        ahora+0.35
                    )

                else:
                    teclado["vence"] = ahora+0.30

                return "break"

            def soltar(evento):

                if joy["tecla"] is not None:
                    return "break"

                if evento.keysym.lower()==teclado["tecla"]:

                    if teclado["liberacion"] is not None:

                        win.after_cancel(teclado["liberacion"])

                    teclado["liberacion"] = win.after(
                        35,soltar_confirmado
                    )

                return "break"

            def foco_perdido():

                foco = win.focus_get()

                if (
                    foco is None
                    or foco.winfo_toplevel()!=win
                ):

                    parar()

            if modo=="manual":

                for texto,direccion,fila,columna in (
                    ("AVANZAR","AVANZAR",0,1),
                    ("IZQUIERDA","IZQUIERDA",1,0),
                    ("RETROCEDER","RETROCEDER",1,1),
                    ("DERECHA","DERECHA",1,2)
                ):

                    boton(
                        texto,
                        lambda d=direccion:mover(d),
                        fila,columna
                    )

                for i in range(3):
                    botones.columnconfigure(i,weight=1)

                tk.Label(
                    panel,
                    text="WASD / FLECHAS / JOYSTICK",
                    bg="#111827",
                    fg="#94a3b8"
                ).pack(pady=8)

                auxiliar["barra"] = tk.Frame(panel)

                auxiliar["mapa"] = tk.Frame(
                    win,bg="#030712",width=450
                )

                auxiliar["mapa"].pack(
                    side="right",
                    fill="both",
                    expand=True,
                    padx=10,pady=10
                )

                win.bind(
                    "<FocusOut>",
                    lambda e:win.after_idle(foco_perdido)
                )

            else:



                botones.pack_forget()

                barra = tk.Frame(
                    panel,bg="#111827"
                )

                barra.pack(fill="x",pady=5)

                contenido = tk.Frame(
                    panel,bg="#111827"
                )

                contenido.pack(
                    fill="both",
                    expand=True,
                    pady=8
                )

                marcos = {}
                pestanas = {}

                def cambiar_categoria(nombre):

                    for clave,marco in marcos.items():

                        marco.pack_forget()

                        pestanas[clave].config(
                            bg="#1d4ed8"
                            if clave==nombre
                            else "#334155"
                        )

                    marcos[nombre].pack(
                        fill="both",
                        expand=True
                    )

                categorias = (
                    "Movimientos",
                    "Emociones",
                    "Sonidos",
                    "Sistema"
                )

                for i,categoria in enumerate(categorias):

                    pestana = tk.Button(
                        barra,
                        text=categoria.upper(),
                        command=lambda c=categoria:
                            cambiar_categoria(c),
                        bg="#334155",
                        fg="white",
                        activebackground="#2563eb",
                        activeforeground="white",
                        font=("Arial",11,"bold"),
                        relief="flat",
                        width=1,
                        height=2,
                        takefocus=False
                    )

                    pestana.grid(
                        row=0,column=i,
                        sticky="nsew",
                        padx=2
                    )

                    barra.columnconfigure(
                        i,weight=1,uniform="tabs"
                    )

                    pestanas[categoria] = pestana

                    marcos[categoria] = tk.Frame(
                        contenido,bg="#111827"
                    )

                def boton_uniforme(
                    marco,texto,accion,
                    fila,columna,ancho=1
                ):

                    control = tk.Button(
                        marco,
                        text=texto,
                        command=accion,
                        bg="#334155",
                        fg="white",
                        activebackground="#475569",
                        activeforeground="white",
                        disabledforeground="#94a3b8",
                        font=("Arial",12,"bold"),
                        width=1,
                        height=2,
                        relief="flat",
                        borderwidth=0,
                        highlightthickness=0,
                        takefocus=False,
                        state="disabled"
                    )

                    control.grid(
                        row=fila,
                        column=columna,
                        columnspan=ancho,
                        sticky="nsew",
                        padx=4,pady=4
                    )

                    auxiliar["botones_voz"].append(
                        control
                    )

                # MOVIMIENTOS EN CRUZ

                marco = marcos["Movimientos"]

                for i in range(6):

                    marco.columnconfigure(
                        i,weight=1,uniform="cruz"
                    )

                boton_uniforme(
                    marco,"SIGUE A",
                    seleccionar_usuario,
                    0,0,3
                )

                boton_uniforme(
                    marco,"SIGUEME",
                    lambda:ordenar("seguir"),
                    0,3,3
                )

                for texto,orden,fila,columna in (
                    ("AVANZAR","avanzar",1,2),
                    ("IZQUIERDA","izquierda",2,0),
                    ("DERECHA","derecha",2,4),
                    ("RETROCEDER","retroceder",3,2)
                ):

                    boton_uniforme(
                        marco,texto,
                        lambda o=orden:ordenar(o),
                        fila,columna,2
                    )

                grupos = {
                    "Emociones": (
                        ("FELIZ","feliz"),
                        ("TRISTE","triste"),
                        ("ENOJADO","enojado"),
                        ("ASUSTADO","asustado"),
                        ("CANSADO","cansado")
                    ),
                    "Sonidos": (
                        ("SALUDAR","saludar"),
                        ("LADRAR","ladrar"),
                        ("CANTAR","cantar"),
                        ("INSULTAR","insultar"),
                        ("AUTODESTRUCCION","autodestruccion")
                    ),
                    "Sistema": (
                        ("MAPEAR","mapear"),
                        ("DESCANSAR","descansar"),
                        ("DESPERTAR","despertar")
                    )
                }

                for categoria,ordenes in grupos.items():

                    marco = marcos[categoria]

                    for i in range(2):

                        marco.columnconfigure(
                            i,weight=1,uniform="botones"
                        )

                    for i,(texto,orden) in enumerate(ordenes):

                        boton_uniforme(
                            marco,texto,
                            lambda o=orden:ordenar(o),
                            i//2,i%2
                        )

                cambiar_categoria("Movimientos")

            tk.Button(
                panel,
                text="PARAR",
                command=parar,
                bg="#991b1b",
                fg="white",
                font=("Arial",12,"bold")
            ).pack(fill="x",pady=8)

            tk.Button(
                panel,
                text=(
                    "VOLVER AL CONTROL POR VOZ"
                    if panel_especial == "voz"
                    else "VOLVER AL MODO CONTROL GENERAL"
                ),
                command=auxiliar_cerrar,
                bg="#166534",
                fg="white",
                font=("Arial",11,"bold")
            ).pack(fill="x",pady=8)

            auxiliar["parar_voz"] = parar

            def cerrar_joy(evento=None):

                if evento is not None and evento.widget is not win:
                    return

                if joy["fd"] is not None:
                    try:
                        os.close(joy["fd"])
                    except OSError:
                        pass

                joy["fd"] = None
                joy["ejes"].clear()
                joy["neutro"] = False
                joy["tecla"] = None
                joy["reintento"] = time.monotonic()+1

            def leer_joy():

                if modo != "manual":
                    return

                try:
                    if joy["fd"] is None:

                        if time.monotonic() < joy["reintento"]:
                            return

                        joy["fd"] = os.open(
                            "/dev/input/js0",
                            os.O_RDONLY | os.O_NONBLOCK
                        )

                    for _ in range(128):

                        try:
                            datos = os.read(joy["fd"],8)
                        except BlockingIOError:
                            break

                        if len(datos)!=8:
                            raise OSError("JOYSTICK DESCONECTADO")

                        t,v,tipo,n = struct.unpack("IhBB",datos)

                        if tipo & 0x7f == 2:
                            joy["ejes"][n] = v/32767.0

                    else:
                        raise OSError("EXCESO DE EVENTOS")

                    e = joy["ejes"]

                    if not all(n in e for n in (0,1,2,3)):
                        return

                    x = max((e[0],e[2]),key=abs)
                    y = max((e[1],e[3]),key=abs)

                    tecla = None

                    if max(abs(x),abs(y)) > 0.35:

                        if abs(y)>=abs(x):
                            tecla = "w" if y<0 else "s"
                        else:
                            tecla = "a" if x<0 else "d"

                    foco = win.focus_get()

                    if (
                        not auxiliar["activo"]
                        or foco is None
                        or foco.winfo_toplevel()!=win
                    ):
                        if joy["tecla"] is not None:
                            parar()

                        joy["neutro"] = False
                        return

                    if (
                        joy["tecla"] is None
                        and teclado["tecla"] is not None
                    ):
                        joy["neutro"] = False
                        return

                    if tecla is None:

                        if joy["tecla"] is not None:
                            joy["tecla"] = None
                            soltar_confirmado()

                        joy["neutro"] = True
                        return

                    if not joy["neutro"]:
                        return

                    if joy["tecla"] not in (None,tecla):
                        parar()
                        return

                    joy["tecla"] = tecla

                    presionar(
                        SimpleNamespace(keysym=tecla),
                        desde_joy=True
                    )

                except OSError:

                    if joy["tecla"] is not None:
                        parar()

                    cerrar_joy()

            win.bind("<Destroy>",cerrar_joy,add="+")

            def actualizar_auxiliar():

                if auxiliar["win"] is not win:
                    return

                if not auxiliar_enviar(
                    "LATIDO "+str(time.monotonic())
                ):

                    auxiliar_destruir()
                    return

                leer_joy()

                if (
                    modo=="manual"
                    and auxiliar["activo"]
                    and teclado["tecla"] is not None
                    and not teclado["bloqueado"]
                ):

                    ahora = time.monotonic()

                    limite = min(
                        teclado["vence"],
                        teclado["inicio"]+1.5
                    )

                    foco = win.focus_get()

                    if (
                        ahora>=limite
                        or foco is None
                        or foco.winfo_toplevel()!=win
                    ):

                        parar()

                    elif not mover(
                        teclas[teclado["tecla"]],
                        limite
                    ):

                        parar()

                win.after(100,actualizar_auxiliar)

            win.bind("<KeyPress>",presionar)
            win.bind("<KeyRelease>",soltar)

            win.protocol(
                "WM_DELETE_WINDOW",
                auxiliar_cerrar
            )

            win.focus_set()

            if auxiliar_enviar("ABRIR "+modo):

                actualizar_auxiliar()

                def comprobar_audio():

                    if auxiliar["win"] is not win:
                        return

                    if auxiliar["cerrando"]:
                        return

                    if not auxiliar["audio_ok"]:

                        mostrar(
                            "AUDIO AUXILIAR SIN CONFIRMACION"
                        )

                        auxiliar_cerrar()

                win.after(5000, comprobar_audio)

            else:

                auxiliar_destruir()


        herramientas = tk.Menubutton(
            cabecera_actividad,
            text="Herramientas",
            bg="#334155",
            fg="white",
            relief="raised",
            indicatoron=True,
            font=("Arial",9)
        )

        menu_herramientas = tk.Menu(
            herramientas,
            tearoff=0,
            bg="#1e293b",
            fg="white",
            activebackground="#1d4ed8",
            activeforeground="white",
            font=("Arial",11)
        )

        menu_herramientas.add_command(
            label="Modo manual",
            command=lambda:abrir_auxiliar("manual")
        )

        if panel_especial is None:

            menu_herramientas.add_command(
                label="Comandos de voz manuales",
                command=lambda:abrir_auxiliar("voz")
            )


        def integrar_mapa_herramientas():

            for control in cabecera_actividad.winfo_children():

                try:
                    texto = str(control.cget("text"))
                except tk.TclError:
                    continue

                if texto.strip().upper() != "ABRIR MAPA":
                    continue

                menu_herramientas.add_command(
                    label="Abrir mapa",
                    command=control.invoke
                )

                gestor = control.winfo_manager()

                if gestor == "pack":
                    control.pack_forget()
                elif gestor == "grid":
                    control.grid_remove()
                elif gestor == "place":
                    control.place_forget()

                return

            mostrar("No se encontro el boton original del mapa")

        ventana.after_idle(integrar_mapa_herramientas)

        herramientas.config(
            menu=menu_herramientas
        )

        herramientas.pack(
            side="right",
            padx=3
        )


    def arrancar_segun_ajustes():

        if diagnostico:
            return

        if proceso is not None or deteniendo:
            return

        preferencias = cargar_ajustes()

        clave = {
            "seguimiento": "inicio_seguimiento",
            "voz": "inicio_voz"
        }.get(panel_especial, "inicio_automatico")

        if not desde_voz and not preferencias.get(clave, True):
            mostrar("Inicio manual seleccionado en ajustes")
            return

        try:

            mostrar("Inicio automatico solicitado")

            if panel_especial is not None:
                activar_panel()
            else:
                boton_iniciar.invoke()

        except Exception as error:

            import traceback
            traceback.print_exc()

            mostrar("ERROR DE ARRANQUE: " + str(error))

    ventana.after(500, arrancar_segun_ajustes)

# SELECCION DIRECTA YORK
