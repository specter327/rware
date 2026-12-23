# ASP — Especificación funcional

## 1. Propósito y alcance

Este documento establece los requisitos funcionales verificables de ASP v1. Define el comportamiento observable de ASP-X (ASP Executor) y ASP-R (ASP Recovery), sus diferencias operativas y las condiciones que deben cumplirse antes, durante y después del procesamiento.

ASP trabaja exclusivamente a nivel de archivos. Las unidades de almacenamiento seleccionadas delimitan el ámbito de descubrimiento y procesamiento; no se cifran sectores, particiones, tablas de particiones, dispositivos de bloques ni estructuras de sistemas de archivos en bruto.

El objetivo de ASP-X es asegurar todos los archivos elegibles del ámbito seleccionado, no una selección manual de archivos. La cobertura debe ser tan amplia como resulte compatible con la continuidad operativa del sistema operativo. Por tanto, el escaneo será exhaustivo dentro del ámbito admitido, mientras que la clasificación y las reglas de protección impedirán transformar archivos cuya modificación pueda comprometer el arranque, la estabilidad o las funciones esenciales del sistema.

ASP-R tiene el objetivo inverso: localizar automáticamente los archivos asegurados dentro de la unidad seleccionada y recuperarlos sin exigir que el usuario indique cada archivo individualmente.

## 2. Términos funcionales

- **Unidad seleccionada:** volumen o unidad de almacenamiento que el usuario incluye en una ejecución.
- **Ámbito de escaneo:** conjunto de directorios y archivos que ASP puede recorrer dentro de las unidades seleccionadas.
- **Archivo elegible:** archivo que, tras aplicar las reglas de clasificación y protección, puede procesarse sin comprometer las condiciones de seguridad operacional.
- **Archivo protegido/excluido:** archivo que ASP no debe transformar debido a su función, estado, tipo, ubicación, permisos, dependencia del sistema o riesgo operacional.
- **Archivo asegurado:** archivo cuyo contenido puede verificarse criptográficamente como producido por una versión compatible de ASP-X y que puede recuperarse con la clave correspondiente.
- **Pareja de fabricación:** conjunto de ASP-X y ASP-R de la misma versión e identificación de copia.

Los metadatos de fabricación y los indicadores de nombre son datos de identificación y control. Por sí solos no constituyen prueba criptográfica de que un archivo esté asegurado.

## 3. Requisitos comunes

### 3.1 Descubrimiento y alcance

- **ASP-COM-001:** ASP debe aceptar una o más unidades de almacenamiento como ámbito de ejecución, conforme a los parámetros de configuración admitidos.
- **ASP-COM-002:** el escaneo debe recorrer automáticamente el ámbito seleccionado; no debe requerir que el usuario enumere los archivos individualmente.
- **ASP-COM-003:** la selección de una unidad no autoriza operaciones de bajo nivel sobre el volumen. El procesamiento se limita al contenido de archivos.
- **ASP-COM-004:** ASP debe identificar y tratar de forma controlada archivos inaccesibles, enlaces simbólicos, archivos especiales, puntos de montaje y cambios concurrentes. No debe ampliar inadvertidamente el ámbito de ejecución.
- **ASP-COM-005:** el escaneo debe registrar resultados diferenciados para archivos procesados, omitidos, protegidos y fallidos.
- **ASP-COM-006:** un fallo individual no debe presentarse como éxito de ese archivo ni ocultar el resultado de los demás. El resultado global debe reflejar los fallos parciales.
- **ASP-COM-007:** ASP debe validar parámetros, versión, identificación de copia, condiciones de licencia aplicables y disponibilidad de los recursos requeridos antes de iniciar transformaciones.
- **ASP-COM-008:** ASP debe utilizar fscryptography para las operaciones criptográficas. No debe reimplementar los mecanismos de cifrado, autenticación o publicación segura proporcionados por esa biblioteca.
- **ASP-COM-009:** los archivos y programas deben conservar los metadatos de versión e identificación de copia definidos por las reglas de fabricación. Su formato y mecanismo de validación se concretarán en el diseño técnico.
- **ASP-COM-010:** ASP no debe registrar claves criptográficas, secretos ni contenido de archivos.
- **ASP-COM-011:** los resultados de una ejecución deben poder correlacionarse con la versión del software, la identificación de copia y la unidad examinada.
- **ASP-COM-012:** las operaciones deben tratar interrupciones, colisiones, falta de espacio, permisos insuficientes y cambios concurrentes sin declarar como completado un archivo que no haya terminado y superado las verificaciones requeridas.

