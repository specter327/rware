# ASP-X — Política de clasificación y protección de archivos

## 1. Propósito

Este documento define la política que ASP-X debe aplicar al clasificar los archivos descubiertos en las unidades seleccionadas y decidir cuáles puede asegurar.

ASP-X tiene como objetivo asegurar **todos los archivos elegibles** dentro del ámbito seleccionado. La clasificación no debe utilizarse para reducir arbitrariamente la cobertura ni para limitarla a determinadas extensiones, carpetas de usuario o formatos. Su función es identificar y proteger los archivos cuya transformación pueda comprometer el arranque, la estabilidad, la seguridad o la funcionalidad esencial del sistema operativo.

La política es obligatoria antes de cualquier transformación. No basta con que un archivo sea técnicamente legible o pueda procesarse mediante fscryptography: también debe ser seguro sustituir su contenido por contenido cifrado en el contexto del sistema en ejecución.

## 2. Principios obligatorios

- **POL-001 — Cobertura amplia:** ASP-X debe examinar todos los archivos regulares alcanzables dentro de las unidades seleccionadas y de los límites de recorrido autorizados.
- **POL-002 — Sin lista blanca por extensión:** la extensión, MIME type, nombre o formato aparente no deben ser el criterio primario de elegibilidad. Si el archivo puede procesarse como flujo de bytes, su formato no constituye por sí solo motivo de exclusión.
- **POL-003 — Protección por función:** la decisión debe basarse en la función, ubicación, propietario, atributos, estado de uso y dependencias operacionales del archivo.
- **POL-004 — Continuidad del sistema:** ningún archivo debe transformarse cuando exista una posibilidad razonable y no resuelta de que el sistema operativo pierda capacidad de arrancar, iniciar sesión, mantener servicios esenciales, administrar almacenamiento o recuperarse.
- **POL-005 — Fallo seguro:** cuando ASP-X no pueda determinar de forma fiable la clasificación o las dependencias de un archivo, debe protegerlo u omitirlo y registrar el motivo.
- **POL-006 — Sin falsa seguridad:** ASP-X no debe afirmar que el sistema permanecerá funcional si la plataforma, versión o configuración no ha superado la matriz de pruebas correspondiente.
- **POL-007 — Independencia del ámbito:** seleccionar la unidad principal o todas las unidades no elimina la clasificación. Cada archivo debe evaluarse individualmente.
- **POL-008 — Sin operaciones de bajo nivel:** la clasificación y el procesamiento se realizan mediante el sistema de archivos y sobre archivos; nunca mediante sectores, particiones o dispositivos de bloques.
- **POL-009 — No seguir enlaces de forma implícita:** los enlaces simbólicos y puntos de reanálisis deben tratarse según una política explícita que impida escapar del ámbito seleccionado o recorrer un destino inesperado.
- **POL-010 — Trazabilidad:** cada archivo omitido o protegido debe tener una categoría y un motivo registrados, sin almacenar su contenido ni secretos.

## 3. Resultado de clasificación

Cada entrada descubierta debe recibir exactamente uno de estos resultados principales:

| Resultado | Significado | Acción |
| --- | --- | --- |
| ELIGIBLE | Archivo regular, estable y sin dependencia protegida conocida | Puede pasar a validación previa y aseguramiento |
| PROTECTED | Archivo necesario para el sistema operativo o una función esencial | No transformar |
| ACTIVE | Archivo abierto, bloqueado, en uso o susceptible de cambios durante la operación | Omitir en esta ejecución |
| UNSUPPORTED | Tipo de entrada o característica no admitida por el motor de archivos | No transformar |
| UNKNOWN | No hay información suficiente para tomar una decisión segura | No transformar |
| ERROR | No fue posible inspeccionar o clasificar correctamente | No transformar y reportar error |

La clasificación debe registrar además uno o varios motivos normalizados, por ejemplo: OS_BOOT_DEPENDENCY, OS_LOGON_DEPENDENCY, SYSTEM_SERVICE_DEPENDENCY, ACTIVE_FILE, VIRTUAL_FILESYSTEM, SYMLINK, MOUNT_BOUNDARY, PERMISSION_DENIED, METADATA_UNAVAILABLE, UNSTABLE_FILE o UNSUPPORTED_ENTRY.

PROTECTED, ACTIVE, UNSUPPORTED y UNKNOWN no son fallos criptográficos: son resultados de clasificación. ERROR indica que la inspección no pudo completarse y debe contribuir al resultado parcial o fallido de la ejecución.

## 4. Orden de evaluación

ASP-X debe aplicar las comprobaciones en el siguiente orden lógico:

