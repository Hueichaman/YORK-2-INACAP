# -*- coding: utf-8 -*-

import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageTk
from detector_facial import DetectorFacial

import cv2
import os
import time
import re
import shutil
import subprocess
from usuarios_york import guardar_aliases, leer_aliases, validar_nombre_registro


def abrir_registro(ventana_principal, al_cerrar=None):

    # CONFIGURACION

    TOTAL = 50

    ETAPAS = [
        "Mira de frente a la camara",
        "Gira ligeramente hacia la izquierda",
        "Gira ligeramente hacia la derecha",
        "Levanta ligeramente la cabeza",
        "Baja ligeramente la cabeza"
    ]

    guia = {"lista": False}

    ruta = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "personas"
    )

    os.makedirs(ruta, mode=0o700, exist_ok=True)

    # Cargar detector neuronal
    detector = DetectorFacial()

    # Abrir camara
    camara = cv2.VideoCapture(0)

    camara.set(3, 1280)
    camara.set(4, 720)

    if not camara.isOpened():
        camara.release()
        messagebox.showerror("Error", "Camara no disponible")
        if al_cerrar is not None:
            al_cerrar()
        return

    # Variables
    capturando = False
    contador = 0
    ultima_captura = 0
    carpeta_persona = ""
    tarea = None

    # INTERFAZ GRAFICA

    ventana = tk.Toplevel(ventana_principal)
    ventana.title("YORK - Registro V2")
    ventana.geometry("850x600")
    ventana.configure(bg="#111827")
    ventana.grab_set()

    tk.Label(
        ventana,
        text="REGISTRO DE PERSONAS V2",
        font=("Arial", 20, "bold"),
        bg="#111827",
        fg="white"
    ).pack(pady=10)

    contenido = tk.Frame(ventana, bg="#111827")
    contenido.pack(fill="both", expand=True)

    izquierda = tk.Frame(contenido, bg="#111827")
    izquierda.pack(side="left", padx=15)

    derecha = tk.Frame(contenido, bg="#111827")
    derecha.pack(side="left", fill="both", expand=True, padx=15)

    # Imagen de la camara

    pantalla = tk.Label(izquierda, bg="black")
    pantalla.pack()

    estado = tk.Label(
        izquierda,
        text="Buscando rostro...",
        bg="#111827",
        fg="white",
        font=("Arial", 12, "bold")
    )
    estado.pack(pady=10)

    # Nombre del registro

    tk.Label(
        derecha,
        text="Nombre de la persona:",
        bg="#111827",
        fg="white"
    ).pack(pady=5)

    nombre = tk.Entry(derecha, font=("Arial", 13))
    nombre.pack(fill="x")

    tk.Label(derecha, text="Alias de voz separados por comas", bg="#111827", fg="white").pack(pady=(6, 0))
    campo_alias = tk.Entry(derecha)
    campo_alias.pack(fill="x")

    consentimiento = tk.BooleanVar()

    tk.Checkbutton(
        derecha,
        text="Registro autorizado",
        variable=consentimiento,
        bg="#111827",
        fg="white",
        selectcolor="#334155"
    ).pack(pady=5)

    # Contador

    texto_contador = tk.Label(
        derecha,
        text="Fotografias: 0 / 50",
        bg="#111827",
        fg="#22c55e"
    )
    texto_contador.pack(pady=5)

    texto_guia = tk.Label(
        derecha,
        text="Pulsa Empezar para iniciar el registro facial",
        bg="#111827",
        fg="#38bdf8",
        font=("Arial", 11, "bold"),
        wraplength=240,
        justify="center"
    )
    texto_guia.pack(pady=5)

    def mostrar_etapa():

        guia["lista"] = False

        etapa = min(contador // 10, 4)

        texto_guia.config(
            text="ETAPA {} DE 5\n{}".format(
                etapa + 1,
                ETAPAS[etapa]
            ),
            fg="#38bdf8"
        )

        boton_etapa.pack(
            pady=5,
            after=boton_captura
        )

        boton_etapa.config(
            state="normal",
            text="Capturar estas 10 fotos"
        )

    def confirmar_etapa():

        nonlocal ultima_captura

        if not capturando or contador >= TOTAL:
            return

        guia["lista"] = True

        ultima_captura = time.monotonic()

        boton_etapa.config(
            state="disabled",
            text="Capturando..."
        )

        etapa = min(contador // 10, 4)

        texto_guia.config(
            text="CAPTURANDO\n" + ETAPAS[etapa],
            fg="#22c55e"
        )

    boton_etapa = tk.Button(
        derecha,
        text="Listo para capturar",
        command=confirmar_etapa,
        bg="#2563eb",
        fg="white",
        state="disabled"
    )
    # El boton aparece al iniciar el registro.

    tk.Label(
        derecha,
        text="Realiza los movimientos dentro de tus posibilidades.",
        bg="#111827",
        fg="#94a3b8",
        wraplength=240,
        justify="center"
    ).pack(pady=3)

    progreso = ttk.Progressbar(
        derecha,
        maximum=TOTAL
    )
    progreso.pack(fill="x", pady=5)

    # LISTA DE REGISTROS

    tk.Label(
        derecha,
        text="Personas registradas",
        bg="#111827",
        fg="white",
        font=("Arial", 12, "bold")
    ).pack(pady=10)

    lista = tk.Listbox(derecha, height=6)
    lista.pack(fill="x")

    def actualizar_lista():

        lista.delete(0, tk.END)

        for persona in sorted(os.listdir(ruta)):

            if os.path.isdir(os.path.join(ruta, persona)):
                lista.insert(tk.END, persona)

    def seleccionar(evento):

        seleccion = lista.curselection()

        if seleccion and not capturando:

            nombre.delete(0, tk.END)
            usuario = lista.get(seleccion[0])
            nombre.insert(0, usuario)
            campo_alias.delete(0, tk.END)
            campo_alias.insert(0, ", ".join(leer_aliases(usuario)))

    lista.bind("<<ListboxSelect>>", seleccionar)

    actualizar_lista()

    # INICIAR CAPTURA

    def iniciar():

        nonlocal capturando, contador
        nonlocal carpeta_persona, ultima_captura

        if capturando:
            return

        persona = nombre.get().strip()

        if not persona or not re.fullmatch(r"[\w -]+", persona):

            messagebox.showwarning(
                "Aviso", "Introduce un nombre valido"
            )
            return

        if not consentimiento.get():

            messagebox.showwarning(
                "Aviso", "Se requiere autorizacion"
            )
            return

        try:
            validar_nombre_registro(persona)
        except ValueError as error:
            messagebox.showwarning("Registro", str(error))
            return

        carpeta_persona = os.path.join(ruta, persona)

        os.makedirs(
            carpeta_persona,
            mode=0o700,
            exist_ok=True
        )

        contador = 0
        ultima_captura = time.monotonic()
        capturando = True
        mostrar_etapa()

        progreso["value"] = 0

        boton_captura.config(state="disabled")
        boton_eliminar.config(state="disabled")

        actualizar_lista()

    # ELIMINAR REGISTRO

    def eliminar():

        seleccion = lista.curselection()

        if not seleccion or capturando:
            return

        persona = lista.get(seleccion[0])

        confirmar = messagebox.askyesno(
            "Eliminar",
            "¿Eliminar todas las fotos de {}?".format(persona)
        )

        if confirmar:

            shutil.rmtree(os.path.join(ruta, persona))

            actualizar_lista()
            nombre.delete(0, tk.END)
            campo_alias.delete(0, tk.END)

    def aplicar_alias():
        if capturando:
            return
        seleccion = lista.curselection()
        if not seleccion:
            messagebox.showwarning("Alias", "Selecciona una persona registrada")
            return
        usuario = lista.get(seleccion[0])
        aliases = [a.strip() for a in campo_alias.get().split(",") if a.strip()]
        try:
            guardar_aliases(usuario, aliases)
        except ValueError as error:
            messagebox.showwarning("Alias", str(error))
            return
        except (OSError, subprocess.SubprocessError):
            messagebox.showerror("Alias", "No se pudo validar o guardar el alias local")
            return
        estado.config(text="Alias guardados", fg="#22c55e")

    # PROCESAMIENTO DE CAMARA

    def actualizar_camara():

        nonlocal contador, capturando
        nonlocal ultima_captura, tarea

        correcto, frame = camara.read()

        if correcto:

            rostros = detector.detectar(frame)

            # Comprobar si existe exactamente un rostro

            valido = False

            if len(rostros) == 1:

                x, y, w, h = rostros[0]

                if w >= 100 and h >= 100:

                    valido = True

                    estado.config(
                        text="ROSTRO VALIDO",
                        fg="#22c55e"
                    )

                else:

                    estado.config(
                        text="Acercate a la camara",
                        fg="#eab308"
                    )

            elif len(rostros) > 1:

                estado.config(
                    text="Debe aparecer una sola persona",
                    fg="#ef4444"
                )

            else:

                estado.config(
                    text="Buscando rostro...",
                    fg="#eab308"
                )

            # Guardar fotografias validas

            if capturando and valido and guia["lista"]:

                if time.monotonic() - ultima_captura >= 0.8:

                    archivo = os.path.join(
                        carpeta_persona,
                        "foto_{}.jpg".format(time.time_ns())
                    ) if hasattr(time, "time_ns") else os.path.join(
                        carpeta_persona,
                        "foto_{}.jpg".format(int(time.time() * 1000000))
                    )

                    if cv2.imwrite(archivo, frame):

                        contador += 1
                        ultima_captura = time.monotonic()

                        if contador >= TOTAL:

                            guia["lista"] = False

                            texto_guia.config(
                                text="REGISTRO COMPLETADO",
                                fg="#22c55e"
                            )

                            boton_etapa.config(
                                state="disabled"
                            )
                            boton_etapa.pack_forget()

                        elif contador % 10 == 0:

                            mostrar_etapa()

                        progreso["value"] = contador

                        texto_contador.config(
                            text="Fotografias: {} / {}".format(
                                contador, TOTAL
                            )
                        )

                    if contador >= TOTAL:

                        capturando = False

                        boton_captura.config(state="normal")
                        boton_eliminar.config(state="normal")

                        texto_contador.config(
                            text="Registro completado: 50 / 50"
                        )

                        consentimiento.set(False)

            # Dibujar recuadros

            for x, y, w, h in rostros:

                color = (0, 255, 0) if valido else (0, 0, 255)

                cv2.rectangle(
                    frame,
                    (x, y),
                    (x+w, y+h),
                    color,
                    2
                )

            # Mostrar imagen

            imagen = cv2.resize(frame, (480, 360))

            imagen = cv2.cvtColor(
                imagen,
                cv2.COLOR_BGR2RGB
            )

            imagen = ImageTk.PhotoImage(
                Image.fromarray(imagen)
            )

            pantalla.config(image=imagen)
            pantalla.image = imagen

        else:

            estado.config(
                text="Error de camara",
                fg="#ef4444"
            )

        tarea = ventana.after(50, actualizar_camara)

    # BOTONES

    boton_captura = tk.Button(
        derecha,
        text="CAPTURAR 50 FOTOGRAFIAS",
        bg="#2563eb",
        fg="white",
        command=iniciar
    )
    boton_captura.pack(fill="x", pady=5)

    boton_eliminar = tk.Button(
        derecha,
        text="ELIMINAR REGISTRO",
        bg="#991b1b",
        fg="white",
        command=eliminar
    )
    boton_eliminar.pack(fill="x", pady=5)
    tk.Button(derecha, text="GUARDAR ALIAS DE VOZ", command=aplicar_alias).pack(fill="x")

    def cerrar():

        if tarea is not None:
            ventana.after_cancel(tarea)

        camara.release()
        ventana.destroy()
        if al_cerrar is not None:
            al_cerrar()

    tk.Button(
        derecha,
        text="VOLVER AL MENU",
        bg="#334155",
        fg="white",
        command=cerrar
    ).pack(fill="x", pady=5)

    ventana.protocol("WM_DELETE_WINDOW", cerrar)


    def interfaz_registro_v3():

        fondo = "#111827"
        azul = "#38bdf8"
        verde = "#22c55e"
        gris = "#94a3b8"

        # Recuperar los controles originales.

        originales = list(derecha.winfo_children())

        consentimiento_control = next(
            (
                w for w in originales
                if isinstance(w, tk.Checkbutton)
            ),
            None
        )

        if consentimiento_control is None:
            print("REGISTRO: consentimiento no identificado")
            return

        if (
            texto_contador not in originales
            or progreso not in originales
        ):
            print("REGISTRO: progreso no identificado")
            return

        # Conservar las instrucciones originales
        # de movimiento durante la captura.

        inicio_guias = originales.index(texto_contador)
        fin_guias = originales.index(progreso)

        guias = [
            w for w in originales[
                inicio_guias+1:fin_guias
            ]
            if isinstance(w, tk.Label)
        ]

        ventana.title("YORK - Registro de personas")

        ancho = min(
            1000,
            ventana.winfo_screenwidth()-50
        )

        alto = min(
            690,
            ventana.winfo_screenheight()-90
        )

        ventana.geometry(
            "{}x{}".format(ancho,alto)
        )

        ventana.resizable(True,True)

        for control in ventana.winfo_children():

            if isinstance(control,tk.Label):

                texto = str(control.cget("text"))

                if "REGISTRO DE PERSONAS" in texto:

                    control.config(
                        text="REGISTRO DE PERSONAS",
                        fg=azul,
                        font=("Arial",22,"bold")
                    )

        lista.config(
            bg="#1e293b",
            fg="white",
            selectbackground="#2563eb",
            selectforeground="white",
            font=("Arial",12),
            exportselection=False,
            height=6,
            relief="flat"
        )

        for campo in (nombre,campo_alias):

            campo.config(
                font=("Arial",13),
                bg="#1e293b",
                fg="white",
                insertbackground="white",
                relief="flat"
            )

        consentimiento_control.config(
            text="Autorizo el registro de mi rostro",
            font=("Arial",11),
            bg=fondo,
            fg="white",
            selectcolor="#334155",
            activebackground=fondo,
            activeforeground="white",
            wraplength=340
        )

        texto_contador.config(
            font=("Arial",17,"bold"),
            fg=verde
        )

        for guia in guias:

            guia.config(
                font=("Arial",13,"bold"),
                wraplength=340
            )

        vista = {"modo":"datos"}

        # COMPONENTES DEL ASISTENTE

        def etiqueta(texto="",tamano=12,color="white"):

            return tk.Label(
                derecha,
                text=texto,
                bg=fondo,
                fg=color,
                font=("Arial",tamano,"bold"),
                wraplength=340,
                justify="center"
            )

        encabezado = etiqueta("",18,azul)
        instrucciones = etiqueta("",12,gris)

        etiqueta_nombre = etiqueta(
            "Como te llamas?",13
        )

        etiqueta_alias = etiqueta(
            "Nombres alternativos para voz (opcional)",
            11,gris
        )

        ejemplo_alias = etiqueta(
            "Ejemplo: Ale, Alex",
            12,azul
        )

        ayuda_alias = etiqueta(
            "Separa los apodos con comas. "
            "Ejemplo de orden: YORK sigue a Alex.",
            10,gris
        )

        porcentaje = etiqueta("",22,verde)

        titulo_personas = etiqueta(
            "Personas registradas",16
        )

        def crear_boton(texto,accion,color):

            return tk.Button(
                derecha,
                text=texto,
                command=accion,
                bg=color,
                fg="white",
                activebackground="#475569",
                activeforeground="white",
                font=("Arial",11,"bold"),
                relief="flat",
                height=2,
                cursor="hand2"
            )

        def limpiar():

            for control in derecha.winfo_children():
                control.pack_forget()

        def mostrar(control,pady=6):

            control.pack(
                fill="x",
                pady=pady,
                padx=5
            )

        def mostrar_datos(nuevo=False):

            if capturando:
                return

            vista["modo"] = "datos"

            if nuevo:

                nombre.delete(0,tk.END)
                campo_alias.delete(0,tk.END)
                lista.selection_clear(0,tk.END)

            consentimiento.set(False)

            limpiar()

            encabezado.config(
                text="1 DE 3 | TUS DATOS",
                fg=azul
            )

            instrucciones.config(
                text="Introduce tu nombre y autoriza "
                     "el reconocimiento facial.",
                fg=gris
            )

            mostrar(encabezado,12)
            mostrar(instrucciones,10)
            mostrar(etiqueta_nombre)
            mostrar(nombre)
            mostrar(etiqueta_alias)
            mostrar(campo_alias)
            mostrar(ejemplo_alias,2)
            mostrar(ayuda_alias,2)
            mostrar(consentimiento_control,5)
            mostrar(comenzar,8)
            mostrar(gestionar)
            mostrar(salir)

            nombre.focus_set()


        def comenzar_registro():

            nonlocal capturando

            persona = nombre.get().strip()

            if capturando:

                preparar_captura_v3()
                return

            if not persona:

                instrucciones.config(
                    text="Escribe tu nombre para continuar.",
                    fg="#f87171"
                )

                nombre.focus_set()
                return

            if not consentimiento.get():

                instrucciones.config(
                    text="Debes autorizar el registro facial.",
                    fg="#f87171"
                )

                return

            # Distinguir registro nuevo de actualizacion.

            registrados = lista.get(0,tk.END)

            existentes = [
                p for p in registrados
                if p.casefold()==persona.casefold()
            ]

            if existentes:

                if len(existentes)!=1:

                    messagebox.showwarning(
                        "Registro",
                        "Hay nombres duplicados. "
                        "Revisa los registros existentes.",
                        parent=ventana
                    )

                    return

                persona = existentes[0]

                if not messagebox.askyesno(
                    "Actualizar registro",
                    "Esta persona ya esta registrada: "
                    + persona +
                    ". Deseas actualizar sus fotografias?",
                    parent=ventana
                ):
                    return

                nombre.delete(0,tk.END)
                nombre.insert(0,persona)

            comenzar.config(
                state="disabled",
                text="PREPARANDO CAPTURA..."
            )

            instrucciones.config(
                text="Preparando el registro facial...",
                fg=azul
            )

            ventana.update_idletasks()

            try:

                # Ejecutar el sistema original de captura.
                iniciar()

                if not capturando:

                    instrucciones.config(
                        text="No se pudo iniciar el registro. "
                             "Revisa los datos ingresados.",
                        fg="#f87171"
                    )

                    return

                preparar_captura_v3()

            except Exception as error:

                capturando = False

                boton_captura.config(state="normal")
                boton_eliminar.config(state="normal")

                mostrar_datos()

                instrucciones.config(
                    text="Error al iniciar la captura.",
                    fg="#f87171"
                )

                import traceback
                traceback.print_exc()

                messagebox.showerror(
                    "Error de registro",
                    str(error),
                    parent=ventana
                )

            finally:

                comenzar.config(
                    state="normal",
                    text="COMENZAR REGISTRO"
                )

        def preparar_captura_v3():

            vista["modo"] = "captura"

            limpiar()

            encabezado.config(
                text="2 DE 3 | CAPTURA FACIAL",
                fg=azul
            )

            instrucciones.config(
                text="Mira a la camara y sigue las "
                     "instrucciones. Las fotografias "
                     "se toman automaticamente.",
                fg=gris
            )

            mostrar(encabezado,12)
            mostrar(instrucciones,10)

            for guia in guias:
                mostrar(guia,8)

            mostrar(texto_contador,12)
            mostrar(progreso,8)
            mostrar(porcentaje,8)
            mostrar(cerrar_registro,10)

            ventana.update_idletasks()

        def mostrar_final():

            vista["modo"] = "final"

            limpiar()

            encabezado.config(
                text="3 DE 3 | CAPTURA COMPLETADA",
                fg=verde
            )

            instrucciones.config(
                text="Se han capturado las 50 fotografias. "
                     "Puedes finalizar el registro."
            )

            mostrar(encabezado,18)
            mostrar(instrucciones,15)
            mostrar(texto_contador,10)

            porcentaje.config(text="100 %")
            mostrar(porcentaje,12)

            mostrar(finalizar,15)
            mostrar(otro_usuario)

        def gestionar_personas():

            if capturando:
                return

            vista["modo"] = "gestion"

            limpiar()

            encabezado.config(
                text="GESTIONAR PERSONAS",
                fg=azul
            )

            instrucciones.config(
                text="Selecciona una persona para "
                     "actualizar su registro."
            )

            mostrar(encabezado,10)
            mostrar(instrucciones)
            mostrar(titulo_personas)
            mostrar(lista)
            mostrar(etiqueta_alias)
            mostrar(campo_alias)
            mostrar(ejemplo_alias,2)
            mostrar(ayuda_alias,2)
            mostrar(guardar_alias)
            mostrar(actualizar_fotos)
            mostrar(boton_eliminar)
            mostrar(volver)

        def actualizar_registro():

            seleccion = lista.curselection()

            if not seleccion:

                messagebox.showwarning(
                    "YORK",
                    "Selecciona primero una persona.",
                    parent=ventana
                )

                return

            persona = lista.get(seleccion[0])

            nombre.delete(0,tk.END)
            nombre.insert(0,persona)

            mostrar_datos()

        def actualizar_progreso():

            if not ventana.winfo_exists():
                return

            if vista["modo"]=="captura":

                porcentaje.config(
                    text="{} %".format(
                        min(100,int(contador*100/TOTAL))
                    )
                )

                if not capturando and contador>=TOTAL:
                    mostrar_final()

            ventana.after(150,actualizar_progreso)

        comenzar = crear_boton(
            "COMENZAR REGISTRO",
            comenzar_registro,
            "#1d4ed8"
        )

        gestionar = crear_boton(
            "Gestionar personas registradas",
            gestionar_personas,
            "#334155"
        )

        salir = crear_boton(
            "Volver al menu",
            cerrar,
            "#334155"
        )

        cerrar_registro = crear_boton(
            "Cerrar registro",
            cerrar,
            "#334155"
        )

        finalizar = crear_boton(
            "FINALIZAR",
            cerrar,
            "#166534"
        )

        otro_usuario = crear_boton(
            "Registrar otra persona",
            lambda: mostrar_datos(True),
            "#334155"
        )

        guardar_alias = crear_boton(
            "Guardar nombre alternativo",
            aplicar_alias,
            "#1d4ed8"
        )

        actualizar_fotos = crear_boton(
            "Actualizar fotografias",
            actualizar_registro,
            "#334155"
        )

        volver = crear_boton(
            "Volver al registro",
            lambda: mostrar_datos(True),
            "#334155"
        )

        boton_eliminar.config(
            text="Eliminar persona",
            bg="#991b1b",
            font=("Arial",11,"bold"),
            relief="flat",
            height=2
        )

        mostrar_datos(True)
        actualizar_progreso()

    interfaz_registro_v3()

    actualizar_camara()
