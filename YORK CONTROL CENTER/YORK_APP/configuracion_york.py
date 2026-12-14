
# -*- coding: utf-8 -*-

import json
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

RUTA = Path(__file__).resolve().parent / "ajustes_york.json"

PREDETERMINADOS = {
    "inicio_automatico": True,
    "pitido_obstaculo": False,
    "inicio_seguimiento": True,
    "inicio_voz": True,
    "inicio_manual": True,
    "mapa_automatico": False,
    "trayectoria": True,
    "radio": True,
    "zoom": 1.0
}


def cargar_ajustes():

    ajustes = dict(PREDETERMINADOS)

    try:

        datos = json.loads(
            RUTA.read_text(encoding="utf-8")
        )

        for clave in (
            "inicio_automatico",
            "pitido_obstaculo",
            "inicio_seguimiento",
            "inicio_voz",
            "inicio_manual",
            "mapa_automatico",
            "trayectoria",
            "radio"
        ):
            if type(datos.get(clave)) is bool:
                ajustes[clave] = datos[clave]

        if datos.get("zoom") in (
            0.75, 1.0, 1.25, 1.5, 2.0
        ):
            ajustes["zoom"] = float(datos["zoom"])

    except (OSError, ValueError, TypeError, AttributeError):
        pass

    return ajustes


def guardar_ajustes(datos):

    temporal = RUTA.with_suffix(".tmp")

    temporal.write_text(
        json.dumps(datos, indent=4),
        encoding="utf-8"
    )

    temporal.replace(RUTA)


def abrir_configuracion(padre):

    ajustes = cargar_ajustes()

    fondo = "#111827"
    panel = "#1e293b"

    ventana = tk.Toplevel(padre)
    ventana.title("YORK - Configuracion")
    ventana.geometry("580x820")
    ventana.configure(bg=fondo)
    ventana.transient(padre)
    ventana.grab_set()

    tk.Label(
        ventana,
        text="CONFIGURACION DE YORK",
        font=("Arial",20,"bold"),
        bg=fondo,
        fg="white"
    ).pack(pady=15)

    contenido = tk.Frame(ventana, bg=panel)

    contenido.pack(
        fill="both",
        expand=True,
        padx=15,
        pady=5
    )

    variables = {}

    def titulo(texto):

        tk.Label(
            contenido,
            text=texto,
            bg=panel,
            fg="#38bdf8",
            font=("Arial",11,"bold")
        ).pack(
            anchor="w",
            padx=12,
            pady=(12,5)
        )

    def opcion(clave,texto):

        variable = tk.BooleanVar(
            master=ventana,
            value=ajustes[clave]
        )

        variables[clave] = variable

        tk.Checkbutton(
            contenido,
            text=texto,
            variable=variable,
            bg=panel,
            fg="white",
            activebackground=panel,
            activeforeground="white",
            selectcolor=fondo,
            font=("Arial",11)
        ).pack(
            anchor="w",
            padx=12,
            pady=4
        )

    titulo("INICIO DEL SISTEMA")

    opcion(
        "inicio_automatico",
        "Inicio automatico del Control General"
    )

    opcion(
        "inicio_seguimiento",
        "Inicio automatico de seguimiento"
    )

    opcion(
        "inicio_voz",
        "Inicio automatico de control por voz"
    )

    tk.Label(
        contenido,
        text="Diagnostico y pruebas: inicio manual",
        bg=panel,
        fg="#94a3b8"
    ).pack(anchor="w", padx=15, pady=5)

    opcion(
        "inicio_manual",
        "Inicio automatico de control manual"
    )

    titulo("MAPA Y VISUALIZACION")

    opcion(
        "mapa_automatico",
        "Abrir mapa automaticamente"
    )

    opcion(
        "trayectoria",
        "Mostrar trayectoria recorrida"
    )

    opcion(
        "radio",
        "Mostrar circulo de seguridad"
    )

    fila = tk.Frame(contenido,bg=panel)
    fila.pack(fill="x",padx=15,pady=10)

    tk.Label(
        fila,
        text="Zoom inicial:",
        bg=panel,
        fg="white"
    ).pack(side="left")

    zoom = tk.StringVar(
        master=ventana,
        value=str(int(ajustes["zoom"]*100))+"%"
    )

    ttk.Combobox(
        fila,
        textvariable=zoom,
        values=("75%","100%","125%","150%","200%"),
        state="readonly",
        width=8
    ).pack(side="right")

    titulo("AVISOS ACUSTICOS")

    opcion(
        "pitido_obstaculo",
        "Pitido por obstaculo frontal"
    )

    titulo("SEGURIDAD - SOLO INFORMACION")

    for texto in (
        "Radio de seguridad: 39 cm",
        "Distancia frontal de avance: 49 cm",
        "Protecciones y watchdog activos"
    ):

        tk.Label(
            contenido,
            text=texto,
            bg=panel,
            fg="white"
        ).pack(anchor="w",padx=15,pady=3)

    estado = tk.Label(
        ventana,
        text="Los ajustes se aplican al abrir el modo.",
        bg=fondo,
        fg="#94a3b8"
    )

    estado.pack(pady=5)

    def guardar():

        datos = {
            clave: var.get()
            for clave,var in variables.items()
        }

        datos["zoom"] = (
            int(zoom.get().replace("%",""))/100.0
        )

        try:

            guardar_ajustes(datos)

            estado.config(
                text="Configuracion guardada",
                fg="#22c55e"
            )

        except Exception as error:

            messagebox.showerror(
                "YORK",str(error),parent=ventana
            )

    def restablecer():

        for clave,var in variables.items():
            var.set(PREDETERMINADOS[clave])

        zoom.set("100%")
        guardar()

    for texto,accion,color in (
        ("GUARDAR CONFIGURACION",guardar,"#166534"),
        ("RESTABLECER AJUSTES",restablecer,"#334155"),
        ("VOLVER AL MENU",ventana.destroy,"#334155")
    ):

        tk.Button(
            ventana,
            text=texto,
            command=accion,
            bg=color,
            fg="white",
            font=("Arial",11,"bold")
        ).pack(fill="x",padx=15,pady=4)
