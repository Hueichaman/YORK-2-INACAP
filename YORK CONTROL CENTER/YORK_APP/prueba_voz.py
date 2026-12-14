# -*- coding: utf-8 -*-

import os
import json
import re
import time
import subprocess
import threading
import queue
import audioop
import select
import wave

from vosk import Model
from vosk import KaldiRecognizer
from vosk import SetLogLevel

from interprete_voz import interpretar
from vocabulario_york import obtener_vocabulario
from cerebro_york import CerebroYork


# =====================================
# CONFIGURACION
# =====================================

SetLogLevel(-1)

FRECUENCIA = 16000
BLOQUE_AUDIO = 1600  # 50 ms de PCM mono a 16 kHz

TIEMPO_ESTABILIDAD = 0.4
TIEMPO_DUPLICADO = 3.0

# Ocho bloques de 25 ms conservan el margen de 200 ms. Una discontinuidad o un bloque vencido
# invalida tambien la salida pendiente del decodificador.
EDAD_AUDIO_MAXIMA = 0.20
cola_audio = queue.Queue(maxsize=4)
bloqueo_audio = threading.Lock()
generacion_audio = 0
fin_audio = threading.Event()

ruta = os.path.dirname(os.path.abspath(__file__))

modelo = Model(
    os.path.join(
        ruta,
        "modelos",
        (
            "vosk-model-york-optimizado"
            if os.environ.get("YORK_VOZ_OPTIMIZADA", "1") == "1"
            else "vosk-model-small-es-0.42"
        )
    )
)

def gramatica_local():
    frases = json.loads(obtener_vocabulario(
        lambda palabra: modelo.vosk_model_find_word(palabra) >= 0
    ))

    for frase in (
        "york modo manual",
        "york modo autónomo",
        "york modo autonomo"
    ):
        if all(
            modelo.vosk_model_find_word(p) >= 0
            for p in frase.split()
        ):
            if frase not in frases:
                frases.append(frase)


    # YORK_SERVO_GRAMATICA_V1
    for frase in ('york arriba', 'york abajo', 'york arriba maximo', 'york arriba tope', 'york abajo minimo', 'york abajo tope', 'york abajo maximo', 'york arriba máximo', 'york abajo mínimo', 'york abajo máximo'):
        if all(modelo.vosk_model_find_word(p) >= 0
               for p in frase.split()):
            if frase not in frases:
                frases.append(frase)
        else:
            print("[VOZ] No disponible:", frase, flush=True)


    # YORK_SERVO_ALIAS_GRAMATICA_V2
    for frase in ('york sube', 'york baja', 'york sube maximo', 'york sube tope', 'york baja minimo', 'york baja maximo', 'york baja tope', 'york sube máximo', 'york baja mínimo', 'york baja máximo'):
        if all(modelo.vosk_model_find_word(p) >= 0
               for p in frase.split()):
            if frase not in frases:
                frases.append(frase)
        else:
            print("[VOZ] No disponible:", frase, flush=True)

    # YORK_AUTODESTRUYETE_V1
    for frase in (
        "york auto destrúyete",
        "york auto destruyete",
        "york autodestrúyete",
        "york autodestruyete"
    ):
        if all(modelo.vosk_model_find_word(p) >= 0
               for p in frase.split()):
            if frase not in frases:
                frases.append(frase)
        else:
            print("[VOZ] No disponible:", frase, flush=True)

    return json.dumps(frases, ensure_ascii=False)

# Vocabulario autorizado, incluyendo usuarios registrados.
COMANDOS_VALIDOS = frozenset(
    json.loads(gramatica_local())
)

reconocedor = KaldiRecognizer(
    modelo,
    FRECUENCIA,
    gramatica_local()
)

def calentar_decodificador():
    # Usar PCM local antes de abrir el microfono. Las salidas se descartan.
    try:
        with wave.open(os.path.join(ruta, "prueba_voz.wav"), "rb") as entrada:
            if (entrada.getframerate(), entrada.getnchannels(), entrada.getsampwidth()) == (16000, 1, 2):
                for _ in range(20):
                    datos = entrada.readframes(1600)
                    if not datos:
                        break
                    reconocedor.AcceptWaveform(datos)
    except (OSError, wave.Error):
        pass


calentar_decodificador()
if hasattr(reconocedor, "Reset"):
    reconocedor.Reset()
else:
    reconocedor = KaldiRecognizer(modelo, FRECUENCIA, gramatica_local())

york = CerebroYork()

candidato = None
tiempo_candidato = 0

ultima_orden = None
tiempo_ultima_orden = 0


# =====================================
# MICROFONO
# =====================================