## 4. ASP-X — Aseguramiento

### 4.1 Objetivo y modalidad

ASP-X asegura automáticamente todos los archivos elegibles de las unidades seleccionadas. Su criterio de cobertura es global dentro del ámbito: no solicita una lista de archivos ni una selección individual.

ASP-X está orientado a ejecución mediante CLI o sin interfaz. No tendrá WebGUI en v1.

- **ASP-X-001:** ASP-X debe escanear automáticamente las unidades seleccionadas.
- **ASP-X-002:** ASP-X debe descubrir los archivos dentro del ámbito de escaneo sin solicitar rutas de archivos individuales.
- **ASP-X-003:** ASP-X debe evaluar los archivos descubiertos mediante una política de clasificación antes de transformarlos.
- **ASP-X-004:** ASP-X debe asegurar todos los archivos clasificados como elegibles, sujeto a las condiciones de autorización, licencia, disponibilidad de clave y seguridad operacional.
- **ASP-X-005:** ASP-X no debe limitar arbitrariamente el aseguramiento a una lista fija de extensiones o formatos si fscryptography puede procesar el archivo como flujo de bytes y las demás reglas permiten su transformación.
- **ASP-X-006:** ASP-X debe omitir o proteger los archivos cuya transformación pueda impedir o degradar el arranque, la estabilidad, la actualización, la recuperación o cualquier función esencial del sistema operativo.
- **ASP-X-007:** la política de protección debe considerar, como mínimo, la función del archivo, su ubicación, su uso por procesos o servicios esenciales, su estado y las consecuencias de que el contenido permanezca cifrado mientras el sistema está en funcionamiento.
- **ASP-X-008:** ASP-X debe mantener operativo el sistema durante y después del aseguramiento. No debe transformar archivos esenciales en un estado que impida al sistema operativo utilizarlos cuando los necesite.
- **ASP-X-009:** el escaneo debe ser amplio y no debe confundirse con la autorización para modificar indiscriminadamente todos los archivos. La clasificación de seguridad determina qué archivos pueden transformarse.
- **ASP-X-010:** ASP-X debe detectar y tratar de forma idempotente los archivos que ya estén asegurados. Un sufijo o metadato nominal no será suficiente para afirmar que el contenido está asegurado; debe utilizarse la verificación criptográfica correspondiente.
- **ASP-X-011:** ASP-X debe comprobar la licencia antes de iniciar el aseguramiento y no debe ejecutar transformaciones cuando la licencia haya expirado, sea inválida o no pueda satisfacer la política de validación vigente.
- **ASP-X-012:** si la licencia expira durante una ejecución, ASP-X debe aplicar una política de interrupción segura que no deje un archivo presentado como completado si la transformación no concluyó correctamente. El tratamiento exacto del límite temporal se definirá en el diseño técnico.
- **ASP-X-013:** ASP-X debe ofrecer CLI y ejecución sin interfaz. En ambos modos deben conservarse las mismas reglas de clasificación, autorización, validación y procesamiento.
- **ASP-X-014:** la ausencia de interfaz no elimina las validaciones ni las autorizaciones obligatorias. Una ejecución no interactiva debe recibirlas mediante parámetros o una configuración previamente autorizada.

### 4.2 Clasificación y protección del sistema operativo

