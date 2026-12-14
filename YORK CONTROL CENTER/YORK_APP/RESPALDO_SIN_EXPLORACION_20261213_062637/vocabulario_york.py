# -*- coding: utf-8 -*-

import json

from usuarios_york import nombres_de_voz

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

def obtener_vocabulario(palabra_disponible=None):

    import json

    palabras = [
        palabra for palabra in json.loads(_vocabulario_45())
        if palabra not in ("para", "alto", "quieto", "stop", "detente")
    ]

    nuevas = [
        "york media vuelta",
        "york media derecha",
        "york media izquierda",
        "york media vuelta izquierda",
        "york media vuelta derecha"
    ]

    seguimiento = [
        "york {} a {}".format(verbo, nombre)
        for nombre in nombres_de_voz()
        for verbo in ("sigue", "siga")
    ]

    if palabra_disponible is not None:
        seguimiento = [
            frase for frase in seguimiento
            if all(palabra_disponible(palabra) for palabra in frase.split())
        ]

    return json.dumps(
        list(dict.fromkeys(palabras + nuevas + seguimiento)),
        ensure_ascii=False
    )


_vocabulario_canto_original = obtener_vocabulario

def obtener_vocabulario(*args, **kwargs):
    import json

    palabras = json.loads(
        _vocabulario_canto_original(*args, **kwargs)
    )

    palabras += [
        "york canta",
        "york cantar",
        "york canta una cancion"
    ]

    return json.dumps(
        list(dict.fromkeys(palabras)),
        ensure_ascii=False
    )


_vocabulario_sonidos_original = obtener_vocabulario

def obtener_vocabulario(palabra_disponible=None):

    palabras = json.loads(
        _vocabulario_sonidos_original(palabra_disponible)
    )

    grupos = (
        ("york insulta",),
        (
            "york autodestrucción",
            "york auto destrucción",
            "york autodestruccion",
            "york auto destruccion"
        )
    )

    for grupo in grupos:

        disponibles = [
            frase for frase in grupo
            if palabra_disponible is None
            or all(
                palabra_disponible(p)
                for p in frase.split()
            )
        ]

        if not disponibles:
            print(
                "[VOZ] EFECTO NO DISPONIBLE EN MODELO: "
                + grupo[0],
                flush=True
            )

        palabras.extend(disponibles)

    return json.dumps(
        list(dict.fromkeys(palabras)),
        ensure_ascii=False
    )


_vocabulario_emociones_original = obtener_vocabulario

def obtener_vocabulario(palabra_disponible=None):

    palabras = json.loads(
        _vocabulario_emociones_original(
            palabra_disponible
        )
    )

    nuevas = [
        "york feliz",
        "york triste",
        "york enojado",
        "york asustado",
        "york cansado"
    ]

    for frase in nuevas:

        if palabra_disponible is None or all(
            palabra_disponible(p)
            for p in frase.split()
        ):
            palabras.append(frase)
        else:
            print(
                "[VOZ] EFECTO NO DISPONIBLE: " + frase,
                flush=True
            )

    return json.dumps(
        list(dict.fromkeys(palabras)),
        ensure_ascii=False
    )


_vocabulario_alias_original = obtener_vocabulario

def obtener_vocabulario(palabra_disponible=None):

    palabras = json.loads(
        _vocabulario_alias_original(palabra_disponible)
    )

    nuevas = [
        "york insulta",
        "york autodestruccion",
        "york autodestrucción",
        "york auto destruccion",
        "york auto destrucción",
        "york destruyete",
        "york destrúyete",
        "york autodestruyete",
        "york autodestrúyete",
        "york auto destruyete",
        "york auto destrúyete",
        "york destruyete a ti mismo"
    ]

    for frase in nuevas:

        if palabra_disponible is None or all(
            palabra_disponible(p)
            for p in frase.split()
        ):
            palabras.append(frase)

    return json.dumps(
        list(dict.fromkeys(palabras)),
        ensure_ascii=False
    )


from alias_voz_york import FRASES

_vocabulario_natural_york = obtener_vocabulario

def obtener_vocabulario(*args, **kwargs):

    import json

    palabras = json.loads(
        _vocabulario_natural_york(*args, **kwargs)
    )

    disponible = kwargs.get(
        "palabra_disponible",
        args[0] if args else None
    )

    for frase in FRASES:

        if disponible is None or all(
            disponible(p) for p in frase.split()
        ):
            palabras.append(frase)

    return json.dumps(
        list(dict.fromkeys(palabras)),
        ensure_ascii=False
    )
