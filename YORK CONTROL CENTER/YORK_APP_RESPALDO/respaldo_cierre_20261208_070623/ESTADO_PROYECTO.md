# Estado del proyecto YORK — 8 de diciembre de 2026

Directorio de trabajo en la Jetson Nano: `/home/robot-york/Desktop/YORK CONTROL CENTER/YORK_APP`.
Presentación del proyecto: martes 15 de diciembre de 2026.

## Cambios de la jornada

- **SSH por Tailscale.** Se configuró una clave Ed25519 en Windows. La conexión no interactiva a `robot-york@robotyork-desktop` devolvió `robotyork-desktop` y permitió leer YORK_APP.
- **Seguimiento multiusuario.** El vocabulario deriva de los nombres registrados y rechaza coincidencias ambiguas. La orden transmite el objetivo a visión. «YORK sígueme» fija la primera identidad registrada confirmada con una sola persona y un solo rostro visibles. Una sola imagen incierta ordena parar manteniendo el objetivo. Dos imágenes frescas consecutivas sin confirmarlo cancelan la sesión. Una pérdida confirmada requiere una nueva orden.
- **Latencia de visión.** El arranque calienta los detectores antes de anunciar disponibilidad. Durante el seguimiento se eliminó la pausa fija de 50 ms y se conserva solo la captura pendiente más reciente. Ambos detectores reutilizan la imagen CUDA. LBPH conserva su rejilla y umbral de 75, con hasta 20 fotos válidas por persona distribuidas a lo largo del registro. Las 150 fotos originales se conservaron. El JPEG se genera aparte. Se mide la edad de la imagen anterior al reemplazarla y queda registrado el motivo de cada cancelación.
- **Buzzer físico.** Se usa la CFV2 únicamente después de `OK STOP`. El movimiento queda inhibido durante el aviso; el control no retiene el bloqueo de datos visuales al esperar serie.
- **Hector bajo demanda.** YORK_APP mantiene maestro ROS, LD06, `/scan` y puente LiDAR durante la sesión. Hector y el puente angular se inician para mapeo o cuando un modo habilitado solicita un giro medido. El seguimiento visual corrige por posición en la imagen. Un giro por grados mide el desplazamiento con una pose válida de SLAM. Si la pose falta, el solicitante debe repetir la orden cuando esté disponible. Parada, reposo y el paso a seguimiento visual cierran Hector sin cerrar el LiDAR. Se añadió un bloqueo de sesión y el panel distingue el estado de LiDAR del de Hector.

## Archivos de código modificados

| Archivos | Cambio |
|---|---|
| `usuarios_york.py`, `vocabulario_york.py`, `interprete_voz.py` | Registro dinámico, gramática, nombres ambiguos y alias de voz. |
| `prueba_voz.py` | Filtro de vocabulario local y confirmación con resultado final para seguimiento. |
| `reconocimiento_facial.py`, `detector_facial.py` | Selección LBPH, precarga, captura reciente, reutilización CUDA, JPEG y telemetría. |
| `york_continuo.py` | Identidad fija, watchdog, cancelaciones, buzzer, sesión única y mapeo bajo demanda. |
| `controlador_lidar.py`, `controlador_angular.py` | Procesos independientes y caducidad de datos de seguridad y orientación. |
| `movimiento_continuo.py` | Verificación de pose para giros medidos antes de ARM. |
| `modo_autonomo.py` | Indicadores independientes de LiDAR y Hector, y objetivo dinámico. |

## Respaldos

Todas las rutas son relativas a YORK_APP. El respaldo final de los 11 archivos vigentes y este informe está en `respaldo_cierre_20261208_070623/`. Su manifiesto `SHA256SUMS` permite verificar las copias.

| Etapa | Respaldos anteriores a cada intervención |
|---|---|
| Seguimiento multiusuario y voz | `respaldo_seguimiento_qw4lnrrk/`, `respaldo_seguimiento_eunxdn0g/`, `respaldo_seguimiento_vn7px8x9/`, `respaldo_seguimiento_byy7snf8/` |
| Watchdog, bloqueos y JPEG | `respaldo_diagnostico_vision_s2o8mjx_/`, `respaldo_diagnostico_vision_540mfmyf/` |
| Optimización de visión y buzzer | `respaldo_optimizacion_vision_188k2q24/`, `respaldo_optimizacion_vision_t39kb6d9/` |
| Hector bajo demanda | `respaldo_slam_bajo_demanda_mfoxv4wq/`, `respaldo_slam_bajo_demanda_knmftrgr/` |