microfono = subprocess.Popen(
    [
        "arecord",
        "-D", "plughw:C920,0",
        "-f", "S16_LE",
        "-r", "16000",
        "-c", "1",
        "--buffer-time=200000",
        "--period-time=25000",
        "--fatal-errors",
        "-t", "raw",
        "-q"
    ],
    stdout=subprocess.PIPE,
    bufsize=0
)


# =====================================
# CAPTURA INDEPENDIENTE DE AUDIO
# =====================================

def descartar_audio(razon, esperada=None):
    global generacion_audio
    with bloqueo_audio:
        if esperada is not None and esperada != generacion_audio:
            return
        generacion_audio += 1
        pendientes = cola_audio.qsize()
        print("YORK escucho: york para", flush=True)
        print("DIAGNOSTICO PARADA: AUDIO | {} | t={:.3f} | cola={}/{}".format(
            razon, time.monotonic(), pendientes, cola_audio.maxsize
        ), flush=True)
        while True:
            try:
                cola_audio.get_nowait()
            except queue.Empty:
                break


def descartar_pcm_pendiente():
    fd = microfono.stdout.fileno()
    for _ in range(32):
        if not select.select([fd], [], [], 0)[0] or not os.read(fd, 4096):
            break



audio_aux_pausado = False
audio_aux_marca = None


def filtrar_audio_auxiliar():

    global audio_aux_pausado
    global audio_aux_marca
    global generacion_audio

    ruta_aux = os.environ.get("YORK_AUX_AUDIO")

    if not ruta_aux:
        return False

    try:
        with open(ruta_aux, "r") as f:
            solicitud = f.read().strip()
    except OSError:
        return audio_aux_pausado

    if solicitud == audio_aux_marca:
        return audio_aux_pausado

    partes = solicitud.split()

    if len(partes)!=2 or partes[0] not in ("PAUSA","ESCUCHA"):
        return audio_aux_pausado

    with bloqueo_audio:

        audio_aux_pausado = partes[0]=="PAUSA"
        audio_aux_marca = solicitud

        generacion_audio += 1

        while True:
            try:
                cola_audio.get_nowait()
            except queue.Empty:
                break

    descartar_pcm_pendiente()


    # Delimitar correctamente el mensaje.
    os.write(
        1,
        (
            chr(10) +
            "AUX AUDIO " + solicitud +
            chr(10)
        ).encode("utf-8")
    )

    return True


def capturar_audio():
    anterior = None
    try:
        while True:
            partes = bytearray()
            while len(partes) < BLOQUE_AUDIO:
                datos = microfono.stdout.read(BLOQUE_AUDIO - len(partes))
                if not datos:
                    return
                partes.extend(datos)
            marca = time.monotonic()

            if filtrar_audio_auxiliar():
                anterior = None
                continue

            if anterior is not None and marca - anterior > EDAD_AUDIO_MAXIMA:
                descartar_audio("DISCONTINUIDAD DE CAPTURA")
                descartar_pcm_pendiente()
                anterior = None
                continue
            anterior = marca

            try:
                cola_audio.put_nowait((marca, generacion_audio, bytes(partes)))
            except queue.Full:
                descartar_audio("SATURACION DE AUDIO")
                descartar_pcm_pendiente()
                anterior = None
    finally:
        fin_audio.set()


hilo_audio = threading.Thread(
    target=capturar_audio,
    daemon=True
)

hilo_audio.start()


# =====================================
# PROCESAR INSTRUCCION
# =====================================

def interpretar_seguro(texto, parcial=False):
    from alias_voz_york import canonizar

    palabras = re.findall(r"[a-z]+", texto.lower())

    parada = ("para", "alto", "quieto", "detente", "stop")

    comandos_parada = (
        "york para",
        "york detente",
        "york alto",
        "york quieto",
        "york stop"
    )

    frase = " ".join(palabras)

    if frase in comandos_parada or (
        texto.strip().lower() in COMANDOS_VALIDOS
        and canonizar(texto) == "york para"
    ):

        return "DETENER", None

    # Ignorar palabras de parada fuera de una orden valida
    if any(p in parada for p in palabras):

        return None, None

    if parcial and re.search(r"\b(sigue|siga|sigueme|sígueme)\b", texto):
        return None, None
    accion, objetivo = interpretar(texto)

    # Conservar todas las rutas de parada existentes.
    if accion == "DETENER":
        return accion, objetivo

    # No ejecutar movimientos desde resultados parciales.
    if parcial:
        return None, None

    frase_completa = texto.strip().lower()

    # Exigir una instruccion completa y autorizada.
    if (
        not (
            frase_completa.startswith("york ")
            or (
                frase_completa.endswith(" york")
                and canonizar(frase_completa) != frase_completa
            )
        )
        or frase_completa not in COMANDOS_VALIDOS
    ):
        print(
            "[VOZ] FRASE RECHAZADA: " + texto,
            flush=True
        )
        return None, None

    return accion, objetivo


