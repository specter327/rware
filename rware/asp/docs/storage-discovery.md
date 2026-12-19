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

## 4. Arquitectura de descubrimiento

El descubrimiento se compone de cuatro responsabilidades:

1. **Adaptador psutil:** consulta las interfaces públicas de psutil y normaliza sus resultados. No clasifica unidades.
2. **StorageProvider:** enriquece el inventario con identidad y topología nativas, identifica la instalación activa y valida volúmenes candidatos a secundarios.
3. **SystemDependencyProvider:** aporta evidencia sobre componentes de arranque, autenticación, servicios y entorno de usuarios.
4. **Orquestador agnóstico:** combina los resultados, detecta contradicciones y produce un inventario normalizado.

Las firmas, modelos, capacidades, errores y reglas de selección de proveedores se definen en [provider-contracts.md](provider-contracts.md). Este documento conserva las reglas específicas del descubrimiento y clasificación de almacenamiento.

## 5. Uso normativo de psutil

La implementación utilizará las interfaces públicas de psutil como fuente común inicial:

- `psutil.disk_partitions(all=True)` para obtener el inventario de particiones y montajes reportados por la plataforma.
- `psutil.disk_usage(mountpoint)` para consultar capacidad, uso y espacio libre cuando el punto de montaje sea accesible y la operación esté soportada.
- Otras interfaces públicas de psutil únicamente cuando aporten información necesaria al contrato.

El adaptador debe tolerar diferencias entre plataformas, permisos insuficientes, puntos de montaje inaccesibles, errores transitorios y campos no disponibles. No debe asumir que todos los volúmenes o sistemas de archivos aparecen en todas las plataformas.

psutil proporciona un inventario común, pero no garantiza identificar todos los dispositivos físicos ni determinar la función de cada volumen. No se dependerá de atributos privados ni de estructuras internas de psutil.

La versión mínima y el rango de versiones admitidas de psutil deberán fijarse y validarse en la matriz de compatibilidad.

## 6. Modelo normalizado de unidad

Cada unidad descubierta deberá representarse mediante un modelo agnóstico que incluya, cuando esté disponible:

- Identificador estable dentro del ámbito de la ejecución.
- Identificador de dispositivo o volumen reportado por el sistema.
- Punto(s) de montaje o acceso.
- Sistema de archivos.
- Opciones y características de montaje relevantes.
- Capacidad y espacio disponible, si pueden obtenerse.
- Tipo funcional: PRINCIPAL, SECUNDARIA o UNKNOWN.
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

El descubrimiento no debe abrir ni modificar dispositivos de bloques. El procesamiento posterior recibe rutas e identidades de archivos a través de las abstracciones permitidas y delega el contenido criptográfico a fscryptography.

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
- Estrategias nativas de identificación de la instalación y entorno de usuarios en Windows y GNU/Linux.
- Identificadores estables y resolución de volúmenes.
- Tratamiento de volúmenes cifrados, desconectados o no montados.
- Semántica de clasificación cuando el sistema operativo distribuye sus dependencias entre varios volúmenes.
- Matriz de versiones y configuraciones soportadas.
- Correspondencia exacta entre las capacidades del contrato y las operaciones requeridas por cada perfil.