## Resultados de las pruebas

- El seguimiento multiusuario pasó 14 pruebas sin hardware. En simulación, «YORK sígueme» reconoció a Hueicha. La muestra de imágenes externas rechazó cuatro evaluaciones LBPH, una muestra insuficiente para validar el reconocimiento en campo.
- Tras optimizar visión, la simulación registró una edad anterior mediana de 433 ms, con 6 de 32 reemplazos por encima de 500 ms. La ESP32 respondió `OK STOP` y `OK BEEP` en una prueba acotada que solo envió parada y aviso.
- Se midieron cinco configuraciones en ventanas de 62 s por etapa. Con visión aislada se obtuvieron 6,58 FPS y 0/407 vencimientos. Con monitor y LiDAR, sin Hector, se obtuvieron 6,29 FPS, edad máxima de 469 ms y 0/389 vencimientos. Al añadir Hector, se midieron 6,10 FPS, edad máxima de 571 ms y 2/377 vencimientos. La ventana adicional en vivo con Hector dio 6,11 FPS y 0/378 vencimientos.
- La separación de Hector pasó 15 pruebas unitarias y 14 de regresión. Abrieron ambos paneles Tkinter. En ROS real se probaron seguimiento, mapeo, parada, reposo y un fallo provocado del nodo Hector con la ESP32 excluida. El maestro, LD06 y puente conservaron sus PID. Se registraron 181 informes LiDAR y un intervalo máximo de 103,8 ms.
- Al cierre se comprobó la sintaxis de los 11 archivos con Python 3.6.9. No quedaron procesos de prueba activos ni ocupantes de `/dev/video0`. La ESP32 respondió `OK STOP` y `STATUS MOTORES DESHABILITADOS`.

## Pendientes

- Validar en vivo a Daniel, Angela y Hueicha con imágenes nuevas, y a una persona desconocida frente a la cámara. Variar iluminación y posición.
- Vosk local no incluye «Hueicha» en su léxico. Para esa identidad están disponibles «YORK sigue a persona uno» y «YORK sigue a huey cha». Falta validar el alias fonético con audio real.
- Repetir la medición integrada con el nuevo arranque sin Hector y comprobar el objetivo de edad inferior a 450 ms, incluidos los picos. Si se produce una cancelación, anotar el mensaje exacto y el estado de visión. Una pérdida definitiva y un vencimiento del watchdog tienen significados distintos.
- Si reaparece el bloqueo constante del LiDAR, revisar el sector de 310–330° del sensor. En una medición anterior se observaron retornos de 315–330 mm dentro del radio de seguridad de 390 mm. No cambiar el radio para ocultar la causa.
- Verificar los giros medidos y la pérdida de orientación en movimiento solo con autorización. Los scripts antiguos conservan el arranque combinado, mientras YORK_APP usa el arranque separado.

## Próxima sesión

1. Desde Windows, comprobar SSH con `ssh -o BatchMode=yes robot-york@robotyork-desktop hostname`. En la Jetson, entrar a YORK_APP y, si hace falta verificar la copia final, ejecutar `(cd respaldo_cierre_20261208_070623 && sha256sum -c SHA256SUMS)`.
2. En una terminal gráfica de la Jetson, ejecutar `python3 york_app.py` desde YORK_APP. Abrir **Diagnóstico y pruebas → INICIAR SIMULACION**. Esperar `YORK LISTO`, **LiDAR de seguridad** activo y **Hector y orientación** apagado.
3. Probar «YORK sigue a Daniel», «YORK sigue a Angela», el alias de Hueicha y «YORK sígueme». Comprobar también la aparición de varias personas, la pérdida de identidad y «YORK para». Registrar los tiempos y los motivos de cancelación antes de editar.
4. Probar «YORK mapa», luego «YORK para» o «YORK descansa», y verificar que Hector se apaga mientras LiDAR sigue informando. Terminar con **DETENER YORK** y confirmar que la cámara queda libre y `STATUS` indica motores deshabilitados.
5. Mantener Python 3.6.9, operación local, perfil de 5 W, watchdog de 500 ms, protección LiDAR, PWM 15 y límite de prueba de 10 s. Crear respaldo antes de editar y comprobar sintaxis después. Solicitar autorización antes de activar motores, reiniciar servicios o usar sudo.
