# ASP — Descubrimiento de unidades de almacenamiento

## 1. Propósito

Este documento define el descubrimiento de unidades de almacenamiento que ASP-X y ASP-R utilizarán como ámbitos de exploración de archivos. El descubrimiento identifica volúmenes y puntos de acceso; no autoriza operaciones sobre discos, sectores, particiones ni dispositivos de bloques.

La biblioteca **psutil** será el mecanismo común inicial para descubrir particiones montadas y uso de almacenamiento. Su interacción estará encapsulada detrás de un adaptador y de los contratos de proveedor definidos en [provider-contracts.md](provider-contracts.md).

## 2. Principios

- El descubrimiento debe ser multiplataforma y utilizar psutil como fuente común de información sobre particiones montadas y uso de almacenamiento.
- La información obtenida mediante psutil es evidencia de descubrimiento, no una clasificación semántica automática de unidad principal o secundaria.
- La identificación de unidad principal/secundaria debe combinar la información de psutil con el perfil específico del sistema operativo, la identidad del sistema instalado, los puntos de montaje, la configuración y las dependencias detectadas.
- Una ruta, letra, etiqueta, tipo de sistema de archivos o punto de montaje aislado no basta para clasificar una unidad.
- El núcleo de ASP no debe depender directamente de APIs específicas de Windows o GNU/Linux ni de tipos internos de psutil.
- Los proveedores específicos de plataforma deben implementar los contratos comunes y traducir las particularidades del sistema operativo a modelos agnósticos.
- Si la identificación es incompleta, contradictoria o no verificable, la unidad no debe tratarse como secundaria de datos. Se aplicará una resolución conservadora y se registrará el motivo.
- La unidad es un ámbito de descubrimiento. Las operaciones criptográficas siempre se realizan sobre archivos mediante fscryptography.
- La clasificación funcional no se deduce de la topología física. Un volumen puede ser independiente a nivel de montaje y seguir formando parte del entorno principal.
- La ausencia de una dependencia detectada no demuestra por sí sola que un volumen contenga exclusivamente datos.

## 3. Conceptos y granularidad

ASP debe distinguir los siguientes conceptos:

- **Dispositivo físico:** hardware de almacenamiento. No es un objetivo de operación de ASP.
- **Partición o dispositivo lógico:** división o unidad presentada por el sistema operativo. Su identificación puede ser incompleta o variar según la plataforma.
- **Volumen:** sistema de archivos o unidad lógica que ofrece un espacio de nombres de archivos.
- **Punto de montaje/acceso:** ruta mediante la cual un volumen queda disponible.
- **Ámbito funcional:** conjunto de volúmenes que participan en una función común, como el sistema operativo y el entorno de usuarios.
- **Unidad principal:** ámbito funcional que contiene el sistema operativo y el entorno de usuarios.
- **Unidad secundaria:** volumen o ámbito que contiene exclusivamente datos y no aloja dependencias del sistema operativo ni del entorno de usuarios.

La unidad principal puede comprender varios volúmenes. Por tanto, no debe suponerse que existe una correspondencia uno-a-uno entre instalación del sistema operativo, volumen raíz y unidad principal.

El modelo debe conservar la diferencia entre identidad de volumen y punto de montaje. Varios puntos de acceso pueden referirse al mismo volumen; un punto de montaje también puede ocultar otro montaje subyacente. Estas relaciones deben representarse y no resolverse mediante deduplicación basada únicamente en cadenas de rutas.

## 4. Biblioteca de descubrimiento

ASP utilizará psutil para obtener información disponible sobre particiones y montajes, incluyendo, según la plataforma:

- Dispositivo o identificador reportado.
- Punto de montaje.
- Tipo de sistema de archivos.
- Opciones de montaje.
- Información de uso del volumen cuando esté disponible.

La implementación debe contemplar las diferencias de disponibilidad, permisos, nomenclatura y semántica entre sistemas operativos. No debe asumir que todos los campos existen, son equivalentes o tienen el mismo significado en Windows y GNU/Linux.

