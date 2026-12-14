# -*- coding: utf-8 -*-

import os
import time
import signal
import fcntl
import subprocess
from pathlib import Path

RUTA = Path(__file__).resolve().parent


def buscar_procesos(nombre):

    encontrados = []

    for carpeta in Path("/proc").iterdir():

        if not carpeta.name.isdigit():
            continue

        pid = int(carpeta.name)

        if pid == os.getpid():
            continue

        try:
            if carpeta.stat().st_uid != os.getuid():
                continue

            argumentos = (carpeta / "cmdline").read_bytes().split(b"\0")
            cwd = (carpeta / "cwd").resolve()

            for argumento in argumentos[1:]:
                texto = os.fsdecode(argumento)

                if Path(texto).name != nombre:
                    continue

                archivo = (cwd / texto).resolve()

                if archivo == RUTA / nombre:
                    encontrados.append(pid)
                    break

        except OSError:
            continue

    return encontrados


def cerrar_procesos(nombre):

    procesos = buscar_procesos(nombre)

    for pid in procesos:
        try:
            print("[SESION] Cerrando {} PID {}".format(nombre, pid))
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    limite = time.monotonic() + 20

    while time.monotonic() < limite:

        if not buscar_procesos(nombre):
            return

        time.sleep(0.2)

    raise RuntimeError("No se pudo cerrar: " + nombre)


def preparar_sesion():

    servicio = subprocess.call(
        ["systemctl", "is-active", "--quiet", "york.service"]
    )

    if servicio == 0:
        raise RuntimeError(
            "Detener primero york.service"
        )

    ruta = "/tmp/york-inicio-{}.lock".format(os.getuid())

    with open(ruta, "a") as bloqueo:

        fcntl.flock(bloqueo, fcntl.LOCK_EX | fcntl.LOCK_NB)

        cerrar_procesos("york_continuo.py")
        cerrar_procesos("york_autonomo.py")
        cerrar_procesos("york_app.py")

        for nombre in (
            "reconocimiento_facial.py",
            "prueba_voz.py",
            "puente_lidar.py",
            "puente_orientacion.py"
        ):
            cerrar_procesos(nombre)

        ruta_control = "/tmp/york-control-{}.lock".format(os.getuid())

        with open(ruta_control, "a") as control:
            fcntl.flock(
                control,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        print("[SESION] Nueva sesion autorizada")
