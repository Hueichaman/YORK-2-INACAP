# -*- coding: utf-8 -*-

import os
import re
import unicodedata

RUTA = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "personas"
)


def normalizar(nombre):

    texto = str(nombre).lower().strip()

    texto = unicodedata.normalize("NFD", texto)

    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    texto = re.sub(r"[^\w\s]", " ", texto)
    return " ".join(texto.split())


def obtener_usuarios():

    if not os.path.isdir(RUTA):
        return []

    usuarios = []

    for nombre in sorted(os.listdir(RUTA)):

        carpeta = os.path.join(RUTA, nombre)

        if not os.path.isdir(carpeta):
            continue

        fotos = [
            archivo for archivo in os.listdir(carpeta)
            if archivo.lower().endswith(
                (".jpg", ".jpeg", ".png")
            )
        ]

        if fotos:
            usuarios.append(nombre)

    return usuarios


def usuarios_por_nombre():
    grupos = {}
    for usuario in obtener_usuarios():
        nombre = normalizar(usuario)
        if nombre:
            grupos.setdefault(nombre, []).append(usuario)
    return grupos


def buscar_usuario(nombre):

    buscado = normalizar(nombre)

    coincidencias = usuarios_por_nombre().get(buscado, [])

    if len(coincidencias) == 1:
        return coincidencias[0]

    return None
