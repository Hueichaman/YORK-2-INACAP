# Estado del proyecto YORK — 8 de diciembre de 2026

## Cierre — audio, visión, monitor y LiDAR

- Audio: bloques PCM de 25 ms, 16 kHz, 40 bloques por segundo y hasta 8 pendientes. Se conserva el presupuesto de 200 ms y la consulta parcial de Vosk cada 50 ms. Hay precalentamiento local, purga de PCM atrasado y rechazo de resultados vencidos. Desborde, discontinuidad y vencimiento ordenan STOP prioritario. La telemetría muestra cola, espera, tiempo transcurrido y CPU del hilo, RMS y discontinuidades.
- En la primera simulación instrumentada se registraron dos paradas por audio vencido. Un ciclo llegó a 382 ms mientras el máximo de CPU del hilo en esa ventana fue 92,5 ms. Las pruebas posteriores con bloques más cortos registraron una parada por ventana de 65 s. El buzzer elevó el RMS en algunas ventanas, sin evidencia de que produjera directamente las paradas. La prioridad relativa de voz quedó activa (visión con nice +3 y JPEG a menor prioridad). Se retiró la afinidad fija porque también venció un bloque y no demostró ventajas suficientes. La frecuencia de paradas bajó en estos ensayos, pero queda pendiente validar la estabilidad con voz real sostenida. No se aumentó el plazo de audio.
- Visión: se registran ausencia de rostro o cuerpo, varias personas o rostros, LBPH insuficiente, reconfirmación y demás motivos de pérdida. Los vencimientos quedan registrados por el watchdog y su telemetría. Se informa FPS y se conserva la relación de aspecto desde el JPEG. El visor se publica hasta cuatro veces por segundo sin reducir la frecuencia de detección.
- Banco visual: escena vacía, 8,11 FPS, edad anterior mediana/máxima 346/392 ms. Rostro registrado, 6,61 FPS y 403/435 ms. Esto explica parte de la diferencia frente al máximo presencial de 521,2 ms. La oclusión breve conservó el objetivo; varias personas produjeron pérdida definitiva y la reaparición no reanudó la sesión. Un rostro externo tuvo 0 aceptaciones en 26 tramas del mismo ejemplo.
- LiDAR: cada entrada observada en BLOQUEADO registra mínimo, ángulo de /scan y edades de la trama y recepción. Ejemplo real: 0,086 m, 31,06 grados y 78,2 ms de edad de trama. El banco probó dos entradas en bloqueo con sus datos. El radio sigue en 390 mm y se conserva el barrido completo.
- Panel: diagnóstico y autónomo comparten la distribución redimensionable, estados compactos arriba, cámara e historial desplazable con proporción aproximada 60/40, FPS y objetivo, y controles en dos columnas. DETENER YORK permanece visible. El JPEG se redimensiona solo al cambiar la imagen o el espacio.
- Validación: 6 pruebas nuevas y 22 de regresión pasaron en Python 3.6.9. La simulación mantuvo Hector apagado y el LiDAR activo. La prueba del panel verificó geometría, aspecto y botón de parada a 720 × 560 y 1.160 × 730 en ambos modos. El cierre del robot confirmó OK STOP y MOTORES DESHABILITADOS.
- Pendiente: repetir con una persona registrada y audio real, usando los nuevos diagnósticos para medir la cola bajo carga. Revisar el retorno persistente de LiDAR en el sector registrado. Mantener watchdog de 500 ms, PWM 15, límite de 10 s, perfil de 5 W y las protecciones actuales.

Archivos actualizados: `prueba_voz.py`, `reconocimiento_facial.py`, `york_continuo.py`, `modo_autonomo.py`, `seguridad_lidar.py`, `puente_lidar.py` y `controlador_lidar.py`. Respaldos previos: `respaldo_audio_vision_panel_2ojatp6f`, `respaldo_audio_pcm_rix2ifv2`, `respaldo_audio_cadencia_ax93gr93`, `respaldo_aspecto_monitor_b016c8sk`, `respaldo_prioridad_voz_t4w94kwu`, `respaldo_cierre_panel_i4w1kknn`, `respaldo_afinidad_av_rv9hll94` y `respaldo_retirar_afinidad_lgakjavl`. Copia final verificada en `respaldo_panel_audio_20261208_173634`.

