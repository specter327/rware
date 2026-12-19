# ASP — Descubrimiento de unidades de almacenamiento

## 1. Propósito

Este documento define el descubrimiento de unidades de almacenamiento que ASP-X y ASP-R utilizarán como ámbitos de exploración de archivos. El descubrimiento identifica volúmenes y puntos de acceso; no autoriza operaciones sobre discos, sectores, particiones ni dispositivos de bloques.

La biblioteca **psutil** será el mecanismo de descubrimiento de unidades de almacenamiento. ASP deberá consumir su API pública y mantener el uso de psutil encapsulado detrás de un contrato de proveedor, sin propagar sus tipos internos al núcleo agnóstico de ASP.

## 2. Principios

- El descubrimiento debe ser multiplataforma y utilizar psutil como fuente común de información sobre particiones montadas y uso de almacenamiento.
- La información obtenida mediante psutil es evidencia de descubrimiento, no una clasificación semántica automática de unidad principal o secundaria.
- La identificación de unidad principal/secundaria debe combinar la información de psutil con el perfil específico del sistema operativo, la identidad del sistema instalado, los puntos de montaje, la configuración y las dependencias detectadas.
- Una ruta, letra, etiqueta, tipo de sistema de archivos o punto de montaje aislado no basta para clasificar una unidad.
- El núcleo de ASP no debe depender directamente de APIs específicas de Windows o GNU/Linux.
- Los proveedores específicos de plataforma deben implementar el mismo contrato y traducir las particularidades del sistema operativo a modelos agnósticos.
- Si la identificación es incompleta, contradictoria o no verificable, la unidad no debe tratarse como secundaria de datos. Se aplicará una resolución conservadora y se registrará el motivo.
- La unidad es un ámbito de descubrimiento. Las operaciones criptográficas siempre se realizan sobre archivos mediante fscryptography.

## 3. Biblioteca de descubrimiento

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
- si una unidad secundaria alberga dependencias esenciales.

Estas decisiones corresponden a los proveedores de plataforma y a las políticas de clasificación.

## 4. Arquitectura por capas

La solución debe separar los siguientes niveles:

### 4.1 Núcleo agnóstico

Contiene modelos, reglas y orquestación que no dependen de un sistema operativo concreto:

- Modelo normalizado de unidad.
- Identidad lógica y física disponible.
- Clasificación principal/secundaria/desconocida.
- Resolución de selección de unidades.
- Validación de límites y contradicciones.
- Contrato común de proveedor.
- Políticas de fallo seguro y trazabilidad.

El núcleo no debe importar módulos de Windows, Linux ni psutil directamente.

### 4.2 Adaptador común de psutil

Encapsula la interacción con psutil y transforma sus resultados a estructuras internas normalizadas. No debe decidir por sí mismo si una unidad es principal o secundaria.

### 4.3 Proveedores específicos del sistema operativo

Cada proveedor implementa el contrato común y aporta las capacidades específicas necesarias para:

- identificar el sistema operativo activo y su unidad principal;
- reconocer componentes de arranque y recuperación;
- identificar el entorno de usuarios, incluso si se distribuye entre varios volúmenes;
- validar unidades candidatas a secundarias;
- detectar dependencias del sistema operativo en volúmenes separados;
- reconocer montajes especiales, pseudo-filesystems y límites propios de la plataforma;
- resolver identificadores, rutas y atributos mediante mecanismos nativos cuando psutil no sea suficiente.

Se mantendrán implementaciones independientes para Windows y GNU/Linux. macOS no se considerará soportado hasta disponer de proveedor y pruebas específicos.

### 4.4 Orquestador de descubrimiento

Coordina el adaptador de psutil y el proveedor de plataforma. Combina sus resultados, detecta contradicciones y produce un inventario normalizado con clasificación, evidencia, estado y motivos.

## 5. Contrato de proveedor

El diseño deberá formalizar un contrato común, denominado conceptualmente `StorageProvider`. Como mínimo, el contrato debe permitir:

- identificar la plataforma y versión del proveedor;
- enumerar unidades/volúmenes detectables;
- normalizar los resultados de psutil;
- obtener detalles nativos adicionales de una unidad;
- identificar la unidad principal y sus dependencias;
- evaluar si una unidad candidata contiene exclusivamente datos;
- identificar límites de montaje y recursos especiales;
- devolver resultados con evidencia, nivel de certeza y motivos;
- comunicar capacidades no disponibles y errores sin ocultarlos.