Los errores de acceso, entradas duplicadas, montajes inaccesibles, dispositivos desconectados y resultados parciales deben representarse explícitamente. No se debe convertir silenciosamente una consulta incompleta en una lista de unidades completa.

psutil no determina por sí sola:

- cuál es la instalación activa del sistema operativo;
- qué volúmenes contienen componentes de arranque;
- qué montajes forman parte del entorno de usuarios;
- si un volumen contiene exclusivamente datos;
- si una unidad secundaria alberga dependencias esenciales;
- si dos puntos de montaje representan el mismo volumen subyacente.

Estas decisiones corresponden a los proveedores de plataforma y a las políticas de clasificación.

## 5. Arquitectura de descubrimiento

El descubrimiento se compone de cuatro responsabilidades:

1. **Adaptador psutil:** consulta las interfaces públicas de psutil y normaliza sus resultados. No clasifica unidades.
2. **StorageProvider:** enriquece el inventario con identidad y topología nativas, identifica la instalación activa y valida volúmenes candidatos a secundarios.
3. **SystemDependencyProvider:** aporta evidencia sobre componentes de arranque, autenticación, servicios y entorno de usuarios.
4. **Orquestador agnóstico:** combina los resultados, detecta contradicciones y produce un inventario normalizado.

Las firmas, modelos, capacidades, errores y reglas de selección de proveedores se definen en [provider-contracts.md](provider-contracts.md). Este documento conserva las reglas específicas del descubrimiento y clasificación de almacenamiento.

## 6. Uso normativo de psutil

La implementación utilizará las interfaces públicas de psutil como fuente común inicial:

- `psutil.disk_partitions(all=True)` para obtener el inventario de particiones y montajes reportados por la plataforma.
- `psutil.disk_usage(mountpoint)` para consultar capacidad, uso y espacio libre cuando el punto de montaje sea accesible y la operación esté soportada.
- Otras interfaces públicas de psutil únicamente cuando aporten información necesaria al contrato.

El adaptador debe tolerar diferencias entre plataformas, permisos insuficientes, puntos de montaje inaccesibles, errores transitorios y campos no disponibles. No debe asumir que todos los volúmenes o sistemas de archivos aparecen en todas las plataformas.

psutil proporciona un inventario común, pero no garantiza identificar todos los dispositivos físicos ni determinar la función de cada volumen. No se dependerá de atributos privados ni de estructuras internas de psutil.

La versión mínima y el rango de versiones admitidas de psutil deberán fijarse y validarse en la matriz de compatibilidad.

## 7. Modelo normalizado de unidad

Cada unidad descubierta deberá representarse mediante un modelo agnóstico que incluya, cuando esté disponible:

- Identificador estable dentro del ámbito de la ejecución.
- Identificador de dispositivo o volumen reportado por el sistema.
- Identificadores nativos adicionales, sin exponerlos como dependencia del núcleo.
- Punto(s) de montaje o acceso.
- Relaciones de alias, anidamiento y superposición con otros montajes.
- Sistema de archivos.
- Opciones y características de montaje relevantes.
- Capacidad y espacio disponible, si pueden obtenerse.
- Tipo funcional: `PRIMARY`, `SECONDARY` o `UNKNOWN`.
- Estado de descubrimiento y accesibilidad.
- Estado de validación de identidad y topología.
- Evidencias utilizadas para clasificarla.
- Motivos de incertidumbre o contradicción.
- Identidad y versión del proveedor que produjo el resultado.

Los campos ausentes deben representarse como desconocidos, no sustituirse por valores inventados o inferidos sin evidencia.

El identificador interno de una unidad debe ser único dentro de la ejecución. Si el proveedor no puede obtener una identidad estable entre ejecuciones, debe indicarlo y no presentar el identificador temporal como identidad persistente.

## 8. Clasificación funcional

### 8.1 Unidad principal