1. **Ámbito:** confirmar que la entrada pertenece a una unidad seleccionada y que el recorrido no cruza límites no autorizados.
2. **Tipo de entrada:** aceptar para evaluación de contenido únicamente archivos regulares. Directorios se recorren; no se cifran como objetos. Dispositivos, sockets, FIFO, entradas virtuales y otros tipos especiales no se transforman.
3. **Enlaces y redirecciones:** no seguir enlaces simbólicos, junctions, reparse points ni equivalentes de forma implícita. Resolverlos solo mediante una política específica que garantice confinamiento y no duplicación.
4. **Sistema de archivos:** identificar montajes, sistemas virtuales, volúmenes temporales o no persistentes y límites de montaje. No atravesar un montaje no incluido explícitamente.
5. **Dependencia del sistema:** determinar si el archivo participa en arranque, inicio de sesión, servicios, controladores, bibliotecas, configuración esencial, administración de almacenamiento, actualizaciones, recuperación o seguridad del sistema.
6. **Estado dinámico:** comprobar si el archivo está abierto, bloqueado, mapeado, siendo escrito o sujeto a cambios concurrentes. Si no puede garantizarse estabilidad, clasificar ACTIVE o UNKNOWN.
7. **Metadatos y permisos:** comprobar que se dispone de la información necesaria y de permisos suficientes para clasificar y procesar sin cambiar de forma insegura propietario, ACL, permisos o atributos.
8. **Estado criptográfico:** determinar si ya está asegurado mediante los mecanismos de verificación compatibles. Un sufijo o nombre no es evidencia suficiente.
9. **Elegibilidad final:** asignar ELIGIBLE solo si todas las comprobaciones obligatorias han concluido satisfactoriamente.

La ausencia de evidencia de que un archivo sea crítico no basta, por sí sola, para declararlo elegible. La política debe disponer de una base de clasificación validada para la plataforma concreta.

## 5. Categorías que deben protegerse

Como mínimo, ASP-X debe identificar y proteger los siguientes grupos cuando su transformación pueda afectar al sistema o a su capacidad de recuperación:

### 5.1 Arranque y recuperación

- Archivos, bases de datos y estructuras de configuración requeridos por el gestor de arranque.
- Componentes de arranque del sistema operativo y archivos requeridos para cargar el kernel.
- Entornos de recuperación, reparación, restauración o restablecimiento.
- Metadatos y archivos necesarios para desbloquear, montar o recuperar volúmenes.
- Componentes necesarios para iniciar el sistema en modo seguro o equivalente.

### 5.2 Núcleo, controladores y bibliotecas

- Kernel, módulos, controladores y componentes cargados durante el arranque.
- Bibliotecas y ejecutables esenciales del sistema.
- Archivos compartidos o mapeados por procesos y servicios esenciales.
- Componentes requeridos para administrar memoria, procesos, dispositivos, almacenamiento y sistemas de archivos.

### 5.3 Inicio de sesión e identidad

- Bases de datos de cuentas, credenciales y autenticación del sistema.
- Perfiles o almacenes que el sistema necesita para iniciar sesión y establecer una sesión funcional.
- Configuración de políticas, permisos, ACL y relaciones de identidad.
- Secretos, certificados y almacenes de claves utilizados por servicios esenciales.

### 5.4 Servicios y configuración del sistema

- Configuración que necesitan servicios esenciales para iniciar o mantenerse operativos.
- Bases de datos de servicios, tareas programadas, políticas y configuración central.
- Archivos de registro o estado cuando el sistema o un servicio los mantiene abiertos o los necesita para operar.
- Bases de datos de paquetes, componentes instalados y estado de actualizaciones.
- Configuración de red, almacenamiento, seguridad, auditoría y administración remota cuando sea necesaria para la continuidad operacional.

### 5.5 Archivos de estado dinámico y virtual

- Archivos de paginación, intercambio, hibernación, volcados y memoria virtual.
- Archivos de bloqueo, sockets, pipes, dispositivos y objetos que no sean archivos regulares persistentes.
- Contenido de sistemas de archivos virtuales o pseudo-filesystems.
- Archivos temporales de instalación, actualización, reparación o recuperación mientras estén en uso.
- Archivos abiertos, bloqueados, mapeados o modificados concurrentemente cuando no se pueda garantizar una transformación coherente.

La pertenencia a una categoría no obliga a excluir para siempre todos los archivos de esa categoría. Obliga a protegerlos cuando exista dependencia operacional. Solo una regla específica, validada y probada para la plataforma puede autorizar una excepción.

## 6. Archivos de usuario y datos de aplicaciones