def procesar_instruccion(texto, origen, interpretada=None):

    global ultima_orden
    global tiempo_ultima_orden

    accion, objetivo = interpretada if interpretada is not None else interpretar_seguro(texto)

    if accion in (
        None,
        "DESCONOCIDO",
        "OBJETIVO_NO_CONFIRMADO"
    ):
        return False

    orden = (accion, objetivo)

    ahora = time.monotonic()

    # Evitar instrucciones duplicadas
    # La parada siempre tiene prioridad

    if accion != "DETENER":

        if orden == ultima_orden:

            tiempo_duplicado = (
                0.5
                if accion in ("CAMARA_RELATIVA", "CAMARA_ABSOLUTA")
                else TIEMPO_DUPLICADO
            )

            if ahora - tiempo_ultima_orden < tiempo_duplicado:
                return False

    ultima_orden = orden
    tiempo_ultima_orden = ahora


    if accion in ("CAMARA_RELATIVA", "CAMARA_ABSOLUTA"):
        print("YORK escucho: " + texto, flush=True)
        return True

    if accion in ("MODO_MANUAL", "MODO_AUTONOMO"):
        print("YORK escucho: " + texto, flush=True)
        return True

    estado, objetivo_actual = york.recibir_orden(
        accion,
        objetivo
    )

    if accion == "DETENER":
        print("YORK escucho: york para", flush=True)
        print(
            "DIAGNOSTICO PARADA: VOZ | {} | frase={}".format(
                origen, texto
            ),
            flush=True
        )
    else:
        print("YORK escucho: " + texto)
    print("ORIGEN: " + origen)
    print("ACCION: " + accion)
    print("ESTADO: " + estado)

    if objetivo_actual is None:
        objetivo_actual = "Ninguno"

    print(
        "OBJETIVO: {}".format(
            objetivo_actual
        )
    )

    print("------------------------")

    return True


# =====================================
# REINICIAR RECONOCIMIENTO
# =====================================


etapas_audio = {}

def medir_etapa(nombre, funcion, *args):
    inicio = time.monotonic()
    cpu = time.clock_gettime(time.CLOCK_THREAD_CPUTIME_ID)

    resultado = funcion(*args)

    real_ms = (time.monotonic() - inicio) * 1000
    cpu_ms = (
        time.clock_gettime(time.CLOCK_THREAD_CPUTIME_ID) - cpu
    ) * 1000

    anterior = etapas_audio.get(nombre, (0, 0))

    if real_ms > anterior[0]:
        etapas_audio[nombre] = (real_ms, cpu_ms)

    return resultado

def resumen_etapas():
    salida = " | ETAPAS real/CPU ms: " + " ".join(
        "{}={:.1f}/{:.1f}".format(nombre, valores[0], valores[1])
        for nombre, valores in sorted(etapas_audio.items())
    )
    etapas_audio.clear()
    return salida

def reiniciar_reconocimiento():

    global reconocedor
    global candidato
    global tiempo_candidato

    if hasattr(reconocedor, "Reset"):

        medir_etapa("Reset", reconocedor.Reset)

    else:

        reconocedor = KaldiRecognizer(
            modelo,
            FRECUENCIA,
            gramatica_local()
        )

    candidato = None
    tiempo_candidato = 0


# =====================================
# INICIO DEL SISTEMA
# =====================================

print("--------------------------------")
print("YORK - CEREBRO CENTRAL V6")
print("--------------------------------")
print("Escuchando instrucciones...")
print("Filtro de estabilidad activo")
print("Filtro de duplicados activo")
print("Resultados parciales activos")
print("Vocabulario especializado activo")
print("ESTADO: ESPERANDO")
print("Motores desactivados - Simulacion")
print("--------------------------------")


# =====================================
# RECONOCIMIENTO CONTINUO
# =====================================

generacion_decodificador = 0
parcial_anterior = None
contador_parcial = 0
interpretacion_parcial = (None, None)
tiempos_audio = []
inicio_medicion = time.monotonic()