Las operaciones específicas de cada plataforma no deben filtrarse al núcleo como ramas condicionales dispersas. Deben quedar confinadas a la implementación del proveedor.

El contrato deberá definir tipos de entrada y salida, errores, capacidades opcionales, versionado y reglas de compatibilidad antes de implementar los proveedores de producción.

## 6. Modelo normalizado de unidad

Cada unidad descubierta deberá representarse mediante un modelo agnóstico que incluya, cuando esté disponible:

- Identificador estable dentro del ámbito de la ejecución.
- Identificador de dispositivo o volumen reportado por el sistema.
- Punto(s) de montaje o acceso.
- Sistema de archivos.
- Opciones y características de montaje relevantes.
- Capacidad y espacio disponible, si pueden obtenerse.
- Tipo funcional: PRINCIPAL, SECUNDARIA, UNKNOWN.
- Estado de descubrimiento y accesibilidad.
- Evidencias utilizadas para clasificarla.
- Motivos de incertidumbre o contradicción.
- Identidad y versión del proveedor que produjo el resultado.

Los campos ausentes deben representarse como desconocidos, no sustituirse por valores inventados o inferidos sin evidencia.

## 7. Clasificación funcional

### 7.1 Unidad principal

La unidad principal contiene el sistema operativo y el entorno de usuarios. Puede estar compuesta funcionalmente por varios volúmenes. Por ello, el proveedor debe identificar las dependencias que participan en el arranque, autenticación, servicios y sesiones de usuario, aunque residan fuera del volumen que contiene la raíz o instalación principal.

La clasificación no debe reducirse a `C:\\` en Windows ni a `/` en GNU/Linux; son ejemplos convencionales.

### 7.2 Unidad secundaria

Una unidad secundaria contiene exclusivamente datos. Solo puede recibir esta clasificación cuando el proveedor haya comprobado que no contiene el sistema operativo, componentes de arranque ni partes funcionalmente necesarias del entorno de usuarios.

La letra de unidad, etiqueta, sistema de archivos o ubicación bajo `/mnt/media` no son pruebas suficientes por sí solas.

### 7.3 Desconocida o contradictoria

Cuando falte evidencia suficiente, existan errores o haya contradicciones, el proveedor debe devolver una clasificación no concluyente. ASP no debe aplicar la política amplia de unidad secundaria por defecto.

Si una unidad solicitada como secundaria contiene dependencias del sistema operativo o del entorno de usuarios, se debe registrar la contradicción y aplicar protección conservadora a los recursos afectados.

## 8. Selección de unidades

La selección de unidades debe resolverse después del descubrimiento y clasificación:

- `--all-units`: selecciona todas las unidades admitidas y aplica a cada una la política correspondiente a su clasificación.
- `--only-principal-unit`: selecciona exclusivamente el ámbito funcional principal, incluyendo las dependencias distribuidas entre volúmenes que el proveedor identifique como parte de ese entorno.

No se define en esta versión un parámetro para seleccionar exclusivamente unidades secundarias.

Las unidades no admitidas, inaccesibles o no clasificables deben aparecer en el resultado de descubrimiento con su motivo; no deben desaparecer silenciosamente del inventario.

## 9. Límites y seguridad del recorrido

El inventario de unidades no autoriza a cruzar automáticamente montajes, enlaces, junctions, bind mounts ni límites equivalentes. El recorrido de archivos debe aplicar las reglas de clasificación y confinamiento definidas en `classification-policy.md` y en el perfil de plataforma.

El descubrimiento no debe abrir ni modificar dispositivos de bloques. El procesamiento posterior recibe rutas/identificadores de archivos a través de las abstracciones permitidas y delega el contenido criptográfico a fscryptography.

## 10. Pruebas

Las pruebas del descubrimiento deben cubrir, por plataforma:

- Enumeración de volúmenes montados y sistemas de archivos.
- Montajes múltiples y anidados.
- Volúmenes extraíbles, desconectados e inaccesibles.
- Permisos insuficientes y resultados parciales de psutil.
- Unidad principal con dependencias distribuidas.
- Unidad secundaria exclusivamente de datos.
- Volumen secundario con dependencias inesperadas del sistema.
- Sistemas de archivos virtuales y temporales.
- Duplicados, cambios durante el descubrimiento y desconexión.
- Proveedor ausente, incompatible o con capacidades parciales.
- Consistencia entre el resultado del proveedor y la información de psutil.

