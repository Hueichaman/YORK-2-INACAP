# Robot HEXMOVE YORK 2 – INACAP

**Proyecto de recuperación, modernización e integración de un robot móvil autónomo.**

Carrera de Automatización y Robótica Industrial · INACAP · 2026

## 1. Descripción del proyecto

Este proyecto tiene como propósito recuperar la operatividad del robot HEXMOVE YORK 2 y ampliar sus capacidades mediante la integración de sistemas de control, inteligencia artificial, visión artificial y navegación robótica.

El sistema combina una NVIDIA Jetson Nano, encargada del procesamiento de alto nivel, con una placa controladora CFV2 basada en ESP32, responsable del accionamiento de los motores y otros periféricos. La interfaz YORK CONTROL CENTER permite operar, configurar y supervisar el robot.

El repositorio busca facilitar el mantenimiento, la recuperación del software y la continuidad del proyecto por parte de futuros estudiantes y docentes de INACAP.

## 2. Funcionalidades

- Control manual del robot mediante la interfaz de usuario y joystick compatible.
- Detección del entorno mediante un sensor LiDAR de 360° y generación de mapas con ROS.
- Detección de personas, reconocimiento facial y seguimiento visual de usuarios registrados.
- Reconocimiento local de comandos de voz mediante Vosk, sin requerir conexión a Internet para esta función.
- Control de la orientación de la cámara mediante servomotor.
- Supervisión de proximidad y parada de seguridad ante condiciones de bloqueo o datos insuficientes.
- Avisos sonoros mediante el buzzer de la placa CFV2.
- Herramientas de diagnóstico y visualización de sensores desde YORK CONTROL CENTER.

El comportamiento autónomo depende de las condiciones del entorno, la iluminación, la calibración y el estado de los sensores. Las funciones de seguridad no sustituyen la supervisión del operador.

## 3. Hardware principal

| Componente | Función |
| --- | --- |
| HEXMOVE YORK 2 | Plataforma móvil de cuatro ruedas |
| NVIDIA Jetson Nano | Procesamiento, visión artificial, navegación y ejecución de la interfaz |
| Placa CFV2 con ESP32 | Control de motores y periféricos |
| LiDAR LD06 | Medición de distancias y percepción del entorno en 360° |
| Logitech C920s PRO HD | Captura de imágenes y audio |
| Servomotor | Orientación de la cámara |
| Buzzer | Avisos sonoros |
| Joystick compatible | Control manual |
| Batería y sistema de alimentación | Suministro de energía |

## 4. Arquitectura del sistema

```mermaid
flowchart TD
    C[Camara y microfono] --> J[Jetson Nano]
    L[LiDAR LD06] --> J
    U[Interfaz YORK CONTROL CENTER] <--> J
    J <-->|Comunicacion serie USB| E[Placa CFV2 - ESP32]
    E --> M[Cuatro motores]
    E --> B[Buzzer]
```

La Jetson Nano procesa la información de los sensores y genera las órdenes de movimiento. La CFV2 ejecuta las órdenes de bajo nivel. La supervisión de seguridad debe permanecer activa durante la operación.

## 5. Organización del repositorio

Se propone la siguiente estructura. Las carpetas de respaldo y documentación se incorporarán cuando sus archivos estén disponibles.

```text
YORK-2-INACAP/
├── 01 - YORK CONTROL CENTER/   # Software de la Jetson Nano
├── 02 - Arduino CFV2/         # Proyecto Arduino y código fuente
├── 03 - Respaldo Firmware/    # Imagen binaria del ESP32 (opcional)
├── 04 - Documentación/        # Manual de uso y documentación técnica
└── README.md
```

El código fuente de Arduino (`.ino` y archivos asociados) permite estudiar y modificar la programación de la CFV2. Una imagen completa de la memoria flash (`.bin`), si se incluye, permite restaurar una versión del firmware, pero no sustituye al código fuente editable.

## 6. Entorno de software

El proyecto se desarrolló sobre la siguiente plataforma:

| Software | Entorno de referencia |
| --- | --- |
| Sistema operativo de la Jetson | Ubuntu 18.04 LTS |
| ROS | Melodic |
| Python | 3.6 |
| Interfaz gráfica | Tkinter |
| Visión artificial | OpenCV y Jetson Inference |
| Reconocimiento de voz | Vosk |
| Mapeo | ROS y Hector SLAM |
| Programación de la CFV2 | Arduino IDE con soporte para ESP32 |

Se recomienda conservar el entorno original para evitar incompatibilidades. No se garantiza el funcionamiento directo con versiones más recientes de las dependencias.

