# -*- coding: utf-8 -*-

import unicodedata
import re


def interpretar(texto):

    # =====================================
    # NORMALIZAR TEXTO
    # =====================================

    texto = texto.lower().strip()

    texto = unicodedata.normalize("NFD", texto)

    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )

    texto = re.sub(r"[^\w\s]", " ", texto)
    texto = " ".join(texto.split())

    palabras = texto.split()

    # =====================================
    # PARADA PRIORITARIA
    # =====================================

    if any(p in palabras for p in (
        "quieto", "detente"
    )):
        return "DETENER", None

    if re.search(r"\byork\s+(para|alto|detener)\b", texto):
        return "DETENER", None

    # =====================================
    # BUSCAR EL NOMBRE YORK
    # =====================================

    if "york" not in palabras:
        return None, None

    # =====================================
    # VOCABULARIO AUTORIZADO
    # =====================================

    comandos = {

        "rapido": ("AUMENTAR_VELOCIDAD", None),
        "lento": ("DISMINUIR_VELOCIDAD", None),
        "normal": ("VELOCIDAD_NORMAL", None),
        "velocidad": ("CONSULTAR_VELOCIDAD", None),


        "circulo": ("GIRAR", 360),
        "mapa": ("MAPEAR", None),
        "busca": ("SEGUIR_USUARIO", None),


        # Saludos
        "hola": ("SALUDAR", None),
        "saluda": ("SALUDAR", None),

        # Seguimiento
        "ven": ("VENIR", None),
        "sigueme": ("SEGUIR_USUARIO", None),

        "sigue a persona uno": ("SEGUIR", "Hueicha"),
        "sigue a persona 1": ("SEGUIR", "Hueicha"),
        "sigue persona uno": ("SEGUIR", "Hueicha"),
        "siga a persona uno": ("SEGUIR", "Hueicha"),
        "siga persona uno": ("SEGUIR", "Hueicha"),
        "sigue a hueicha": ("SEGUIR", "Hueicha"),

        # Movimientos
        "avanza": ("AVANZAR", None),
        "retrocede": ("RETROCEDER", None),

        # Giros
        "derecha": ("GIRAR", -90),
        "gira a la derecha": ("GIRAR", -90),

        "izquierda": ("GIRAR", 90),
        "gira a la izquierda": ("GIRAR", 90),

        "gira": ("GIRAR", 180),
        "vuelta": ("GIRAR", 180),
        "media vuelta": ("GIRAR", 180),
        "media vuelta izquierda": ("GIRAR", 45),
        "media vuelta derecha": ("GIRAR", -45),
        "media derecha": ("GIRAR", -45),
        "media izquierda": ("GIRAR", 45),
        "date la vuelta": ("GIRAR", 180),

        "vuelta completa": ("GIRAR", 360),

        # Descanso
        "descansa": ("DESCANSAR", None),
        "despierta": ("DESPERTAR", None),

        # Mapeo
        "mapea": ("MAPEAR", None),
        "mapear": ("MAPEAR", None),
        "crea un mapa": ("MAPEAR", None),
        "creo mapa": ("MAPEAR", None),
        "inicia el mapa": ("MAPEAR", None),
        "hacer un mapa": ("MAPEAR", None),

        "guarda el mapa": ("GUARDAR_MAPA", None),

        # Navegacion
        "explora": ("EXPLORAR", None),
        "continua": ("CONTINUAR", None),

        # Personalidad
        "ladra": ("LADRAR", None),
        "la dra": ("LADRAR", None),
        "ladre": ("LADRAR", None)

    }

    # =====================================
    # PRIORIZAR INSTRUCCIONES LARGAS
    # =====================================

    ordenadas = sorted(
        comandos,
        key=lambda orden: len(orden.split()),
        reverse=True
    )

    # =====================================
    # EXTRAER INSTRUCCION
    # =====================================

    encontradas = []

    for i, palabra in enumerate(palabras):

        if palabra != "york":
            continue

        siguientes = palabras[i + 1:]

        if not siguientes:
            continue

        # Rechazar instrucciones negativas

        if any(p in siguientes for p in (
            "no", "nunca", "tampoco"
        )):
            continue

        for orden in ordenadas:

            partes = orden.split()
            cantidad = len(partes)

            if siguientes[:cantidad] == partes:

                resto = siguientes[cantidad:]

                # Rechazar instrucciones ambiguas
                if any(p in resto for p in (
                    "derecha", "izquierda", "avanza",
                    "retrocede", "gira", "vuelta",
                    "sigue", "sigueme"
                )):
                    break

                encontradas.append(comandos[orden])
                break

    # Ejecutar solamente una orden clara

    if len(encontradas) == 1:
        return encontradas[0]

    return None, None