ASP-X no debe equiparar automáticamente «ubicado en el perfil del usuario» con «seguro para transformar». Los perfiles pueden contener tanto documentos del usuario como bases de datos, credenciales, configuración de sesión, almacenes de claves y archivos que aplicaciones o servicios mantienen abiertos.

- Los documentos, medios, archivos de proyecto, archivos comprimidos, copias de seguridad y demás datos de usuario son elegibles por defecto solo cuando no exista una dependencia operacional activa o una condición de inestabilidad.
- Los archivos de configuración del perfil necesarios para iniciar sesión o mantener la sesión deben protegerse cuando su transformación pueda impedir esas funciones.
- Las bases de datos de aplicaciones, buzones, almacenes de correo, perfiles de navegador, máquinas virtuales, contenedores y archivos de aplicaciones deben evaluarse por estado de uso y dependencias; no deben excluirse ni cifrarse indiscriminadamente por su extensión.
- Los archivos abiertos o bloqueados deben omitirse durante esa ejecución si no existe un mecanismo seguro, validado y soportado para obtener una vista consistente.
- Los archivos de datos que una aplicación necesita continuamente pueden ser elegibles únicamente si la plataforma y el diseño garantizan que la aplicación no los necesitará en su forma original mientras permanezcan asegurados. En caso contrario, deben protegerse u omitirse.

ASP-X no debe prometer que todas las aplicaciones del usuario seguirán funcionando después de asegurar sus datos. La garantía funcional de v1 se refiere a la continuidad del sistema operativo y de los componentes expresamente declarados esenciales en la matriz de compatibilidad. Las dependencias de aplicaciones de usuario deben identificarse, documentarse y protegerse cuando estén dentro de esa garantía.

## 7. Perfiles de plataforma

Las reglas generales de este documento no sustituyen una política específica por sistema operativo. Cada plataforma y versión declarada compatible debe tener un perfil versionado, revisado y probado.

Cada perfil debe definir, como mínimo:

- Versiones y ediciones del sistema operativo cubiertas.
- Tipos de volumen y sistemas de archivos admitidos.
- Directorios, archivos y bases de datos críticos que deben protegerse.
- Servicios, procesos y componentes cuyo uso de archivos debe detectarse.
- Archivos del perfil de usuario necesarios para autenticación e inicio de sesión.
- Tratamiento de archivos abiertos, bloqueados, mapeados y modificados concurrentemente.
- Enlaces, junctions, reparse points, puntos de montaje y límites de recorrido.
- Metadatos, ACL, permisos, atributos y flujos alternativos que deban preservarse.
- Reglas para archivos de paginación, intercambio, hibernación, temporales y recuperación.
- Criterios de clasificación desconocida y comportamiento ante fallos.
- Pruebas de arranque, inicio de sesión, servicios, actualizaciones y recuperación posteriores al aseguramiento.

### 7.1 Windows

El perfil Windows debe evaluar, como mínimo, dependencias de:

- Windows Boot Manager, BCD, partición del sistema y archivos requeridos para iniciar Windows.
- Directorios y componentes del sistema operativo, controladores, almacenes de componentes y bibliotecas.
- Registro de Windows y archivos de hive asociados.
- SAM, SECURITY y otros almacenes necesarios para identidad y autenticación.
- Perfiles de usuario y archivos de estado de sesión.
- Pagefile, hibernación, volcados, puntos de restauración y mecanismos de recuperación.
- Servicios, tareas, bases de datos y archivos de configuración esenciales.
- Archivos bloqueados, flujos de datos alternativos, ACL, atributos y reparse points.

La política no debe asumir que excluir una carpeta completa es suficiente: debe considerar dependencias fuera de las rutas típicas y archivos críticos ubicados en otros volúmenes. La lista exacta de rutas y reglas se mantendrá en el perfil de cada versión de Windows validada.

### 7.2 GNU/Linux

El perfil GNU/Linux debe evaluar, como mínimo, dependencias de:

- Cargador de arranque, configuración de arranque, kernel e initramfs.
- Sistemas virtuales y pseudo-filesystems, incluidos procfs, sysfs, devtmpfs y tmpfs usados por el sistema.
- Ejecutables, bibliotecas, módulos y configuración esenciales del sistema.
- Identidad, autenticación, cuentas, grupos, credenciales y políticas de seguridad.
- Configuración de servicios, unidades, tareas, red, almacenamiento y montaje.
- Bases de datos de paquetes y estado de actualizaciones.
- Datos de estado bajo directorios variables cuando servicios los necesiten.
- Swap, hibernación, volcados, archivos abiertos y archivos bloqueados.
- Montajes anidados, bind mounts, namespaces y enlaces simbólicos.