La clasificación es obligatoria y debe seguir la política normativa de [classification-policy.md](classification-policy.md). Las bases de datos, credenciales, secretos y configuraciones de aplicaciones son elegibles y no pueden excluirse por categoría, formato, ubicación o sensibilidad. ASP-X debe clasificar primero cada unidad como principal o secundaria y aplicar la política correspondiente. La principal contiene el sistema operativo y el entorno de usuarios; las secundarias contienen exclusivamente datos y admiten un aseguramiento más amplio. ASP-X debe asegurar todos los archivos clasificados como ELIGIBLE. PROTECTED se reserva para dependencias esenciales del sistema operativo; ACTIVE permite únicamente un aplazamiento temporal cuando no pueda garantizarse una transformación consistente, con reintento posterior. UNSUPPORTED, UNKNOWN y ERROR deben reportarse con motivos identificables.

Windows y GNU/Linux deben contar con perfiles independientes, versionados y validados: [perfil Windows](profiles/windows.md) y [perfil GNU/Linux](profiles/gnu-linux.md). Hasta completar el perfil de una plataforma, ASP-X debe operar de forma conservadora respecto de las dependencias del sistema operativo, sin convertir los datos de aplicaciones en una categoría excluida.

### 4.3 Licencia de ASP-X

- **ASP-X-LIC-001:** una licencia válida y vigente es requisito para ejecutar ASP-X.
- **ASP-X-LIC-002:** una licencia expirada no debe permitir iniciar una nueva operación de aseguramiento.
- **ASP-X-LIC-003:** la licencia no debe utilizarse como clave criptográfica ni sustituir la clave necesaria para recuperar los datos.
- **ASP-X-LIC-004:** los errores de licencia deben comunicarse explícitamente y no deben confundirse con errores de lectura, clasificación o criptografía.

## 5. ASP-R — Recuperación

### 5.1 Objetivo y modalidad

ASP-R examina automáticamente la unidad indicada, identifica los archivos asegurados y recupera los que pueda validar y procesar con la clave correspondiente. No solicita al usuario que seleccione individualmente los archivos que desea descifrar.

ASP-R tendrá dos modalidades de interfaz: CLI y WebGUI.

- **ASP-R-001:** ASP-R debe escanear automáticamente la unidad o unidades seleccionadas.
- **ASP-R-002:** ASP-R debe descubrir candidatos a recuperación sin solicitar rutas individuales.
- **ASP-R-003:** ASP-R debe identificar archivos asegurados mediante los metadatos y mecanismos de identificación definidos para ASP.
- **ASP-R-004:** los indicadores nominales, como extensiones o sufijos, solo podrán utilizarse para localizar candidatos; no bastan para confirmar que el contenido está asegurado.
- **ASP-R-005:** antes de recuperar un candidato, ASP-R debe verificar criptográficamente que el contenido corresponde a un archivo asegurado compatible y que puede autenticarse con la clave disponible.
- **ASP-R-006:** ASP-R debe recuperar automáticamente los archivos que superen las verificaciones y cumplan las condiciones de seguridad operacional.
- **ASP-R-007:** ASP-R no debe solicitar confirmación individual por cada archivo detectado. Las autorizaciones y confirmaciones generales de la ejecución se resolverán antes de iniciar el procesamiento.
- **ASP-R-008:** ASP-R debe ignorar o reportar como no recuperables los archivos que no pueda identificar, autenticar o procesar. No debe modificarlos como si fueran archivos asegurados válidos.
- **ASP-R-009:** ASP-R debe distinguir entre archivos recuperados, candidatos descartados, archivos ya recuperados, archivos incompatibles y fallos de recuperación.
- **ASP-R-010:** un archivo dañado, truncado, incompatible o autenticado con una clave incorrecta no debe producir una recuperación presentada como válida.
- **ASP-R-011:** ASP-R debe evitar sobrescribir archivos existentes o datos concurrentemente creados sin una política explícita y segura. Las colisiones deben reportarse y conservar los datos existentes.
- **ASP-R-012:** ASP-R debe poder recuperar archivos aunque la licencia de ASP-X haya expirado o no esté disponible.
- **ASP-R-013:** ASP-R debe ofrecer CLI y WebGUI. Ambas modalidades deben utilizar el mismo motor de descubrimiento, verificación y recuperación.
- **ASP-R-014:** la WebGUI debe presentar el alcance, el progreso y los resultados de la recuperación sin cambiar las reglas de seguridad ni requerir selección manual archivo por archivo.
- **ASP-R-015:** la ejecución de recuperación no debe depender de que el registro interno de fabricación esté disponible en el equipo del usuario.
- **ASP-R-016:** los archivos deben contener o acompañarse de la información necesaria para identificar su versión y copia y determinar la compatibilidad. ASP-R debe poder realizar esa identificación a partir de los archivos y los recursos entregados al usuario.

