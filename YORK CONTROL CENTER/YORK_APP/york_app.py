# -*- coding: utf-8 -*-

from gestor_sesiones import preparar_sesion

try:
    preparar_sesion()
except Exception as error:
    print("[SESION] ERROR:", error)
    raise SystemExit(1)

from modo_autonomo import abrir_autonomo
# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox

from registro_personas import abrir_registro
from reconocimiento_facial import abrir_reconocimiento
from seguimiento import abrir_seguimiento
from control_voz import abrir_voz


# VENTANA PRINCIPAL

ventana = tk.Tk()
ventana.title("YORK Control Center")
ventana.geometry("800x600")
ventana.minsize(600, 450)
ventana.configure(bg="#111827")


# ABRIR MODULOS

def abrir_modulo(nombre):

    if nombre == "Control manual":

        from control_manual_york import abrir_control_manual

        abrir_control_manual(ventana)
        return


    if nombre in ("Configuración", "Configuracion"):

        from configuracion_york import abrir_configuracion

        abrir_configuracion(ventana)
        return


    if nombre == "LiDAR y mapeo":

        from mapa_menu_york import abrir_mapa_menu

        abrir_mapa_menu(ventana)
        return


    # Mapa integrado mediante mapa_menu_york.py


    if nombre == "Registrar personas":

        abrir_registro(ventana)

    elif nombre == "Reconocimiento facial":

        abrir_reconocimiento(ventana)

    elif nombre == "Seguimiento de personas":

        abrir_autonomo(ventana, panel_especial="seguimiento")

    elif nombre == "Control por voz":

        abrir_autonomo(ventana, panel_especial="voz")

    elif nombre == "Diagnóstico y pruebas":

        abrir_autonomo(ventana, diagnostico=True)

    else:

        messagebox.showinfo(
            nombre,
            "Modulo en desarrollo"
        )


# TITULO

tk.Label(
    ventana,
    text="YORK CONTROL CENTER",
    font=("Arial", 24, "bold"),
    bg="#111827",
    fg="white"
).pack(pady=(20, 5))

tk.Label(
    ventana,
    text="Sistema Robótico Inteligente - V4.0",
    font=("Arial", 12),
    bg="#111827",
    fg="#94a3b8"
).pack(pady=5)


# PANEL PRINCIPAL

panel = tk.Frame(
    ventana,
    bg="#111827"
)

panel.pack(
    expand=True,
    fill="both",
    padx=25,
    pady=15
)


# CREAR BOTONES

def crear_boton(nombre, fila, columna):

    tk.Button(
        panel,
        text=nombre,
        font=("Arial", 12, "bold"),
        bg="#1e293b",
        fg="white",
        activebackground="#2563eb",
        activeforeground="white",
        relief="flat",
        command=lambda: abrir_modulo(nombre)
    ).grid(
        row=fila,
        column=columna,
        sticky="nsew",
        padx=6,
        pady=6
    )


# MODULOS

crear_boton("Registrar personas", 0, 0)
crear_boton("Reconocimiento facial", 0, 1)

crear_boton("Seguimiento de personas", 1, 0)
crear_boton("Control por voz", 1, 1)

crear_boton("LiDAR y mapeo", 2, 0)
crear_boton("Control manual", 2, 1)

crear_boton("Configuración", 3, 0)
crear_boton("Diagnóstico y pruebas", 3, 1)


# DISTRIBUCION

for fila in range(4):

    panel.rowconfigure(fila, weight=1)

for columna in range(2):

    panel.columnconfigure(columna, weight=1)


# CERRAR APLICACION

tk.Button(
    ventana,
    text="CERRAR APLICACION",
    font=("Arial", 12, "bold"),
    bg="#334155",
    fg="white",
    relief="flat",
    command=lambda: ventana.tk.call("eval", ventana.protocol("WM_DELETE_WINDOW"))
).pack(
    fill="x",
    padx=30,
    pady=10,
    ipady=8
)


# ESTADO

tk.Label(
    ventana,
    text="Modo local | Sin Internet | V4.0",
    bg="#111827",
    fg="#22c55e"
).pack(pady=10)


tk.Button(
    ventana,
    text="INICIAR MODO CONTROL GENERAL",
    font=("Arial", 16, "bold"),
    bg="#166534",
    fg="white",
    command=lambda: abrir_autonomo(ventana)
).pack(fill="x", padx=30, pady=10, ipady=10)


# YORK_INICIO_CONTROL_GENERAL
import os
if os.environ.get('YORK_AUTO_CONTROL') == '1':
    ventana.after(1500, lambda: abrir_autonomo(ventana))

ventana.mainloop()
