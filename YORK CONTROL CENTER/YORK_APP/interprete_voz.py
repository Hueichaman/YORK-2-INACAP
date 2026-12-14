# -*- coding: utf-8 -*-

import re

from usuarios_york import normalizar, resolver_nombre_hablado


def interpretar(texto):

    # =====================================
    # NORMALIZAR TEXTO
    # =====================================

    texto = normalizar(texto)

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

        if siguientes[0] in ("sigue", "siga"):
            if palabras.count("york") != 1:
                return None, None
            nombre = siguientes[1:]
            if nombre and nombre[0] == "a":
                nombre = nombre[1:]
            usuario = resolver_nombre_hablado(" ".join(nombre))
            encontradas.append(("SEGUIR", usuario) if usuario else (None, None))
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


_interpretar_canto_original = interpretar

def interpretar(texto):

    orden = " ".join(texto.lower().split())

    if orden in (
        "york canta",
        "york cantar",
        "york canta una cancion",
        "york canta una canción"
    ):
        return "CANTAR", None

    return _interpretar_canto_original(texto)


# EFECTOS SONOROS YORK

def efecto_sonoro(texto):

    orden = " ".join(normalizar(texto).split())

    if orden == "york insulta":
        return "INSULTA"

    if orden in (
        "york autodestruccion",
        "york auto destruccion"
    ):
        return "AUTODESTRUCCION"

    return None


_interpretar_sonidos_original = interpretar

def interpretar(texto):

    if efecto_sonoro(texto) is not None:
        return "CANTAR", None

    return _interpretar_sonidos_original(texto)


_efecto_emociones_original = efecto_sonoro

def efecto_sonoro(texto):

    orden = " ".join(normalizar(texto).split())

    emociones = {
        "york feliz": "FELIZ",
        "york triste": "TRISTE",
        "york enojado": "ENOJADO",
        "york asustado": "ASUSTADO",
        "york cansado": "CANSADO"
    }

    if orden in emociones:
        return emociones[orden]

    return _efecto_emociones_original(texto)


# COMANDOS SONOROS AMPLIADOS

_efecto_alias_original = efecto_sonoro

def efecto_sonoro(texto):

    import unicodedata

    orden = "".join(
        c for c in unicodedata.normalize(
            "NFD", texto.lower()
        )
        if unicodedata.category(c) != "Mn"
    )

    orden = " ".join(orden.split())

    if orden in (
        "york autodestruccion",
        "york auto destruccion",
        "york destruyete",
        "york autodestruyete",
        "york auto destruyete",
        "york destruyete a ti mismo",
        "york auto destrullete"
    ):
        return "AUTODESTRUCCION"

    if orden == "york insulta":
        return "INSULTA"

    return _efecto_alias_original(texto)


from alias_voz_york import canonizar

_interpretar_natural_york = interpretar

def interpretar(texto):
    return _interpretar_natural_york(canonizar(texto))

if "efecto_sonoro" in globals():

    _efecto_natural_york = efecto_sonoro

    def efecto_sonoro(texto):
        return _efecto_natural_york(canonizar(texto))


# CAMBIO DE MODO POR VOZ
_interpretar_modos_original = interpretar

def interpretar(texto):
    orden = " ".join(normalizar(texto).split())

    if orden == "york modo manual":
        return "MODO_MANUAL", None

    if orden == "york modo autonomo":
        return "MODO_AUTONOMO", None

    return _interpretar_modos_original(texto)


# YORK_SERVO_VOZ_V1
_interpretar_antes_servo = interpretar

def interpretar(texto):
    orden = " ".join(normalizar(texto).split())
    comandos_camara = {'york arriba': ('CAMARA_RELATIVA', 30), 'york abajo': ('CAMARA_RELATIVA', -30), 'york arriba maximo': ('CAMARA_ABSOLUTA', 105), 'york arriba tope': ('CAMARA_ABSOLUTA', 105), 'york abajo minimo': ('CAMARA_ABSOLUTA', 0), 'york abajo tope': ('CAMARA_ABSOLUTA', 0), 'york abajo maximo': ('CAMARA_ABSOLUTA', 0)}

    if orden in comandos_camara:
        return comandos_camara[orden]

    return _interpretar_antes_servo(texto)


# YORK_SERVO_ALIAS_V2
_interpretar_servo_anterior = interpretar

def interpretar(texto):
    orden = " ".join(normalizar(texto).split())
    alias_camara = {'york sube': ('CAMARA_RELATIVA', 30), 'york baja': ('CAMARA_RELATIVA', -30), 'york sube maximo': ('CAMARA_ABSOLUTA', 105), 'york sube tope': ('CAMARA_ABSOLUTA', 105), 'york baja minimo': ('CAMARA_ABSOLUTA', 0), 'york baja maximo': ('CAMARA_ABSOLUTA', 0), 'york baja tope': ('CAMARA_ABSOLUTA', 0)}

    if orden in alias_camara:
        return alias_camara[orden]

    return _interpretar_servo_anterior(texto)
