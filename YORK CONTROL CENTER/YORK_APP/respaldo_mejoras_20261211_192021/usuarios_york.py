# -*- coding: utf-8 -*-

import os
import json
import tempfile
import subprocess
import sys
import re
import unicodedata

RUTA = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "personas"
)


PALABRAS_RESERVADAS = frozenset((
    "york", "para", "alto", "detener", "detente", "quieto", "stop",
    "no", "nunca", "tampoco"
))
ARCHIVO_ALIAS = "alias_voz.json"


def leer_aliases(usuario):
    archivo = os.path.join(RUTA, usuario, ARCHIVO_ALIAS)
    try:
        with open(archivo, encoding="utf-8") as entrada:
            aliases = json.load(entrada)
        if isinstance(aliases, list) and all(isinstance(x, str) for x in aliases):
            return aliases
    except (OSError, ValueError):
        pass
    return []


def _nombres_ocupados(excepto=None):
    ocupados = set()
    for usuario in os.listdir(RUTA) if os.path.isdir(RUTA) else ():
        if usuario == excepto or not os.path.isdir(os.path.join(RUTA, usuario)):
            continue
        ocupados.add(normalizar(usuario))
        ocupados.update(normalizar(alias) for alias in leer_aliases(usuario))
    return ocupados


def validar_nombre_registro(usuario):
    clave = normalizar(usuario)
    if not clave or clave in _nombres_ocupados(excepto=usuario):
        raise ValueError("El nombre es ambiguo con un nombre o alias existente")


def palabras_fuera_del_lexico(palabras):
    base = os.path.dirname(os.path.abspath(__file__))
    entorno = os.environ.copy()
    biblioteca = os.path.join(base, "librerias", "voz", "usr", "lib", "aarch64-linux-gnu")
    entorno["LD_LIBRARY_PATH"] = biblioteca + (
        ":" + entorno["LD_LIBRARY_PATH"] if entorno.get("LD_LIBRARY_PATH") else ""
    )
    codigo = (
        "import json,sys; from vosk import Model,SetLogLevel; SetLogLevel(-1); "
        "m=Model(sys.argv[1]); print(json.dumps([p for p in json.load(sys.stdin) "
        "if m.vosk_model_find_word(p)<0]))"
    )
    ruta_modelo = os.path.join(base, "modelos", "vosk-model-small-es-0.42")
    salida = subprocess.run(
        [sys.executable, "-B", "-c", codigo, ruta_modelo],
        input=json.dumps(sorted(set(palabras))), universal_newlines=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
        timeout=25, env=entorno
    )
    return json.loads(salida.stdout)


def guardar_aliases(usuario, aliases, revisar_lexico=palabras_fuera_del_lexico):
    if usuario not in obtener_usuarios():
        raise ValueError("Selecciona una persona con fotos registradas")
    validar_nombre_registro(usuario)
    ocupados = _nombres_ocupados(excepto=usuario)
    vistos = {normalizar(usuario)}
    resultado = []
    for alias in aliases:
        hablado = nombre_hablado(alias)
        clave = normalizar(hablado)
        if (
            not clave or clave in ocupados or clave in vistos
            or any(p in PALABRAS_RESERVADAS or p.isdigit() for p in clave.split())
        ):
            raise ValueError("Alias ambiguo o reservado: " + alias)
        resultado.append(hablado)
        vistos.add(clave)
    faltan = revisar_lexico(p for a in resultado for p in a.split()) if resultado else []
    if faltan:
        raise ValueError("Palabras fuera del léxico de Vosk: " + ", ".join(faltan))

    carpeta = os.path.join(RUTA, usuario)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=carpeta, delete=False
    ) as archivo:
        temporal = archivo.name
        try:
            json.dump(resultado, archivo, ensure_ascii=False)
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
            os.replace(temporal, os.path.join(carpeta, ARCHIVO_ALIAS))
        finally:
            if os.path.exists(temporal):
                os.unlink(temporal)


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


def archivos_foto(carpeta):
    return [
        nombre for nombre in sorted(os.listdir(carpeta))
        if nombre.lower().endswith((".jpg", ".jpeg", ".png"))
        and os.path.isfile(os.path.join(carpeta, nombre))
    ]


def obtener_usuarios():

    if not os.path.isdir(RUTA):
        return []

    usuarios = []

    for nombre in sorted(os.listdir(RUTA)):

        carpeta = os.path.join(RUTA, nombre)

        if not os.path.isdir(carpeta):
            continue

        if archivos_foto(carpeta):
            usuarios.append(nombre)

    return usuarios


def usuarios_por_nombre():
    grupos = {}
    for usuario in obtener_usuarios():
        nombre = normalizar(usuario)
        if nombre:
            grupos.setdefault(nombre, []).append(usuario)
    return grupos


def _vocabulario_registrado():
    grupos = usuarios_por_nombre()
    for usuarios in list(grupos.values()):
        if len(usuarios) != 1:
            continue
        usuario = usuarios[0]
        for alias in leer_aliases(usuario):
            clave = normalizar(alias)
            if clave and usuario not in grupos.setdefault(clave, []):
                grupos[clave].append(usuario)
    return grupos


def resolver_nombre_hablado(nombre):
    coincidencias = _vocabulario_registrado().get(normalizar(nombre), [])
    return coincidencias[0] if len(coincidencias) == 1 else None


def nombres_de_voz():
    nombres = set()
    for clave, usuarios in _vocabulario_registrado().items():
        if len(usuarios) != 1 or any(
            p.isdigit() or p in PALABRAS_RESERVADAS for p in clave.split()
        ):
            continue
        nombres.add(clave)
        usuario = usuarios[0]
        variantes = [nombre_hablado(usuario)] + leer_aliases(usuario)
        nombres.update(v for v in variantes if normalizar(v) == clave)
    return sorted(nombres)


def buscar_usuario(nombre):

    buscado = normalizar(nombre)

    coincidencias = usuarios_por_nombre().get(buscado, [])

    if len(coincidencias) == 1:
        return coincidencias[0]

    return None