## 7. Descarga e instalación

### Descargar el proyecto

1. En la página principal del repositorio, seleccionar **Code → Download ZIP**.
2. Extraer el contenido del archivo comprimido.
3. Identificar las carpetas correspondientes al software de la Jetson Nano y al proyecto Arduino.

### Software de la Jetson Nano

1. Realizar una copia de seguridad del sistema y de la aplicación instalada.
2. Transferir la carpeta `YORK CONTROL CENTER` a la Jetson Nano.
3. Verificar las dependencias, los modelos de IA, los controladores ROS, los permisos y las rutas de los dispositivos USB.
4. Comprobar que la configuración de los sensores y la comunicación con la CFV2 corresponden al robot utilizado.
5. Iniciar la aplicación desde el entorno gráfico de la Jetson. En la instalación de referencia, el menú principal se encuentra en `YORK_APP/york_app.py`. Si se utiliza un servicio de inicio automático, revisar su configuración y evitar ejecutar dos instancias simultáneas.

La copia del repositorio no constituye por sí sola una imagen completa del sistema operativo ni garantiza una instalación automática. Los modelos, bibliotecas y configuraciones externas deben estar disponibles en el equipo.

### Programación de la placa CFV2

1. Realizar un respaldo del firmware instalado antes de efectuar cambios.
2. Abrir el proyecto `.ino` en Arduino IDE, conservando sus archivos y bibliotecas asociados.
3. Seleccionar la configuración de placa ESP32 compatible con la CFV2 y el puerto serie correspondiente.
4. Verificar las dependencias y compilar el programa.
5. Con los motores deshabilitados y sin otros programas utilizando el puerto serie, cargar el firmware únicamente si es necesario.
6. Verificar el funcionamiento y las protecciones antes de habilitar el movimiento.

La versión del paquete de placas ESP32 y las bibliotecas deben coincidir con las utilizadas por el código fuente. No actualizar ni reprogramar una instalación funcional sin respaldo previo.

## 8. Uso del robot

- Encender el sistema y esperar la inicialización de la Jetson Nano y sus periféricos.
- Abrir YORK CONTROL CENTER y comprobar el estado de la cámara, el LiDAR y la comunicación con la CFV2.
- Seleccionar el modo de operación correspondiente: control manual, diagnóstico o funciones autónomas disponibles.
- Para el seguimiento por voz, registrar previamente al usuario desde la interfaz y utilizar el comando `YORK, sígueme`, conforme a las instrucciones del manual de uso.
- Mantener supervisión directa durante las pruebas y detener el robot si presenta un comportamiento inesperado.

Consultar el manual de uso para conocer el procedimiento de operación, el listado completo de comandos de voz, los avisos sonoros y las recomendaciones de mantenimiento.

## 9. Seguridad y mantenimiento

- Realizar las primeras pruebas con las ruedas sin contacto con el suelo o los motores deshabilitados, según corresponda.
- Operar en un espacio despejado, alejado de escaleras, desniveles y obstáculos peligrosos.
- No anular las protecciones del LiDAR ni los mecanismos de parada de seguridad.
- Desconectar la alimentación antes de intervenir el cableado o los componentes mecánicos.
- Conservar una copia del código fuente y del firmware funcional antes de efectuar modificaciones.
- No publicar contraseñas, credenciales, imágenes de usuarios registrados ni modelos biométricos entrenados con sus datos.

Este prototipo tiene una finalidad educativa. No es un sistema de seguridad certificado y requiere supervisión humana durante su operación.

## 10. Continuidad del proyecto

Este repositorio se ha planteado como una base de trabajo para futuras generaciones de estudiantes. Las mejoras pueden documentarse mediante versiones, registro de cambios y pruebas de validación, conservando una copia de las versiones funcionales.

Se recomienda registrar cualquier modificación de hardware, software, parámetros de navegación o conexiones eléctricas para facilitar el mantenimiento posterior.

## 11. Créditos y condiciones de uso

Proyecto académico desarrollado por estudiantes de INACAP durante 2026, sobre la plataforma HEXMOVE YORK 2 y la placa controladora CFV2.

Los componentes, bibliotecas y desarrollos de terceros conservan sus respectivos derechos y licencias. La publicación de este repositorio no implica por sí misma autorización para redistribuir o reutilizar materiales de terceros. Las condiciones de distribución del código propio deberán definirse con los autores y la institución antes de su publicación pública.

---

**YORK 2 · Robótica móvil, inteligencia artificial y automatización.**
