# -*- coding: utf-8 -*-

import os
import re
import unicodedata

RUTA = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "personas"
)


# Alias de voz del modelo local para nombres fuera de su léxico.
ALIAS_VOZ = {"huey cha": "hueicha", "persona uno": "hueicha", "persona 1": "hueicha"}


def nombre_hablado(nombre):
    texto = re.sub(r"[^\w\s]", " ", str(nombre).lower())
    return " ".join(texto.split())


def normalizar(nombre):

    texto = str(nombre).lower().strip()

    texto = unicodedata.normalize("NFD", texto)

    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    return nombre_hablado(texto)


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


def resolver_nombre_hablado(nombre):
    grupos = usuarios_por_nombre()
    nombre = normalizar(nombre)
    coincidencias = grupos.get(nombre, [])
    destino = ALIAS_VOZ.get(nombre)
    if destino is not None:
        coincidencias = set(coincidencias + grupos.get(destino, []))
    if len(coincidencias) == 1:
        return next(iter(coincidencias))
    return None


def nombres_de_voz():
    grupos = usuarios_por_nombre()
    nombres = {}
    for clave, usuarios in grupos.items():
        if len(usuarios) == 1:
            nombres[clave] = usuarios[0]
            nombres[nombre_hablado(usuarios[0])] = usuarios[0]

    for alias, destino in ALIAS_VOZ.items():
        coincidencias = set(grupos.get(alias, []) + grupos.get(destino, []))
        if len(coincidencias) == 1 and len(grupos.get(destino, [])) == 1:
            nombres[alias] = next(iter(coincidencias))
        elif len(coincidencias) > 1:
            nombres.pop(alias, None)

    return [nombre for nombre in nombres if not any(palabra.isdigit() for palabra in nombre.split())]


def buscar_usuario(nombre):

    buscado = normalizar(nombre)

    coincidencias = usuarios_por_nombre().get(buscado, [])

    if len(coincidencias) == 1:
        return coincidencias[0]

    return None