---

## Actualización posterior — estabilidad de visión, USB y gestión de usuarios

### Cambios vigentes

- Cada activación, pausa y estado visual lleva un identificador de sesión. La pausa de una sesión anterior se descarta en visión, y el coordinador descarta tramas, confirmaciones y errores ajenos a la sesión vigente.
- Una imagen incierta detiene el movimiento. Si el mismo rostro vuelve durante la reconfirmación, se conserva el objetivo y se exige confirmación fresca antes de volver a autorizar movimiento. La pérdida definitiva cancela la sesión y exige una nueva orden.
- Cerrar inesperadamente visión, perder micrófono, perder LiDAR o retirar el enlace USB de la CFV2 inhibe el control y solicita STOP. Si se pierde el propio enlace CFV2, el host no puede confirmar que STOP llegue a la placa.
- Los alias se editan desde el registro, se verifican con el léxico local de Vosk y se comprueban contra colisiones normalizadas y palabras de parada. Los alias compatibles existentes se migraron al registro, fuera de Python. La utilidad antigua de seguimiento requiere ahora un nombre registrado como argumento.
- En el panel de diagnóstico, con YORK detenido y sin seguimiento activo, **GESTIONAR USUARIOS** confirma `OK STOP` y libera la cámara. Al cerrar el registro, YORK recarga visión y voz y espera sus confirmaciones. También está disponible **RECARGAR USUARIOS**. ROS y el LD06 siguen activos.
- Los lectores activos filtran archivos de imagen antes de llamar a OpenCV. OpenCV 3.2 abortó al intentar abrir `alias_voz.json` como imagen durante una primera prueba. Se reprodujo el diagnóstico y se comprobó la recuperación con el filtro.
- Se conserva la parada por saturación de audio. El historial distingue `DIAGNOSTICO PARADA: SATURACION DE AUDIO` de una parada reconocida por Vosk.

Archivos de código modificados: `reconocimiento_facial.py`, `york_continuo.py`, `usuarios_york.py`, `registro_personas.py`, `seguimiento_autonomo.py`, `modo_autonomo.py`, `prueba_voz.py` y `controlador_facial.py`. La configuración personal migrada está en `personas/hueicha/alias_voz.json`. Se conservaron 150 fotografías originales.

Respaldos previos: `respaldo_sesiones_vision_fcvuihz_/`, `respaldo_registro_recarga_rkgquyda/`, `respaldo_confirmacion_recarga_g66xxe3l/`, `respaldo_filtro_fotos_ovmcgok9/`. El estado final de código y del informe, junto con el archivo de alias, está en `respaldo_avance_20261208_170359/`, con manifiesto SHA-256.

### USB y seguridad

- La C920 (046d:08e5) figura con política `auto`, demora de 2 s y estado suspendido al estar inactiva. El CP2102 y el HL-340 figuran con política `on`. Los tres comparten el hub Realtek. La política actual del CP2102 es `on`. Los registros históricos no permiten determinar su política en el momento de su corte ni atribuir las desconexiones al autosuspend de la C920.
- Vídeo y micrófono simultáneos durante 65 s: 1.940 imágenes, cero errores de lectura y audio activo. La C920 figuró activa en las 16 consultas durante captura. El kernel registró un reset al abrirla, sin desconexión durante la ventana. El ensayo integrado final tampoco registró nuevas desconexiones USB en el filtro del kernel.
- Voltaje, corriente y potencia de INA3221 no fueron legibles con el usuario de trabajo. No se ha identificado la causa de los cortes anteriores. Revisar uno a uno el cable, el hub y la alimentación con medición externa si reaparecen. Mantener intacta la configuración energética durante la comprobación.
- Al finalizar, la CFV2 confirmó `OK STOP` y `MOTORES DESHABILITADOS`. Los límites vigentes son watchdog 500 ms, radio LiDAR 390 mm, perfil 5 W, PWM 15 y prueba de 10 s.

