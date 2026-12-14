
# -*- coding: utf-8 -*-

import os
import cv2
import math
import time
import fcntl
import socket
import tempfile
import threading
import subprocess
import tkinter as tk
import sys
from interprete_voz import interpretar
import struct
from types import SimpleNamespace

from urllib.parse import urlparse
from PIL import Image, ImageTk

from controlador_esp32 import ControladorESP32
from controlador_lidar import ControladorLidar
from controlador_angular import ControladorAngular


PWM = 15

MOVIMIENTOS = {
    "AVANZAR":    (1,1,1,1),
    "RETROCEDER": (-1,-1,-1,-1),
    "DERECHA":    (1,-1,-1,1),
    "IZQUIERDA":  (-1,1,1,-1)
}

TECLAS = {
    "w":"AVANZAR",
    "up":"AVANZAR",
    "s":"RETROCEDER",
    "down":"RETROCEDER",
    "a":"IZQUIERDA",
    "left":"IZQUIERDA",
    "d":"DERECHA",
    "right":"DERECHA"
}


def abrir_control_manual(padre):

    ventana = tk.Toplevel(padre)
    ventana.title("YORK - Control manual")
    ventana.geometry("1100x720")
    ventana.minsize(850,600)
    ventana.configure(bg="#111827")

    padre.withdraw()

    esp32 = ControladorESP32()
    lidar = ControladorLidar()
    angular = ControladorAngular()

    salir = threading.Event()
    terminado = threading.Event()
    voz_manual_lista = threading.Event()
    cambio_autonomo = threading.Event()
    cierre_manual_ok = threading.Event()
    solicitar_mapa = threading.Event()
    bloqueo = threading.RLock()

    carpeta = tempfile.TemporaryDirectory(
        prefix="york_manual_"
    )

    estado = {
        "listo":False,
        "habilitado":False,
        "orden":None,
        "vence":0.0,
        "inicio_pulso":0.0,
        "ultima_tecla":0.0,
        "inhibido":False,
        "imagen":None,
        "mostrada":0.0,
        "mensaje":"Inicializando componentes...",
        "mapa":False,
        "error_mapa":None
    }

    visor = [None]

    from configuracion_york import cargar_ajustes

    auto_manual = [True]

    def cambiar(**datos):
        with bloqueo:
            estado.update(datos)

    def desactivar():
        cambiar(
            habilitado=False,
            orden=None,
            vence=0.0
        )

    def detener():
        cambiar(orden=None,vence=0.0)

    # ==================================
    # CAMARA SIN RECONOCIMIENTO FACIAL
    # ==================================

    def leer_camara():

        camara = None

        try:

            camara = cv2.VideoCapture(0)

            camara.set(3,640)
            camara.set(4,480)
            camara.set(5,30)

            if not camara.isOpened():
                raise RuntimeError("CAMARA NO DISPONIBLE")

            while not salir.is_set():

                t = time.monotonic()
                correcto,frame = camara.read()

                if not correcto:
                    raise RuntimeError(
                        "CAMARA DESCONECTADA"
                    )

                rgb = cv2.cvtColor(
                    frame,cv2.COLOR_BGR2RGB
                )

                cambiar(imagen=(t,rgb))

                salir.wait(0.05)

        except Exception:

            desactivar()
            cambiar(imagen=None,mostrada=0.0)

        finally:

            if camara is not None:
                camara.release()


    # ==================================
    # VALIDAR PERMISO DE MOVIMIENTO
    # ==================================

    def permiso():

        with bloqueo:

            ahora = time.monotonic()

            if salir.is_set():
                return None,"CERRANDO"

            if not voz_manual_lista.is_set():
                return None,"ESPERANDO VOZ MANUAL"

            if not estado["habilitado"]:
                return None,"MOTORES DESACTIVADOS"

            if estado["imagen"] is None or not (
                0 <= ahora-estado["mostrada"] <= 0.5
            ):
                desactivar()
                return None,"CAMARA NO DISPONIBLE"

            orden = estado["orden"]

            if orden is None:
                return None,"DETENIDO"

            if ahora>estado["vence"]:

                estado["orden"] = None
                estado["inhibido"] = True

                return None,"SUELTA Y VUELVE A PULSAR"

            if estado["inhibido"]:
                return None,"SUELTA LA TECLA"

        zona,distancia = lidar.consultar()

        seguro = (
            zona=="DESPEJADO"
            and distancia is not None
            and math.isfinite(distancia)
            and distancia>0.39
        )

        if not seguro:

            cambiar(
                orden=None,
                vence=0.0,
                inhibido=True
            )

            return None,"STOP - PROTECCION LIDAR"

        return orden,orden


    # ==================================
    # CONTROLADOR FISICO INDEPENDIENTE
    # ==================================

    def iniciar_voz_manual():
        ruta = os.path.dirname(os.path.abspath(__file__))
        entorno = os.environ.copy()

        biblioteca = os.path.join(
            ruta, "librerias", "voz", "usr",
            "lib", "aarch64-linux-gnu"
        )

        anterior = entorno.get("LD_LIBRARY_PATH", "")
        entorno["LD_LIBRARY_PATH"] = biblioteca

        if anterior:
            entorno["LD_LIBRARY_PATH"] += ":" + anterior

        return subprocess.Popen(
            [
                sys.executable, "-u",
                os.path.join(ruta, "prueba_voz.py")
            ],
            cwd=ruta,
            env=entorno,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            start_new_session=True
        )

    def leer_voz_manual(proceso):
        try:
            for linea in proceso.stdout:

                if salir.is_set():
                    break

                texto = linea.strip()

                if "Escuchando instrucciones" in texto:
                    voz_manual_lista.set()
                    print("[MANUAL] VOZ LISTA", flush=True)

                elif texto.startswith("YORK escucho:"):
                    frase = texto.split(":", 1)[1].strip()
                    accion, _ = interpretar(frase)

                    if accion == "DETENER":
                        auto_manual[0] = False
                        desactivar()

                    elif accion == "MODO_AUTONOMO":
                        auto_manual[0] = False
                        desactivar()
                        cambio_autonomo.set()
                        salir.set()
                        break

        finally:
            voz_manual_lista.clear()
            auto_manual[0] = False
            desactivar()

    def ejecutar():

        proceso_voz_manual = None
        cierre_correcto = False
        descriptor = None
        hilo_camara = None
        armado = False
        anterior = None
        conectado = False
        lidar_iniciado = False
        angular_iniciado = False

        def enviar(comando,esperado):

            respuesta = esp32.enviar(comando)

            if respuesta != esperado:

                raise RuntimeError(
                    "{}: {}".format(
                        comando,respuesta
                    )
                )

        try:

            # Impedir dos controladores simultaneos.

            ruta_lock = "/tmp/york-control-{}.lock".format(
                os.getuid()
            )

            descriptor = os.open(
                ruta_lock,
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
                0o600
            )

            fcntl.flock(
                descriptor,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

            servicio = subprocess.run(
                ["systemctl","is-active","--quiet","york.service"],
                timeout=3
            )

            if servicio.returncode not in (3,4):
                raise RuntimeError(
                    "COMPRUEBA QUE NO EXISTA OTRA SESION YORK"
                )

            master = urlparse(
                os.environ.get(
                    "ROS_MASTER_URI",
                    "http://localhost:11311"
                )
            )

            try:

                conexion = socket.create_connection(
                    (master.hostname,master.port or 11311),
                    timeout=0.5
                )

            except OSError:
                pass

            else:

                conexion.close()

                raise RuntimeError(
                    "YA EXISTE UNA SESION ROS"
                )

            if salir.is_set():
                return

            hilo_camara = threading.Thread(
                target=leer_camara,
                daemon=True
            )

            hilo_camara.start()

            cambiar(mensaje="Conectando placa...")

            if not esp32.conectar():

                raise RuntimeError(
                    "PLACA NO DISPONIBLE"
                )

            conectado = True

            esp32.conexion.timeout = 0.1
            esp32.conexion.write_timeout = 0.1

            enviar("STOP","OK STOP")

            if salir.is_set():
                return

            cambiar(mensaje="Iniciando LiDAR...")

            lidar_iniciado = True

            if not lidar.iniciar(con_hector=False):
                raise RuntimeError("ERROR LIDAR")

            cambiar(listo=True)

            proceso_voz_manual = iniciar_voz_manual()

            threading.Thread(
                target=leer_voz_manual,
                args=(proceso_voz_manual,),
                daemon=True
            ).start()

            proximo_bip = time.monotonic()
            bips_restantes = 2
            renovacion = 0.0

            while not salir.wait(0.025):

                # El mapa se inicia solamente bajo solicitud.

                if solicitar_mapa.is_set():

                    solicitar_mapa.clear()
                    desactivar()

                    enviar("STOP","OK STOP")

                    armado = False
                    anterior = None

                    try:

                        angular_iniciado = True
                        angular.iniciar(con_hector=True)

                        cambiar(
                            mapa=True,
                            error_mapa=None
                        )

                    except Exception as error:

                        cambiar(
                            mapa=False,
                            error_mapa=str(error)
                        )

                orden,motivo = permiso()

                cambiar(mensaje=motivo)

                if armado and orden!=anterior:

                    enviar("STOP","OK STOP")
                    armado = False
                    anterior = None

                if orden is None:

                    ahora_bip = time.monotonic()

                    if (
                        not salir.is_set()
                        and voz_manual_lista.is_set()
                        and not armado
                        and ahora_bip >= proximo_bip
                    ):
                        enviar("BEEP", "OK BEEP")
                        bips_restantes -= 1

                        if bips_restantes == 0:
                            bips_restantes = 2
                            proximo_bip = ahora_bip + 2.8
                        else:
                            proximo_bip = ahora_bip + 0.2

                    continue

                # Posponer avisos mientras existe movimiento.
                bips_restantes = 2
                proximo_bip = time.monotonic() + 3.0

                # Revalidar antes de habilitar motores.

                if permiso()[0]!=orden:
                    continue

                if not armado:

                    enviar("ARM","OK ARM")

                    armado = True
                    anterior = orden
                    renovacion = 0.0

                # Revalidar inmediatamente antes del envio.

                if permiso()[0]!=orden:

                    enviar("STOP","OK STOP")

                    armado = False
                    anterior = None

                    continue

                ahora = time.monotonic()

                if ahora>=renovacion:

                    valores = tuple(
                        PWM*v for v in MOVIMIENTOS[orden]
                    )

                    comando = "M,{},{},{},{}".format(
                        *valores
                    )

                    enviar(comando,"OK USB")

                    renovacion = ahora+0.10

            if conectado:
                enviar("STOP", "OK STOP")
                cierre_correcto = True

        except Exception as error:

            cambiar(
                mensaje="ERROR: "+str(error),
                listo=False
            )

        finally:

            desactivar()
            salir.set()

            if proceso_voz_manual is not None:
                try:
                    lidar.cerrar_proceso(proceso_voz_manual)
                except Exception:
                    cierre_correcto = False

            if conectado or esp32.conexion is not None:

                try:
                    esp32.cerrar()
                except Exception:
                    cierre_correcto = False

            if angular_iniciado:
                try:
                    angular.detener()
                except Exception:
                    cierre_correcto = False

            if lidar_iniciado:
                try:
                    lidar.detener()
                except Exception:
                    cierre_correcto = False

            if hilo_camara is not None:
                hilo_camara.join()

            if descriptor is not None:
                os.close(descriptor)

            cambiar(listo=False)

            if cierre_correcto:
                cierre_manual_ok.set()

            terminado.set()


    # ==================================
    # TECLADO Y PARADA
    # ==================================


    teclado_activo = {
        "tecla":None,
        "liberacion":None
    }

    def cancelar_liberacion():

        pendiente = teclado_activo["liberacion"]

        if pendiente is not None:

            ventana.after_cancel(pendiente)
            teclado_activo["liberacion"] = None

    joy = {
        "fd": None,
        "ejes": {},
        "botones": {},
        "tecla": None,
        "preparado": False,
        "proximo": 0.0
    }

    def pulsar(evento, desde_joystick=False):

        auto_manual[0] = False

        tecla = evento.keysym.lower()

        if tecla in ("space","escape"):
            desactivar()
            return "break"

        if tecla not in TECLAS:
            return

        if joy["tecla"] is not None and not desde_joystick:
            return "break"

        actual = teclado_activo["tecla"]

        if actual is not None and actual != tecla:

            with bloqueo:
                estado["orden"] = None
                estado["vence"] = 0.0
                estado["inhibido"] = True

            return "break"

        cancelar_liberacion()

        with bloqueo:

            if not estado["habilitado"]:
                return "break"

            ahora = time.monotonic()
            nueva = actual is None

            if nueva:

                teclado_activo["tecla"] = tecla

                estado["inicio_pulso"] = ahora
                estado["inhibido"] = False

            if (
                estado["inhibido"]
                or ahora-estado["inicio_pulso"] >= 1.5
            ):

                estado["orden"] = None
                estado["vence"] = 0.0
                estado["inhibido"] = True

                return "break"

            estado["ultima_tecla"] = ahora
            estado["orden"] = TECLAS[tecla]

            estado["vence"] = min(
                ahora+(0.55 if nueva else 0.30),
                estado["inicio_pulso"]+1.5
            )

        return "break"

    def confirmar_liberacion():

        teclado_activo["liberacion"] = None
        teclado_activo["tecla"] = None

        detener()

    def soltar(evento):

        tecla = evento.keysym.lower()

        if tecla not in TECLAS:
            return

        if joy["tecla"] is not None:
            return "break"

        if tecla == teclado_activo["tecla"]:

            cancelar_liberacion()

            # Filtrar liberaciones artificiales
            # causadas por la repeticion de X11/VNC.

            teclado_activo["liberacion"] = ventana.after(
                35, confirmar_liberacion
            )

        return "break"

    def soltar_joystick():
        if joy["tecla"] is not None:
            joy["tecla"] = None
            cancelar_liberacion()
            confirmar_liberacion()

    def cerrar_joystick():
        soltar_joystick()
        joy["preparado"] = False

        if joy["fd"] is not None:
            os.close(joy["fd"])
            joy["fd"] = None

        joy["ejes"].clear()
        joy["botones"].clear()
        joy["proximo"] = time.monotonic() + 1.0

    def mostrar_estado_joy(texto, color="#eab308"):

        if not salir.is_set():
            etiqueta_joystick.config(
                text=texto,
                fg=color
            )

    def leer_joystick():

        import struct
        from types import SimpleNamespace

        if salir.is_set():
            cerrar_joystick()
            return

        try:
            if joy["fd"] is None:
                if time.monotonic() < joy["proximo"]:
                    return

                joy["fd"] = os.open(
                    "/dev/input/js0",
                    os.O_RDONLY | os.O_NONBLOCK
                )

            for _ in range(128):
                try:
                    datos = os.read(joy["fd"], 8)
                except BlockingIOError:
                    break

                if len(datos) != 8:
                    raise OSError("Joystick desconectado")

                t, valor, tipo, numero = struct.unpack(
                    "IhBB", datos
                )

                tipo &= 0x7f

                if tipo == 1:
                    joy["botones"][numero] = bool(valor)

                elif tipo == 2:
                    joy["ejes"][numero] = valor / 32767.0
            else:
                raise OSError("Exceso de eventos")

            e = joy["ejes"]
            b = joy["botones"]

            if not all(n in e for n in (0, 1, 2, 3)):

                mostrar_estado_joy(
                    "JOYSTICK: ESPERANDO EJES"
                )
                return

            # Ambos sticks tienen las mismas funciones.
            x = max(
                (e.get(0, 0), e.get(2, 0)),
                key=abs
            )

            y = max(
                (e.get(1, 0), e.get(3, 0)),
                key=abs
            )

            tecla = None

            if max(abs(x), abs(y)) > 0.35:
                if abs(y) >= abs(x):
                    tecla = "w" if y < 0 else "s"
                else:
                    tecla = "a" if x < 0 else "d"

            foco = ventana.focus_get()

            with bloqueo:
                habilitado = (
                    estado["habilitado"]
                    and estado["listo"]
                )

            if (
                not habilitado
                or foco is None
                or foco.winfo_toplevel() != ventana
            ):
                soltar_joystick()
                joy["preparado"] = False

                mostrar_estado_joy(
                    "JOYSTICK: MOTORES DESHABILITADOS"
                    if not habilitado
                    else "JOYSTICK: SELECCIONA ESTA VENTANA"
                )

                return

            # No interferir con el teclado.
            if (
                joy["tecla"] is None
                and teclado_activo["tecla"] is not None
            ):
                joy["preparado"] = False
                return

            # Exigir controles neutros antes de habilitar.
            if not joy["preparado"]:
                soltar_joystick()
                if tecla is None:

                    joy["preparado"] = True

                    mostrar_estado_joy(
                        "JOYSTICK LISTO", "#22c55e"
                    )

                else:

                    mostrar_estado_joy(
                        "SUELTA AMBOS STICKS"
                    )

                return

            if tecla is None:

                soltar_joystick()

                mostrar_estado_joy(
                    "JOYSTICK LISTO", "#22c55e"
                )

                return

            if joy["tecla"] not in (None, tecla):
                soltar_joystick()
                joy["preparado"] = False
                return

            joy["tecla"] = tecla

            mostrar_estado_joy(
                "JOYSTICK: ORDEN " + tecla.upper(),
                "#38bdf8"
            )

            # Reutilizar exactamente el control WASD.
            pulsar(
                SimpleNamespace(keysym=tecla),
                desde_joystick=True
            )

        except OSError as error:

            cerrar_joystick()

            mostrar_estado_joy(
                "JOYSTICK NO DISPONIBLE",
                "#f87171"
            )

            print(
                "[JOYSTICK]", str(error),
                flush=True
            )

        except Exception as error:

            desactivar()
            cerrar_joystick()

            mostrar_estado_joy(
                "ERROR JOYSTICK",
                "#f87171"
            )

            print(
                "[JOYSTICK] ERROR:", repr(error),
                flush=True
            )

        finally:
            if not salir.is_set():
                ventana.after(40, leer_joystick)

    def comprobar_foco():

        foco = ventana.focus_get()

        if foco is None or foco.winfo_toplevel()!=ventana:
            desactivar()

    ventana.bind("<KeyPress>",pulsar)
    ventana.bind("<KeyRelease>",soltar)

    ventana.bind(
        "<FocusOut>",
        lambda e:ventana.after_idle(comprobar_foco)
    )

    # ==================================
    # INTERFAZ GRAFICA
    # ==================================

    tk.Label(
        ventana,
        text="CONTROL MANUAL DE YORK",
        bg="#111827",
        fg="white",
        font=("Arial",22,"bold")
    ).pack(pady=10)

    informacion = tk.Label(
        ventana,
        text="Inicializando...",
        bg="#111827",
        fg="#eab308",
        font=("Arial",12,"bold")
    )

    informacion.pack(fill="x",pady=5)

    cuerpo = tk.Frame(
        ventana,bg="#111827"
    )

    cuerpo.pack(
        fill="both",expand=True,padx=12,pady=8
    )

    camara_panel = tk.Label(
        cuerpo,
        text="CAMARA EN ESPERA",
        bg="#030712",
        fg="white"
    )

    camara_panel.pack(
        side="left",fill="both",expand=True
    )

    lateral = tk.Frame(
        cuerpo,bg="#1e293b",width=300
    )

    lateral.pack(
        side="right",fill="y",padx=(10,0)
    )

    tk.Label(
        lateral,
        text="WASD / FLECHAS / JOYSTICK",
        bg="#1e293b",
        fg="#38bdf8",
        font=("Arial",12,"bold")
    ).pack(padx=12,pady=12)

    etiqueta_joystick = tk.Label(
        lateral,
        text="BUSCANDO JOYSTICK...",
        bg="#1e293b",
        fg="#eab308",
        font=("Arial",10,"bold"),
        wraplength=240
    )

    etiqueta_joystick.pack(
        fill="x", padx=8, pady=4
    )

    teclado = tk.Frame(
        lateral,bg="#1e293b"
    )

    teclado.pack(pady=10)

    for texto,fila,columna in (
        ("W / ARRIBA",0,1),
        ("A / IZQ.",1,0),
        ("S / ATRAS",1,1),
        ("D / DER.",1,2)
    ):

        tk.Label(
            teclado,
            text=texto,
            bg="#334155",
            fg="white",
            padx=8,
            pady=12
        ).grid(
            row=fila,column=columna,
            padx=3,pady=3
        )

    tk.Label(
        lateral,
        text=(
            "ESPACIO / ESC: PARAR Y DESACTIVAR\n"
            "Suelta la tecla para detenerte.\n"
            "PWM: 15\n"
            "Proteccion LiDAR: 39 cm"
        ),
        justify="center",
        bg="#1e293b",
        fg="white"
    ).pack(pady=15)

    def abrir_mapa():

        auto_manual[0] = False

        desactivar()

        if estado["mapa"]:

            mostrar_mapa()

        elif estado["listo"]:

            solicitar_mapa.set()

    boton_mapa = tk.Button(
        lateral,
        text="ABRIR MAPA",
        command=abrir_mapa,
        bg="#334155",
        fg="white"
    )

    boton_mapa.pack(
        fill="x",padx=10,pady=10
    )

    def mostrar_mapa():

        try:

            if visor[0] is None:

                from mapa_ventana_york import VentanaMapaYork

                visor[0] = VentanaMapaYork(
                    ventana,
                    lateral,
                    lambda:None if salir.is_set() else lidar.ros,
                    carpeta.name
                )

                # Conservar solamente el boton original.
                visor[0].boton.pack_forget()

            visor[0].abrir()

        except Exception as error:

            cambiar(error_mapa=str(error))

    motor_estado = tk.Label(
        lateral,
        text="MOTORES DESACTIVADOS",
        bg="#1e293b",
        fg="#eab308"
    )

    motor_estado.pack(pady=10)

    def habilitar():

        auto_manual[0] = False
        joy["preparado"] = False
        ventana.focus_set()

        with bloqueo:

            if not estado["listo"]:
                return

            if estado["imagen"] is None:
                return

            if not 0 <= (
                time.monotonic()-estado["mostrada"]
            ) <= 0.5:
                return

            estado["habilitado"] = True
            estado["orden"] = None
            estado["vence"] = 0.0

        ventana.focus_set()

    boton_activar = tk.Button(
        lateral,
        text="ACTIVAR MOTORES",
        command=habilitar,
        bg="#166534",
        fg="white",
        state="disabled"
    )

    boton_activar.pack(
        fill="x",padx=10,pady=5
    )

    def desactivar_manual():

        auto_manual[0] = False
        desactivar()

    tk.Button(
        lateral,
        text="DESACTIVAR MOTORES",
        command=desactivar_manual,
        bg="#991b1b",
        fg="white"
    ).pack(
        fill="x",padx=10,pady=5
    )

    cerrando = [False]
    mapa_abierto = [False]
    ultima_imagen = [None]

    def cerrar():

        if cerrando[0]:
            return

        cerrando[0] = True
        desactivar()
        cerrar_joystick()
        salir.set()

        if visor[0] is not None:
            visor[0].cerrar()

        informacion.config(
            text="Deteniendo sistema..."
        )

    tk.Button(
        lateral,
        text="VOLVER AL MENU",
        command=cerrar,
        bg="#334155",
        fg="white"
    ).pack(
        fill="x",padx=10,pady=15
    )

    ventana.protocol(
        "WM_DELETE_WINDOW",cerrar
    )

    def actualizar():

        if cambio_autonomo.is_set() and not cerrando[0]:
            cerrar()

        if cerrando[0] and terminado.is_set():

            ventana.destroy()
            carpeta.cleanup()
            padre.deiconify()

            if cambio_autonomo.is_set() and cierre_manual_ok.is_set():
                from modo_autonomo import abrir_autonomo
                padre.after(
                    150,
                    lambda: abrir_autonomo(padre, desde_voz=True)
                )

            return

        with bloqueo:
            datos = dict(estado)

        informacion.config(
            text=datos["mensaje"]
        )

        activo = datos["habilitado"]

        motor_estado.config(
            text=(
                "MOTORES HABILITADOS"
                if activo else
                "MOTORES DESACTIVADOS"
            ),
            fg="#22c55e" if activo else "#eab308"
        )

        foto = datos["imagen"]

        imagen_vigente = (
            foto is not None
            and 0 <= time.monotonic()-foto[0] <= 0.5
        )

        boton_activar.config(
            state=(
                "normal"
                if datos["listo"]
                and imagen_vigente
                and not activo
                and not cerrando[0]
                else "disabled"
            )
        )

        if imagen_vigente:

            t,rgb = foto

            if t!=ultima_imagen[0]:

                imagen = Image.fromarray(rgb)

                imagen.thumbnail((760,540))

                ph = ImageTk.PhotoImage(
                    imagen,
                    master=ventana
                )

                camara_panel.config(
                    image=ph,text=""
                )

                camara_panel.image = ph

                ultima_imagen[0] = t

                cambiar(mostrada=t)

        else:

            cambiar(mostrada=0.0)
            desactivar()

            camara_panel.config(
                image="",
                text="CAMARA SIN IMAGEN VALIDA"
            )

            camara_panel.image = None

        if (
            datos["mapa"]
            and not mapa_abierto[0]
            and not cerrando[0]
        ):

            mapa_abierto[0] = True
            mostrar_mapa()

        if datos["error_mapa"]:

            boton_mapa.config(
                text="MAPA NO DISPONIBLE"
            )

        # Activacion automatica una sola vez.
        # Nunca reactivar despues de una parada voluntaria.

        if (
            auto_manual[0]
            and voz_manual_lista.is_set()
            and datos["listo"]
            and imagen_vigente
            and not cerrando[0]
            and not salir.is_set()
        ):

            foco = ventana.focus_get()
            zona, distancia = lidar.consultar()

            if (
                foco is not None
                and foco.winfo_toplevel() == ventana
                and zona == "DESPEJADO"
                and distancia is not None
                and math.isfinite(distancia)
                and distancia > 0.39
            ):

                habilitar()

        ventana.after(80,actualizar)

    threading.Thread(
        target=ejecutar,
        daemon=False
    ).start()

    ventana.focus_set()
    ventana.after(40, leer_joystick)
    actualizar()