### 5.2 Licencia de ASP-R

- **ASP-R-LIC-001:** la expiración, ausencia o imposibilidad de validar la licencia de ASP-X no debe bloquear ASP-R.
- **ASP-R-LIC-002:** ASP-R no debe exigir una licencia vigente de ASP-X para recuperar archivos ya asegurados.
- **ASP-R-LIC-003:** la recuperación continúa sujeta a disponer de la clave criptográfica correcta y de una versión de ASP-R compatible.
- **ASP-R-LIC-004:** la licencia y la clave criptográfica son elementos independientes. La expiración de la primera no invalida la segunda.

### 5.3 Detección independiente del registro

ASP-R debe poder descubrir archivos asegurados sin consultar una base de datos o registro privado del propietario. La identificación debe basarse en información disponible en el propio archivo o en metadatos distribuidos junto con él, y la autenticidad debe establecerse mediante verificación criptográfica.

El registro interno de fabricación sirve para control del propietario; no es un servicio externo obligatorio para que el usuario recupere sus archivos.

## 6. Ciclo funcional de ejecución

### 6.1 Ciclo de ASP-X

1. Recibir la configuración y las unidades seleccionadas.
2. Resolver la fuente de parámetros y validar la configuración efectiva.
3. Validar versión, identificación de copia y licencia vigente.
4. Comprobar disponibilidad de la clave y recursos necesarios.
5. Delimitar las unidades y presentar o confirmar el alcance general cuando corresponda.
6. Escanear el ámbito seleccionado.
7. Clasificar los archivos y aplicar las reglas de protección del sistema operativo.
8. Asegurar los archivos elegibles mediante fscryptography.
9. Verificar el resultado de cada transformación.
10. Registrar resultados, omisiones, fallos y estado final de la ejecución.

### 6.2 Ciclo de ASP-R

1. Recibir la configuración y las unidades seleccionadas.
2. Resolver la fuente de parámetros y validar la configuración efectiva.
3. Validar versión, identificación de copia y disponibilidad de la clave.
4. Delimitar las unidades y presentar o confirmar el alcance general cuando corresponda.
5. Escanear el ámbito seleccionado.
6. Detectar candidatos a recuperación.
7. Verificar criptográficamente cada candidato y su compatibilidad.
8. Recuperar automáticamente los archivos verificables.
9. Comprobar los resultados y conservar los datos ante errores o colisiones.
10. Registrar resultados, candidatos descartados, fallos y estado final de la ejecución.

La validación de licencia vigente es obligatoria en el ciclo de ASP-X y no debe ser un requisito del ciclo de ASP-R.

## 7. Interfaz y configuración

- **ASP-UI-001:** ASP-X debe admitir CLI y ejecución sin interfaz; no debe incorporar WebGUI en v1.
- **ASP-UI-002:** ASP-R debe admitir CLI y WebGUI.
- **ASP-UI-003:** las modalidades de interfaz deben converger en el contrato común ExecutionParametersInterface.
- **ASP-UI-004:** las diferencias entre CLI y WebGUI deben limitarse a la presentación y captura de parámetros; no deben alterar las reglas funcionales.
- **ASP-UI-005:** --quiet puede silenciar estadísticas, progreso y monitoreo ordinario, pero nunca errores, advertencias críticas, solicitudes de autorización ni información indispensable para evitar una operación insegura.
- **ASP-UI-006:** los parámetros de temporizador, selección de unidades y carga de configuración deben validarse antes de iniciar el escaneo o la transformación.
- **ASP-UI-007:** --prepare-cli y --prepare-web deben producir configuraciones compatibles con el contrato común, respetando las modalidades disponibles para cada aplicación.