La unidad principal contiene el sistema operativo y el entorno de usuarios. Puede estar compuesta funcionalmente por varios volúmenes. Por ello, el proveedor debe identificar las dependencias que participan en el arranque, autenticación, servicios y sesiones de usuario, aunque residan fuera del volumen que contiene la raíz o instalación principal.

La clasificación no debe reducirse a `C:\\` en Windows ni a `/` en GNU/Linux; son ejemplos convencionales.

### 8.2 Unidad secundaria

Una unidad secundaria contiene exclusivamente datos. Solo puede recibir esta clasificación cuando el proveedor haya comprobado, con el perfil de plataforma correspondiente, que no contiene ni aloja componentes del sistema operativo, componentes de arranque o partes funcionalmente necesarias del entorno de usuarios.

La clasificación secundaria requiere evidencia positiva suficiente sobre la identidad y función del volumen, junto con la evaluación de dependencias aplicable. No basta con que el proveedor no haya encontrado una dependencia en una inspección parcial.

La letra de unidad, etiqueta, sistema de archivos o ubicación bajo `/mnt/media` no son pruebas suficientes por sí solas.

### 8.3 Desconocida o contradictoria

Cuando falte evidencia suficiente, existan errores o haya contradicciones, el proveedor debe devolver una clasificación no concluyente. ASP no debe aplicar la política amplia de unidad secundaria por defecto.

Si una unidad solicitada como secundaria contiene dependencias del sistema operativo o del entorno de usuarios, se debe registrar la contradicción y aplicar protección conservadora a los recursos afectados. Si no es posible delimitar con seguridad los recursos afectados, el ámbito no puede recibir tratamiento de secundaria.

### 8.4 Precedencia de evidencias

La resolución debe aplicar la siguiente precedencia:

1. Una dependencia confirmada del sistema operativo, arranque o entorno de usuarios impide clasificar el volumen afectado como exclusivamente de datos.
2. Una contradicción entre la configuración declarada y la evidencia observada invalida la clasificación secundaria hasta resolverla.
3. La identidad no verificable, el inventario parcial o la falta de una capacidad obligatoria producen `UNKNOWN`.
4. Solo un resultado completo, coherente y respaldado por el perfil puede producir `SECONDARY`.
5. La clasificación `PRIMARY` puede abarcar varios volúmenes relacionados funcionalmente; no se limita al volumen que aloja la ruta principal del sistema.

No se debe utilizar una puntuación numérica agregada para convertir evidencias contradictorias en una clasificación secundaria. Una sola dependencia crítica confirmada prevalece sobre evidencias generales de que el volumen contiene datos.

## 9. Secuencia obligatoria de descubrimiento

El orquestador debe ejecutar el descubrimiento en fases ordenadas:

1. **Identificación de plataforma:** determinar sistema operativo, arquitectura y perfil aplicable.
2. **Inventario común:** consultar psutil y conservar todos los resultados, incluidos los parciales y errores.
3. **Normalización inicial:** crear registros de volúmenes y puntos de montaje sin asignar todavía una clasificación funcional definitiva.
4. **Enriquecimiento nativo:** consultar StorageProvider para resolver identidad, relaciones entre volúmenes y topología.
5. **Identificación del entorno principal:** localizar la instalación activa y los recursos que componen funcionalmente el entorno de usuarios.
6. **Evaluación de dependencias:** consultar SystemDependencyProvider para identificar dependencias de sistema, arranque, autenticación, servicios y usuarios.
7. **Evaluación de candidatos secundarios:** comprobar que cada candidato contiene exclusivamente datos conforme al perfil y que la evidencia requerida está completa.
8. **Resolución de contradicciones:** detectar diferencias entre configuración, psutil y proveedores nativos. No ocultar ni descartar evidencia discrepante.
9. **Clasificación final:** asignar `PRIMARY`, `SECONDARY` o `UNKNOWN` con evidencias y motivos.
10. **Selección del ámbito:** aplicar los parámetros de selección solo después de completar la clasificación.
11. **Revalidación:** confirmar identidad y topología antes de comenzar el recorrido y detener el ámbito afectado si ha cambiado.