def procesar_bloque(audio, marca, generacion):

    if audio_aux_pausado or generacion != generacion_audio:
        return
    global candidato, tiempo_candidato, parcial_anterior, interpretacion_parcial, contador_parcial
    final = medir_etapa("AcceptWaveform", reconocedor.AcceptWaveform, audio)
    contador_parcial = 0 if final else contador_parcial + 1

    # Revisar la edad de nuevo tras Vosk. Si durante la inferencia se
    # descarto audio, tampoco se publica el resultado de esta generacion.
    if time.monotonic() - marca > EDAD_AUDIO_MAXIMA:
        descartar_audio("BLOQUE VENCIDO TRAS VOSK", generacion)
        return
    if generacion != generacion_audio:
        return
    # YORK_AUDIO_V3: resultados parciales cada 100 ms.
    if not final and contador_parcial < 2:
        return
    contador_parcial = 0
    resultado = json.loads(medir_etapa("Result", reconocedor.Result) if final else medir_etapa("PartialResult", reconocedor.PartialResult))
    texto = resultado.get("text" if final else "partial", "").strip()
    if time.monotonic() - marca > EDAD_AUDIO_MAXIMA:
        descartar_audio("RESULTADO DE VOZ VENCIDO", generacion)
        return

    # YORK_DIAGNOSTICO_VOZ_V1
    if final and texto:
        print("[VOZ] EFECTO RECONOCIDO: " + repr(texto), flush=True)

    if final:
        parcial_anterior = None
        if texto:
            interpretada = interpretar_seguro(texto)
            with bloqueo_audio:
                if generacion == generacion_audio:
                    procesar_instruccion(texto, "RESULTADO FINAL", interpretada)
        candidato = None
        tiempo_candidato = 0
        return

    if texto != parcial_anterior:
        parcial_anterior = texto
        interpretacion_parcial = interpretar_seguro(texto, parcial=True)
    accion, objetivo = interpretacion_parcial

    if accion == "DETENER":
        with bloqueo_audio:
            if generacion == generacion_audio:
                procesar_instruccion(texto, "PARADA PRIORITARIA", interpretacion_parcial)
        reiniciar_reconocimiento()
        parcial_anterior = None
        return

    if accion in (None, "DESCONOCIDO", "OBJETIVO_NO_CONFIRMADO",
                  "GIRAR", "SEGUIR", "SEGUIR_USUARIO"):
        candidato = None
        tiempo_candidato = 0
        return

    orden = accion, objetivo
    ahora = time.monotonic()
    if orden != candidato:
        candidato = orden
        tiempo_candidato = ahora
    elif ahora - tiempo_candidato >= TIEMPO_ESTABILIDAD:
        with bloqueo_audio:
            if generacion == generacion_audio:
                procesar_instruccion(texto, "PARCIAL ESTABLE", interpretacion_parcial)
        reiniciar_reconocimiento()
        parcial_anterior = None


try:
    while True:
        try:
            marca, generacion, audio = cola_audio.get(timeout=EDAD_AUDIO_MAXIMA)
        except queue.Empty:
            if fin_audio.is_set() or microfono.poll() is not None:
                descartar_audio("CAPTURA DE AUDIO FINALIZADA")
                break
            continue

        if generacion != generacion_audio:
            continue
        if generacion != generacion_decodificador:
            reiniciar_reconocimiento()
            parcial_anterior = None
            contador_parcial = 0
            generacion_decodificador = generacion

        inicio = time.monotonic()
        edad = inicio - marca
        if edad > EDAD_AUDIO_MAXIMA:
            descartar_audio("BLOQUE DE AUDIO VENCIDO EN COLA", generacion)
            continue

        ocupacion = 1 + cola_audio.qsize()
        cpu_inicio = time.clock_gettime(time.CLOCK_THREAD_CPUTIME_ID)
        procesar_bloque(audio, marca, generacion)
        fin = time.monotonic()
        cpu_ms = (time.clock_gettime(time.CLOCK_THREAD_CPUTIME_ID) - cpu_inicio) * 1000
        tiempos_audio.append((edad * 1000, (fin - inicio) * 1000, ocupacion,
                              audioop.rms(audio, 2), cpu_ms))

        if fin - inicio_medicion >= 10:
            edades, tiempos, colas, rms, cpu = zip(*tiempos_audio)
            ordenados = sorted(tiempos)
            print("[AUDIO] t={:.3f} bloques/s={:.1f} cola max={}/{} "
                  "espera max={:.1f} ms Vosk+ciclo med/p95/max={:.1f}/{:.1f}/{:.1f} ms "
                  "CPU hilo med/max={:.1f}/{:.1f} ms RMS max={} discontinuidades={}".format(
                      fin, len(tiempos) / (fin - inicio_medicion), max(colas),
                      cola_audio.maxsize, max(edades), ordenados[len(tiempos)//2],
                      ordenados[int(.95 * (len(tiempos)-1))], max(tiempos),
                      sorted(cpu)[len(cpu)//2], max(cpu), max(rms), generacion_audio) + resumen_etapas(), flush=True)
            tiempos_audio.clear()
            inicio_medicion = fin

except KeyboardInterrupt:

    pass


finally:

    york.recibir_orden("DETENER")

    if microfono.poll() is None:
        microfono.terminate()

    microfono.wait()

    print("ESTADO: DETENIDO")
