# -*- coding: utf-8 -*-

import os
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


def buscar_usuario(nombre):

    buscado = normalizar(nombre)

    coincidencias = [
        usuario for usuario in obtener_usuarios()
        if normalizar(usuario) == buscado
    ]

    if len(coincidencias) == 1:
        return coincidencias[0]

    return None
