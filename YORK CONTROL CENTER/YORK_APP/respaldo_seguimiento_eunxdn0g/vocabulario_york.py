# -*- coding: utf-8 -*-

import json

from usuarios_york import usuarios_por_nombre

COMANDOS = [

    "york rápido",
    "york lento",
    "york normal",
    "york velocidad",


    # Saludo
    "york hola",
    "york saluda",

    # Parada
    "york para",
    "york alto",
    "york detente",
    "york quieto",
    "detente",
    "quieto",

    # Movimiento
    "york avanza",
    "york retrocede",

    # Giros
    "york derecha",
    "york izquierda",
    "york gira a la derecha",
    "york gira a la izquierda",
    "york vuelta",
    "york media vuelta",
    "york vuelta completa",
    "york círculo",

    # Seguimiento
    "york sígueme",
    "york ven",
    "york busca",

    # Descanso
    "york descansa",
    "york despierta",

    # Mapeo
    "york mapa",
    "york mapea",
    "york crea un mapa",
    "york inicia el mapa",
    "york guarda el mapa",

    # Navegacion
    "york explora",
    "york continúa",

    # Personalidad
    "york ladra",

    # Instrucciones negativas
    "york no avances",
    "york no gires",
    "york no te muevas",

    # Palabras desconocidas
    "[unk]"
]


def obtener_vocabulario():

    return json.dumps(
        COMANDOS,
        ensure_ascii=False
    )


_vocabulario_original = obtener_vocabulario

def obtener_vocabulario():

    import json

    palabras = json.loads(_vocabulario_original())

    adicionales = [
        "para",
        "alto",
        "quieto",
        "detente",
        "stop",
        "york alto",
        "york quieto",
        "york detente",
        "york stop"
    ]

    return json.dumps(
        list(dict.fromkeys(palabras + adicionales)),
        ensure_ascii=False
    )


_vocabulario_45 = obtener_vocabulario

def obtener_vocabulario():

    import json

    palabras = json.loads(_vocabulario_45())

    nuevas = [
        "york media vuelta",
        "york media derecha",
        "york media izquierda",
        "york media vuelta izquierda",
        "york media vuelta derecha"
    ]

    seguimiento = [
        "york {} a {}".format(verbo, nombre)
        for nombre, usuarios in usuarios_por_nombre().items()
        if len(usuarios) == 1
        for verbo in ("sigue", "siga")
    ]

    return json.dumps(
        list(dict.fromkeys(palabras + nuevas + seguimiento)),
        ensure_ascii=False
    )