El perfil no debe asumir que una jerarquía de directorios fija representa todos los sistemas GNU/Linux. Las distribuciones, gestores de arranque, gestores de servicios y diseños de almacenamiento pueden cambiar las dependencias. La lista exacta de rutas y reglas se mantendrá en el perfil de cada distribución y versión validada.

### 7.3 Termux / Android

Si Termux/Android se declara como objetivo soportado, debe existir un perfil independiente. No se debe reutilizar sin validación el perfil GNU/Linux de escritorio.

El perfil deberá distinguir el entorno privado de aplicaciones, el almacenamiento compartido, los datos administrados por Android, los componentes del sistema y los límites impuestos por permisos y sandbox. ASP-X no debe intentar atravesar el sandbox, obtener privilegios no disponibles ni procesar recursos del sistema Android fuera del acceso autorizado.

## 8. Estado de archivos y estabilidad

La elegibilidad es temporal. Un archivo clasificado como elegible durante el escaneo puede dejar de serlo antes de la transformación.

Antes de transformar cada archivo, ASP-X debe:

1. Revalidar identidad del objeto y que sigue dentro del ámbito autorizado.
2. Revalidar tipo de archivo, atributos y estado de enlaces.
3. Comprobar que no cambió desde la clasificación de manera que invalide la decisión.
4. Comprobar que no se convirtió en archivo activo, bloqueado o dependiente de un proceso esencial.
5. Verificar que no está ya asegurado mediante verificación criptográfica.
6. Confirmar que las condiciones de permisos, espacio y destino permiten una publicación segura.
7. Ejecutar la transformación mediante la API pública de fscryptography.
8. Confirmar el resultado antes de registrar el archivo como asegurado.

Si no puede realizar una comprobación, debe omitir el archivo o reportar error; nunca asumir que la condición sigue siendo válida.

## 9. Registro y explicación de exclusiones

Por cada entrada inspeccionada, ASP-X debe conservar un resultado que permita explicar su tratamiento:

- Identificador de ejecución.
- Versión ASP y identificación de copia.
- Unidad y ruta relativa dentro del ámbito, protegidas conforme a la política de privacidad del registro.
- Resultado de clasificación.
- Código de motivo normalizado.
- Regla y versión del perfil de plataforma que produjo la decisión.
- Resultado final de la operación, si fue elegible.

Los registros no deben incluir contenido de archivos, claves, tokens, contraseñas ni secretos. Las rutas pueden revelar información sensible y deben tener acceso restringido y una política de conservación definida.

## 10. Pruebas obligatorias

Cada perfil de plataforma debe demostrar, en entornos desechables y antes de declararse compatible:

1. Arranque en frío después de una ejecución de aseguramiento.
2. Reinicio y apagado controlados.
3. Inicio de sesión y autenticación local.
4. Disponibilidad de servicios esenciales.
5. Acceso a almacenamiento y sistemas de archivos.
6. Funcionamiento de red y administración necesarios para operar el sistema.
7. Actualización, reparación y recuperación del sistema, según el alcance declarado.
8. Conservación de permisos, ACL, atributos y metadatos que deban preservarse.
9. Protección de archivos activos, bloqueados, abiertos y modificados concurrentemente.
10. Tratamiento seguro de enlaces, puntos de montaje y sistemas de archivos virtuales.
11. Recuperación de todos los archivos que ASP-X haya asegurado, usando la pareja ASP-R compatible y la clave correcta.
12. Comportamiento ante una clasificación desconocida, error de permisos, interrupción y falta de espacio.

La validación debe incluir escenarios con datos de usuario reales solo después de superar las pruebas aisladas; las primeras pruebas no se realizarán sobre la instalación principal ni sobre datos irreemplazables.

## 11. Decisiones pendientes antes de implementar

La política define las garantías y categorías, pero no autoriza a inventar listas de rutas o reglas heurísticas sin validación. Antes de implementar ASP-X deben completarse:

- Perfiles concretos por versión y edición de Windows.
- Perfiles concretos por distribución y versión GNU/Linux.
- Decisión de si Termux/Android forma parte de la primera versión distribuible o queda como objetivo posterior.
- Fuente de datos para identificar procesos, servicios, archivos abiertos y dependencias.
- Estrategia para archivos que cambian entre clasificación y transformación.
- Política de preservación de ACL, flujos alternativos, atributos extendidos, timestamps y otros metadatos.
- Política para archivos de usuario que son dependencias de aplicaciones activas.
- Formato versionado de reglas, prioridad y auditoría de cambios.
- Criterios de aceptación para declarar que el sistema operativo conserva su funcionalidad.

Hasta completar y probar los perfiles de plataforma, ASP-X debe operar en modo conservador: clasificar como UNKNOWN y omitir cualquier archivo cuya elegibilidad no pueda justificarse.