La matriz completa de parámetros y precedencia de fuentes se mantiene en configuration.md.

## 8. Requisitos de integridad, fallos y recuperación segura

- **ASP-INT-001:** ASP debe apoyarse en las garantías de fscryptography para transformar archivos.
- **ASP-INT-002:** un archivo solo puede declararse asegurado o recuperado después de que la operación correspondiente haya finalizado y sus verificaciones hayan sido satisfactorias.
- **ASP-INT-003:** una interrupción no debe convertir archivos parciales o temporales en resultados válidos.
- **ASP-INT-004:** ante una colisión de destino, ASP debe conservar los datos existentes y reportar el conflicto.
- **ASP-INT-005:** los errores de un archivo no deben provocar que el informe global oculte el estado de los demás archivos.
- **ASP-INT-006:** ASP debe distinguir entre finalización completa, finalización parcial, cancelación y fallo.
- **ASP-INT-007:** ASP-R debe priorizar la conservación del archivo asegurado cuando no pueda completar una recuperación válida.
- **ASP-INT-008:** las operaciones no deben depender de que el nombre o la extensión del archivo permanezcan intactos.
- **ASP-INT-009:** el sistema debe detectar cambios concurrentes que invaliden las condiciones bajo las que comenzó una transformación.
- **ASP-INT-010:** la recuperación debe ser posible en una instalación o equipo distinto, siempre que se disponga de la pareja ASP-R compatible, los archivos y la clave correcta.

## 9. Criterios de aceptación funcional

Una implementación de ASP v1 no satisface esta especificación hasta demostrar, como mínimo, lo siguiente:

1. ASP-X recorre automáticamente todas las unidades seleccionadas y no requiere selección individual de archivos.
2. ASP-X procesa los archivos elegibles y omite los protegidos con un motivo identificable.
3. Las reglas de ASP-X permiten que el sistema operativo siga arrancando y funcionando durante y después de la operación, dentro de las plataformas declaradas compatibles.
4. ASP-X no procesa sectores, particiones ni dispositivos de bloques.
5. ASP-X no inicia el aseguramiento con licencia expirada o inválida.
6. ASP-R recorre automáticamente la unidad seleccionada y detecta archivos asegurados sin selección individual.
7. ASP-R confirma la condición de archivo asegurado mediante verificación criptográfica y no solo por nombre, extensión o metadatos nominales.
8. ASP-R recupera los archivos válidos con la clave correcta, incluso con licencia de ASP-X expirada o no disponible.
9. ASP-R no modifica candidatos corruptos, truncados, incompatibles o que no puedan autenticarse como si fueran recuperables.
10. ASP-R funciona sin conexión al registro privado de fabricación.
11. CLI y WebGUI, donde estén disponibles, producen resultados funcionales equivalentes.
12. Los fallos parciales, interrupciones y colisiones se reflejan correctamente y no provocan pérdida silenciosa de datos.
13. La recuperación exacta se demuestra mediante pruebas de contenido y metadatos definidos para la versión.
14. La pareja ASP-X/ASP-R de una versión solo procesa los formatos y archivos correspondientes a esa versión compatible.

Las pruebas iniciales deben ejecutarse en entornos controlados y desechables, conforme a security.md.

## 10. Decisiones técnicas pendientes

Esta especificación fija el comportamiento esperado, pero no determina todavía los mecanismos concretos. Antes de implementar v1 deberán definirse:

- Completar y validar los perfiles de plataforma definidos en classification-policy.md, incluyendo rutas, procesos, servicios y archivos esenciales protegidos.
- Mecanismo verificable para identificar la unidad principal y las unidades secundarias de datos en cada sistema operativo, así como las unidades admitidas por --all-units.
- Tratamiento de archivos abiertos, bloqueados, dispersos, grandes, de sistema, ocultos, temporales y con atributos especiales.
- Formato y ubicación de metadatos de versión e identificación de copia en los archivos.
- Mecanismo de identificación de candidatos y compatibilidad entre versiones.
- Custodia, entrada, respaldo y validación de claves.
- Política de colisiones y tratamiento de archivos de destino.
- Semántica de cancelación e interrupción durante cada fase.
- Momento y política de validación de licencia durante una ejecución prolongada de ASP-X.
- Contrato de progreso, informes, registros y estados de ejecución.
- Comportamiento de WebGUI ante desconexión, cierre de sesión o pérdida del proceso de recuperación.