Una fase fallida no debe considerarse completada por el mero hecho de que las fases posteriores puedan ejecutarse.

## 10. Selección de unidades

La selección de unidades debe resolverse después del descubrimiento y clasificación:

- `--all-units`: selecciona todas las unidades admitidas y aplica a cada una la política correspondiente a su clasificación. Las unidades desconocidas o con errores deben permanecer visibles en el inventario, pero no reciben automáticamente la política amplia de secundaria.
- `--only-principal-unit`: selecciona exclusivamente el ámbito funcional principal, incluyendo las dependencias distribuidas entre volúmenes que el proveedor identifique como parte de ese entorno.

No se define en esta versión un parámetro para seleccionar exclusivamente unidades secundarias.

Las unidades no admitidas, inaccesibles o no clasificables deben aparecer en el resultado de descubrimiento con su motivo; no deben desaparecer silenciosamente del inventario.

La selección no debe convertir una unidad `UNKNOWN` en `SECONDARY` por solicitud del usuario. Una configuración explícita puede restringir el ámbito, pero no invalidar evidencias de seguridad ni reemplazar la validación del proveedor.

## 11. Cambios de topología y revalidación

El inventario es una observación temporal, no una autorización permanente. Antes de iniciar el recorrido y durante las operaciones prolongadas, ASP debe detectar cambios relevantes, incluyendo:

- Desmontaje, montaje o sustitución de un volumen.
- Cambio de punto de montaje o de sus relaciones de anidamiento.
- Desconexión o reconexión de un dispositivo.
- Cambio de identidad o sistema de archivos.
- Cambio en la relación entre un volumen y el entorno principal.
- Aparición o desaparición de dependencias detectables.

Si cambia la topología, el ámbito afectado debe detenerse y volver a descubrirse. No se debe continuar usando rutas antiguas que ahora puedan apuntar a otro volumen o a un recurso distinto.

La revalidación debe comparar identidad y contexto, no solo comprobar que la ruta sigue existiendo.

## 12. Estados del descubrimiento

El resultado global y cada registro de unidad deben distinguir, como mínimo:

- `COMPLETE`: inventario y validaciones obligatorias completados para el ámbito declarado.
- `PARTIAL`: se obtuvo información, pero faltan entradas, campos o validaciones.
- `INACCESSIBLE`: el volumen o punto de acceso no pudo inspeccionarse.
- `DISCONNECTED`: el recurso desapareció o se desconectó durante el proceso.
- `UNSUPPORTED`: el perfil o proveedor no admite el volumen o una característica necesaria.
- `ERROR`: ocurrió un error que impide confiar en el resultado.

Un inventario `PARTIAL` nunca puede presentarse como exhaustivo. Una unidad cuyo descubrimiento o validación sea parcial no puede recibir clasificación `SECONDARY`.

Los estados de descubrimiento no sustituyen el tipo funcional. Por ejemplo, una unidad puede tener indicios de pertenecer al ámbito principal y, al mismo tiempo, estar parcialmente inaccesible; ambos hechos deben conservarse.

## 13. Límites y seguridad del recorrido

El inventario de unidades no autoriza a cruzar automáticamente montajes, enlaces, junctions, bind mounts ni límites equivalentes. El recorrido de archivos debe aplicar las reglas de clasificación y confinamiento definidas en `classification-policy.md` y en el perfil de plataforma.

El descubrimiento no debe abrir ni modificar dispositivos de bloques. El procesamiento posterior recibe rutas e identidades de archivos a través de las abstracciones permitidas y delega el contenido criptográfico a fscryptography.

La identificación de una unidad secundaria no elimina las salvaguardas sobre archivos activos, estabilidad, consistencia, tipos de entrada soportados, permisos, integridad ni límites de recorrido.

## 14. Pruebas

Las pruebas del descubrimiento deben cubrir, por plataforma:

- Enumeración de volúmenes montados y sistemas de archivos.
- Montajes múltiples, alias, anidados y superpuestos.
- Volúmenes extraíbles, desconectados e inaccesibles.
- Permisos insuficientes y resultados parciales de psutil.
- Unidad principal con dependencias distribuidas entre varios volúmenes.
- Unidad secundaria exclusivamente de datos con evidencia completa.
- Volumen secundario con dependencias inesperadas del sistema.
- Clasificación desconocida cuando no pueda demostrarse que un volumen contiene exclusivamente datos.
- Sistemas de archivos virtuales y temporales.
- Duplicados y diferencias entre identidad de volumen y puntos de montaje.
- Cambios de topología durante el descubrimiento y antes del recorrido.
- Proveedor ausente, incompatible o con capacidades parciales.
- Contradicciones entre psutil, configuración y proveedor nativo.
- Confirmación de que una clasificación desconocida nunca recibe la política amplia de secundaria.
- Consistencia entre el resultado del proveedor y la información de psutil.

Las pruebas iniciales se realizarán en VMs y volúmenes desechables. No se utilizarán discos físicos con datos reales como primer entorno de validación.

## 15. Decisiones técnicas pendientes

Antes de cerrar la implementación deben definirse:

- Versión mínima y política de actualización de psutil.
- Estrategias nativas de identificación de la instalación y entorno de usuarios en Windows y GNU/Linux.
- Identificadores estables y resolución de volúmenes y puntos de montaje.
- Tratamiento de volúmenes cifrados, desconectados o no montados.
- Semántica de clasificación cuando el sistema operativo distribuye sus dependencias entre varios volúmenes.
- Criterios verificables para demostrar que un volumen contiene exclusivamente datos.
- Matriz de versiones y configuraciones soportadas.
- Correspondencia exacta entre las capacidades del contrato y las operaciones requeridas por cada perfil.
- Mecanismos de detección de cambios de topología y frecuencia de revalidación.


## 10. Primera implementación de proveedores nativos

La implementación inicial ejecutable se describe en [native-storage-providers.md](native-storage-providers.md). Añade un contrato de descubrimiento separado del inventario de entradas:

- GNU/Linux: lectura y análisis de `/proc/self/mountinfo`, preservando mount ID, parent ID, major:minor, raíz, punto de montaje, opciones, filesystem y origen.
- Windows: enumeración de volúmenes GUID y puntos de acceso mediante APIs Win32 documentadas.
- Ambos proveedores devuelven observaciones y limitaciones; mantienen el rol funcional en `UNKNOWN` y no autorizan procesamiento.
- La cobertura parcial, errores de enumeración y relaciones no resueltas impiden avanzar a clasificación PRIMARY/SECONDARY.


## 11. Normalización en modelos del núcleo

La función `normalize_storage_snapshot` convierte las observaciones de proveedores nativos en `VolumeRecord` y `EvidenceRecord`. La conversión conserva identidad, puntos de acceso, filesystem y relaciones de montaje correlacionables. No asigna roles funcionales.

La evidencia de completitud se refiere exclusivamente a la enumeración de la fuente del proveedor; no demuestra que se hayan descubierto todos los dispositivos desconectados o sin montar, ni que se hayan resuelto todas las dependencias del sistema.

La topología permanece incompleta hasta que los perfiles nativos resuelvan los montajes superpuestos, bind mounts, subvolúmenes, namespaces y relaciones funcionales. Los registros normalizados conservan `UNKNOWN` y no autorizan operaciones.


## 12. Semántica de completitud de la normalización

El campo `source_enumeration_complete` indica exclusivamente si el proveedor pudo completar la consulta de su fuente declarada. No significa que se hayan detectado todos los dispositivos físicos, volúmenes desconectados, sistemas de archivos no montados o dependencias del sistema operativo.

La evidencia `STORAGE_SOURCE_ENUMERATION_COMPLETENESS_ASSESSED` tiene el mismo alcance limitado. No puede utilizarse como evidencia de que un volumen contiene exclusivamente datos ni como condición suficiente para asignar `SECONDARY`.