### Validación

- 22 pruebas unitarias y de regresión pasaron en Python 3.6.9. Incluyeron eventos de desconexión simulados, límites, alias, recarga, pausa antigua, reconfirmación y buzzer. Se verificaron alta, alias local «luz» y baja desde Tkinter con un registro temporal.
- El banco con detectores reales confirmó que una oclusión de una imagen detiene, reconfirma al mismo objetivo y evita la cancelación anterior. Con varias personas, 22 tramas no autorizaron seguimiento y se confirmó pérdida definitiva. La reaparición no reanudó la sesión. La pausa de una sesión antigua fue ignorada. Un rostro externo controlado obtuvo cero aceptaciones en 26 tramas del mismo rostro.
- Simulación integrada de 65 s con cámara, Vosk, visor, LD06 y CFV2: 156 tramas en aproximadamente 21 s de seguimiento activo a 7,57 FPS. Latencia mediana/p95/p99/máxima: 181/228/254/275 ms. Edad anterior: 313/365/402/408 ms. Cero vencimientos de 500 ms en 155 reemplazos. La ventana incluyó reposo. RAM máxima 2.817 MiB, GPU máxima 99 %, CPU/GPU máximas 34/35 °C. CPU media sobre un núcleo: visión 34,9 %, Vosk 20,4 %, coordinador 14,0 %, LD06 4,6 % y puente 1,6 %.
- La simulación no confirmó a una persona real en esa ventana. Vosk emitió dos paradas por saturación de audio, una durante el seguimiento. Los nombres se probaron con órdenes inyectadas. La recarga real usó una galería temporal con un perfil de prueba «Clara» y alias «luz»; visión y voz se reemplazaron y el LD06 conservó sus PID. El buzzer confirmó dos avisos después de STOP. Los únicos comandos serie permitidos en el arnés fueron STOP, PING, BEEP y STATUS.
- Durante los 64 muestreos del ensayo, LiDAR siguió informando `BLOQUEADO` y Hector se mantuvo apagado. En una comprobación separada, Hector produjo una pose válida bajo demanda y cerrar el mapeo conservó los PID del LD06 y del puente.

### Pendientes y procedimiento de la próxima sesión

1. En **Diagnóstico y pruebas → INICIAR SIMULACION**, esperar `YORK LISTO`, comprobar LiDAR y verificar Hector apagado. Colocar una única persona registrada frente a la cámara, decir «YORK sígueme», esperar cinco segundos, ocultar brevemente el rostro, volver a mostrarlo y decir «YORK para». Repetir con el nombre o alias, y luego con una persona desconocida y con dos personas. Registrar el motivo de cada parada y la edad anterior al reemplazo.
2. Para inscribir a alguien, detener la sesión de seguimiento, abrir **GESTIONAR USUARIOS**, marcar el consentimiento y capturar. Seleccionar el registro y guardar el alias si hace falta. Cerrar la ventana y esperar `USUARIOS RECARGADOS`. Verificar con voz real y grabaciones o imágenes independientes autorizadas.
3. Si se prueba una retirada USB física, mantener previamente el corte de alimentación de los motores, confirmar STOP, trabajar en simulación y retirar solo un periférico por vez. Registrar el mensaje de desconexión y el estado de LiDAR. Reconectar y reiniciar la sesión de YORK entre casos. La pérdida del enlace con la CFV2 requiere verificar por separado el mecanismo de parada de la placa.
4. Investigar la saturación de audio con marcas de carga y cola. Mantener la parada prioritaria. Repetir la prueba de edad de imagen con reconocimiento real sostenido y buscar el objetivo de 450 ms sin alterar el watchdog. Inspeccionar el retorno cercano del LiDAR sin cambiar el radio.

---

## Historial del cierre anterior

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