Ninguna decisión técnica pendiente debe interpretarse como autorización para debilitar los requisitos de continuidad del sistema operativo, recuperación independiente de licencia o conservación de datos.

## 10. Perfiles y desviaciones del entorno

La selección del perfil, el baseline técnico, la detección de drift y los estados de revalidación son requisitos transversales. ASP-X debe pausar los ámbitos afectados ante evidencia obsoleta, contradicción o entorno no soportado. ASP-R no depende del perfil actual para la compatibilidad criptográfica histórica, pero mantiene los límites de recorrido y seguridad del entorno. Véase [Ciclo de vida de perfiles y control de desviaciones](profile-lifecycle-and-drift.md).

## 11. Compatibilidad y recuperación histórica

Cada pareja distribuible debe compartir versión ASP y `copy_id`. ASP-X solo opera con las dependencias y perfiles aprobados para su versión. ASP-R debe reconocer y verificar formatos declarados y recuperar con la pareja histórica exacta, sin requerir licencia vigente de ASP-X ni el registro privado del fabricante. Las reglas detalladas están en [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).


## Estado de implementación de las aplicaciones

La implementación MVP actual proporciona ASP-X para generación protegida de claves, inventario de solo lectura y aseguramiento criptográfico real de archivos mediante fscryptography. ASP-X admite un directorio explícito o selección best-effort de unidades montadas; la unidad principal se incluye por defecto y las secundarias se añaden con `--all-units`. La previsualización es predeterminada y `--yes` aplica el cifrado. El informe refleja archivos procesados, candidatos, asegurados, omitidos, errores y límites.

ASP-R proporciona recuperación autenticada de archivos mediante CLI y WebGUI local, con descubrimiento y selección multiunidad explícita. ASP-R verifica los streams criptográficamente y solo modifica archivos tras confirmación explícita. No sigue enlaces, no atraviesa límites de montaje no seleccionados y no sobrescribe destinos existentes. La recuperación no depende de licencia ASP-X ni del registro privado del fabricante. La transmisión de progreso en vivo y la cancelación de WebGUI siguen pendientes. Estas capacidades conforman el MVP implementado, pero no implican el cumplimiento automático de todos los criterios de aceptación del producto ASP v1.


## Estado de implementación — ASP-R WebGUI

La implementación inicial de ASP-R incorpora una WebGUI de recuperación local mediante `python -m rware.asp.aspr --web` o el ejecutable ASP-R con `--web`. Requiere instalar las dependencias opcionales `rware[web]` durante el uso desde Python; el proceso de fabricación de ASP-R debe incluir Starlette y Uvicorn para empaquetar la interfaz.

La interfaz:
- Enlaza exclusivamente el servidor HTTP a `127.0.0.1`; no ofrece parámetro para escuchar en interfaces LAN.
- Rechaza solicitudes POST que no presenten host loopback, origen same-origin y token CSRF impredecible generado al iniciar el proceso.
- Descubre y muestra los volúmenes nativos detectados, manteniendo su rol `UNKNOWN`.
- Permite introducir una o varias parejas explícitas `VOLUME_ID|ACCESS_POINT` y vuelve a validar cada selección antes del escaneo.
- Ofrece previsualización criptográfica sin modificar archivos.
- Exige confirmación explícita para ejecutar la recuperación.
- Reutiliza `recover_directory()` o `recover_selected_volumes()`, los mismos motores de verificación y transformación que la CLI.
- Presenta contadores por volumen y totales globales, junto con el registro de progreso por archivo al finalizar la solicitud; todavía no transmite eventos en vivo ni permite cancelar una ejecución.
- No expone endpoints para leer archivos arbitrarios ni permite seleccionar archivos individualmente.