Las pruebas iniciales se realizarán en VMs y volúmenes desechables. No se utilizarán discos físicos con datos reales como primer entorno de validación.

## 11. Decisiones técnicas pendientes

Antes de cerrar la implementación deben definirse:

- Versión mínima y política de actualización de psutil.
- Modelo exacto de datos normalizados.
- Firma formal del contrato StorageProvider.
- Estrategias nativas de identificación de la instalación y entorno de usuarios en Windows y GNU/Linux.
- Identificadores estables y resolución de volúmenes.
- Tratamiento de volúmenes cifrados, desconectados o no montados.
- Semántica de clasificación cuando el sistema operativo distribuye sus dependencias entre varios volúmenes.
- Matriz de versiones y configuraciones soportadas.


## 12. Uso normativo de psutil

La implementación utilizará las interfaces públicas de psutil como fuente común inicial:

- `psutil.disk_partitions(all=True)` para obtener el inventario de particiones y montajes reportados por la plataforma.
- `psutil.disk_usage(mountpoint)` para consultar capacidad, uso y espacio libre cuando el punto de montaje sea accesible y la operación esté soportada.
- Otras interfaces públicas de psutil únicamente cuando aporten información necesaria al contrato.

El adaptador debe tolerar diferencias entre plataformas, permisos insuficientes, puntos de montaje inaccesibles, errores transitorios y campos no disponibles. No debe asumir que todos los volúmenes o sistemas de archivos aparecen en todas las plataformas.

psutil proporciona un inventario común, pero no garantiza identificar todos los dispositivos físicos ni determinar la función de cada volumen. La identificación de la instalación del sistema operativo, volúmenes de arranque, perfiles de usuario, dependencias distribuidas y relaciones entre volúmenes corresponde al proveedor de plataforma. No se dependerá de atributos privados ni de estructuras internas de psutil.

La versión mínima y el rango de versiones admitidas de psutil deberán fijarse y validarse en la matriz de compatibilidad.

## 13. Contrato formal y resultados del proveedor

El contrato de proveedor deberá especificar, como mínimo:

- Identidad de plataforma, versión del proveedor y versión del contrato.
- Operaciones de enumeración, enriquecimiento, clasificación y revalidación.
- Modelo normalizado de entrada y salida.
- Evidencias utilizadas para clasificar unidades.
- Capacidades obligatorias y opcionales.
- Errores normalizados y condiciones de resultado parcial.
- Comportamiento ante proveedor ausente o incompatible.

El núcleo consumirá exclusivamente el contrato. No importará implementaciones concretas ni contendrá condicionales dispersos por plataforma. Las implementaciones Windows y GNU/Linux serán independientes y deberán superar sus propias pruebas.

La ausencia de un proveedor o de una capacidad obligatoria debe producir un error controlado o una clasificación conservadora. Nunca debe habilitar la política amplia de unidad secundaria mediante fallback implícito.

## 14. Revalidación de identidad y topología

La identidad de una unidad no puede depender únicamente de una ruta de montaje. Si una unidad se desmonta, remonta, cambia de identidad, cambia de sistema de archivos o presenta un punto de montaje distinto durante la ejecución, ASP debe detener el procesamiento de esa unidad y revalidar el ámbito.

No se debe continuar usando una ruta que ahora pueda referirse a otro volumen. Si no puede confirmarse la continuidad de identidad, la unidad pasa a estado UNKNOWN o ERROR y no se inician nuevas transformaciones sobre ella.

## 15. Pruebas adicionales

Además de las pruebas ya enumeradas, deben verificarse:

- Inventario obtenido mediante `disk_partitions(all=True)`.
- Consulta de uso mediante `disk_usage()` cuando sea aplicable.
- Campos ausentes, excepciones y resultados parciales del adaptador psutil.
- Compatibilidad con la versión mínima y versiones admitidas de psutil.
- Cambios de topología entre descubrimiento y procesamiento.
- Proveedor ausente, incompatible o sin una capacidad obligatoria.
- Consistencia entre inventario psutil y evidencia nativa de plataforma.