**Estado de descubrimiento de almacenamiento:** ASP-R incorpora `--list-volumes`, una operación de solo lectura que enumera los volúmenes detectados, sus puntos de acceso, sistema de archivos, estado de inspección y limitaciones. El resultado es JSON para permitir selección explícita y automatización. La enumeración conserva el rol `UNKNOWN`: descubrir un volumen no demuestra que sea seguro modificarlo. El usuario puede seleccionar un volumen y uno de sus puntos de acceso mediante `--recover-volume VOLUME_ID --access-point PATH`, o indicar directamente un directorio con `--recover-root`. La selección por volumen valida que el punto de acceso pertenezca al volumen descubierto, rechaza pseudo-filesystems y vuelve a comprobar que la ruta sea un directorio real y no un enlace/reparse point. La CLI admite selecciones repetidas mediante parejas ordenadas `--recover-volume VOLUME_ID --access-point PATH`. Cada pareja se vuelve a validar contra el inventario actual antes de iniciar el escaneo. ASP-R procesa en una sola ejecución los puntos de acceso explícitamente seleccionados, deduplica entradas que ya fueron alcanzadas desde una raíz seleccionada anteriormente y genera un resumen por volumen más totales globales. Cada recorrido conserva el límite de montaje: no atraviesa montajes anidados que no se hayan seleccionado expresamente. La previsualización sigue siendo el comportamiento predeterminado y `--yes` es obligatorio para modificar archivos. La WebGUI permite ahora descubrir volúmenes y previsualizar o ejecutar recuperaciones multiunidad seleccionadas explícitamente. El progreso por archivo se recoge durante la ejecución y se presenta al finalizar la solicitud; la transmisión en vivo y la cancelación siguen pendientes. La CLI admite `--progress` para emitir en stderr el avance de verificación y recuperación por archivo, con contadores de elementos procesados y total de la fase; el modo es opcional y no altera el resultado ni el comportamiento de seguridad. Los callbacks de progreso están disponibles también en los motores de recuperación para su integración posterior en interfaces. La CLI admite `--report-file JSON_FILE` en operaciones de recuperación para crear un informe JSON persistente con versión de esquema, estado de completitud, totales, resumen por volumen, candidatos, archivos recuperados y errores. El informe se crea de forma exclusiva con permisos privados en POSIX; si el destino ya existe, la ejecución no lo sobrescribe y devuelve un error. El informe representa el resultado de la ejecución y no contiene claves criptográficas. La WebGUI permite ahora descubrir volúmenes y previsualizar o ejecutar recuperaciones multiunidad seleccionadas explícitamente. El progreso por archivo se recoge durante la ejecución y se presenta al finalizar la solicitud; la transmisión en vivo y la cancelación siguen pendientes. La WebGUI local no convierte todavía ASP-R en la aplicación completa definida por ASP-R-001 a ASP-R-016.


## Política MVP de selección y alcance de ASP-X

La selección de unidades queda fijada así:

1. La unidad principal se incluye por defecto.
2. `--skip-principal` excluye la unidad principal.
3. `--all-units` incorpora también las demás unidades/sistemas de archivos montados detectados.
4. Las unidades secundarias no se incluyen si no se especifica `--all-units`.
5. Una clasificación UNKNOWN, una evaluación parcial o la falta de un recibo de completitud no impiden por sí solas iniciar el aseguramiento.

El descubrimiento y procesamiento son best-effort, no una garantía de cobertura exhaustiva. El informe debe reflejar archivos procesados, ya asegurados, omitidos, fallidos y límites de recorrido. La previsualización es el comportamiento predeterminado y `--yes` confirma la ejecución modificadora.

La inclusión predeterminada de la unidad principal es una decisión explícita de producto, no una afirmación de seguridad operacional: cifrar archivos del sistema, archivos activos o componentes de arranque puede impedir el funcionamiento del equipo hasta que sean recuperados. El usuario debe conservar la clave de recuperación.
