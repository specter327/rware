# ASP-X — Perfil de descubrimiento y clasificación para Windows

## 1. Estado y alcance

Este perfil define los mecanismos específicos que el proveedor Windows utilizará para descubrir volúmenes, identificar la instalación activa y reconstruir el ámbito funcional del sistema operativo y del entorno de usuarios.

**Estado:** perfil inicial en elaboración. No declara compatible ninguna versión o edición concreta de Windows hasta completar la matriz de versiones, reglas verificables y pruebas de aceptación.

El perfil se aplica exclusivamente a archivos regulares accesibles mediante el sistema de archivos. No autoriza operaciones sobre sectores, particiones ni dispositivos de bloques. La inspección de metadatos nativos y de configuración del sistema se utiliza únicamente como evidencia de clasificación; no convierte dispositivos de bloques en objetivos de ASP.

## 2. Tipos de unidad en Windows

### 2.1 Unidad principal

La unidad principal contiene la instalación activa de Windows y el entorno de usuarios. C:\ es el ejemplo habitual, pero no debe tratarse como una constante universal.

La unidad principal es un ámbito funcional que puede abarcar varios volúmenes:

- Volumen que contiene el directorio de Windows.
- Volumen que contiene los binarios y componentes del sistema.
- Volumen o partición que contiene los archivos de arranque.
- Volúmenes que contienen perfiles de usuario y datos esenciales para iniciar sesión.
- Otros volúmenes que el perfil identifique como dependencias necesarias del entorno de usuarios o del funcionamiento esencial del sistema.

Un volumen separado no se convierte automáticamente en secundario por tener otra letra, carecer de una carpeta Windows o estar montado en una ruta distinta.

### 2.2 Unidades secundarias

Una unidad secundaria contiene exclusivamente datos. Una letra como E:\ es solo un ejemplo.

Para clasificarla como secundaria, el proveedor debe demostrar que el volumen no aloja componentes de Windows, arranque, autenticación, servicios esenciales ni partes funcionalmente necesarias del entorno de usuarios. También debe verificar que la topología y la identidad del volumen están suficientemente determinadas.

### 2.3 Desconocida o contradictoria

Un volumen será UNKNOWN cuando no pueda identificarse con suficiente certeza, el inventario sea parcial, una capacidad obligatoria no esté disponible o existan contradicciones no resueltas.

Si se detecta una dependencia crítica en un volumen candidato a secundario, ese volumen no puede recibir la política amplia de datos. Se clasifica como principal cuando la relación funcional esté demostrada; en caso contrario, permanece desconocido y se protegen los recursos identificados.

## 3. Fuentes de evidencia y jerarquía

El proveedor debe combinar fuentes comunes y nativas. Ninguna fuente aislada es suficiente para clasificar un volumen como exclusivamente de datos.

### 3.1 Inventario común mediante psutil

El adaptador psutil obtiene el inventario inicial de particiones y puntos de montaje. Sus resultados se conservan como evidencia auxiliar y se correlacionan con la identidad nativa del volumen.

Los campos de dispositivo, punto de montaje y sistema de archivos no deben interpretarse como prueba de función.

### 3.2 Interfaces nativas de volumen y rutas

El proveedor debe utilizar interfaces Win32 documentadas cuando estén disponibles, incluyendo:

- FindFirstVolumeW y FindNextVolumeW para enumerar nombres de volumen.
- GetVolumePathNamesForVolumeNameW para obtener las rutas de acceso asociadas a un volumen.
- GetVolumeNameForVolumeMountPointW y GetVolumePathNameW para resolver relaciones entre rutas y volúmenes.
- GetVolumeInformationW para consultar información del sistema de archivos.
- GetDriveTypeW y las interfaces equivalentes necesarias para distinguir unidades locales, extraíbles, de red o tipos no admitidos.

Las interfaces anteriores sirven para resolver identidad y topología. No determinan por sí solas si un volumen es principal o secundario.

La implementación debe conservar los identificadores de volumen y las rutas de acceso como campos diferentes. No debe asumir que cada volumen tiene una letra asignada ni que una letra representa un volumen completo.

### 3.3 Identificación de la instalación activa

El proveedor debe consultar las rutas del sistema en ejecución mediante interfaces del sistema, incluyendo:

- GetWindowsDirectoryW para obtener el directorio Windows efectivo.
- GetSystemWindowsDirectoryW cuando sea necesario distinguir el directorio Windows del sistema compartido.
- GetSystemDirectoryW para identificar el directorio de sistema efectivo.
- Información del sistema operativo disponible mediante interfaces documentadas de administración, como WMI/CIM, como fuente complementaria.

Las rutas devueltas deben resolverse al identificador de volumen correspondiente. La letra de unidad informada por WMI/CIM o por variables de entorno no se considera suficiente sin correlación con la identidad nativa del volumen.

El proveedor debe distinguir la instalación activa de otras instalaciones Windows detectables en discos conectados. La presencia de un directorio con nombre Windows no demuestra que esa instalación esté en uso.

Si las fuentes discrepan sobre la instalación activa y no puede resolverse la discrepancia, la clasificación funcional afectada será UNKNOWN.

### 3.4 Arranque y particiones de sistema

La implementación inicial usa el proveedor BCD WMI de Windows para consultar el almacén de sistema y `BcdStore.GetSystemPartition` / `GetSystemDisk`. El modo de firmware se obtiene mediante `GetFirmwareType`. La ruta de dispositivo devuelta por BCD se correlaciona con identidades GUID de volumen mediante `QueryDosDeviceW`, sin montar el volumen ni asignarle letra. El acceso BCD usa el nivel de impersonación WMI y privilegios Backup/Restore; no se elevan permisos automáticamente. En la distribución Windows, el adaptador COM/WMI requiere el extra opcional `rware[windows-native]` (pywin32). La evidencia resultante identifica una dependencia de partición de sistema, pero no confirma por sí sola el tipo GPT EFI System Partition ni el indicador activo MBR.


El proveedor debe identificar, en la medida que permitan las interfaces soportadas por la versión de Windows:

- El almacén de configuración de arranque (BCD) y los objetos de arranque activos.
- Windows Boot Manager y el entorno de arranque utilizado.
- La partición del sistema EFI en instalaciones UEFI o la partición reservada/sistema equivalente en instalaciones BIOS/MBR.
- El volumen que contiene los archivos de arranque de la instalación activa.
- La relación entre el cargador, el objeto de arranque seleccionado y la instalación Windows identificada.

La consulta de BCD debe utilizar interfaces documentadas o mecanismos de administración cuyo contrato y salida estén validados para cada versión soportada. No se debe basar la clasificación únicamente en analizar texto localizado de bcdedit ni en asumir una ruta fija.

Una partición EFI puede no tener letra ni punto de montaje. El proveedor puede registrar su identidad y dependencia como evidencia, pero ASP no debe asignarle una letra, montarla ni modificar su contenido automáticamente. Si no existe un acceso de archivos permitido, se registra como dependencia no accesible y se aplica la política conservadora correspondiente.

### 3.5 Entorno de usuarios

El proveedor debe identificar los perfiles de usuario relevantes para la instalación activa, incluyendo perfiles locales, perfiles de servicio y perfiles redirigidos cuando puedan determinarse.

Fuentes de evidencia:

- API de perfiles de usuario de Windows, incluyendo GetProfilesDirectoryW y GetUserProfileDirectoryW cuando correspondan.
- Configuración de perfiles en el Registro de Windows, incluyendo las entradas de ProfileList.
- API de carpetas conocidas (Known Folders) para resolver ubicaciones funcionales de usuario.
- Información de cuentas y sesiones obtenida mediante interfaces de administración soportadas.
- Configuración de redirección de carpetas y perfiles móviles, cuando esté presente.

Las variables de entorno del proceso ASP, como USERPROFILE, solo describen el contexto del proceso actual. No representan todos los perfiles del equipo y nunca serán la única fuente de identificación.

El proveedor debe resolver cada ubicación detectada al volumen que la contiene. Los perfiles alojados en otro volumen siguen formando parte del entorno funcional principal.

### 3.6 Servicios, controladores y dependencias del sistema

El proveedor debe consultar la configuración del Service Control Manager y las interfaces de administración soportadas para identificar:

- Servicios esenciales y sus ejecutables.
- Controladores y servicios de arranque.
- Dependencias entre servicios.
- Ejecutables, bibliotecas y recursos cuya ubicación esté configurada fuera de los directorios convencionales.
- Componentes de autenticación, red, almacenamiento, seguridad, actualización, administración y recuperación.

Las rutas obtenidas deben resolverse a identidades de volumen. No se debe proteger o excluir una unidad completa solo porque contenga un servicio: debe identificarse la dependencia concreta y su alcance.

### 3.7 Configuración y estado del sistema

El perfil debe considerar, como evidencia de dependencia:

- Hives del Registro y almacenes de identidad/autenticación.
- Configuración de pagefile e hibernación.
- Componentes de recuperación, actualización y reparación.
- Configuración de BitLocker y mecanismos necesarios para desbloquear volúmenes.
- Rutas configuradas de datos de servicios esenciales.
- Componentes de seguridad y administración.

Las rutas convencionales son indicios, no un catálogo exhaustivo. La configuración efectiva debe consultarse cuando exista una interfaz soportada.

## 4. Procedimiento de descubrimiento Windows

El proveedor debe ejecutar las fases siguientes y registrar el resultado de cada una:

1. **Identificación del contexto:** detectar versión, edición, arquitectura, sesión y nivel de capacidades disponibles. No elevar privilegios automáticamente.
2. **Inventario psutil:** enumerar particiones y puntos de montaje, conservando errores y resultados parciales.
3. **Inventario nativo:** enumerar volúmenes y puntos de acceso mediante interfaces Win32 documentadas.
4. **Correlación de identidad:** asociar los registros de psutil con nombres GUID de volumen, rutas y metadatos nativos. Los casos no correlacionables permanecen explícitos.
5. **Identificación de Windows activo:** consultar directorios del sistema en ejecución y corroborar la instalación mediante información de administración.
6. **Identificación de arranque:** determinar el modo de arranque y relacionar la configuración activa con los volúmenes que alojan los archivos de arranque.
7. **Identificación del entorno de usuarios:** resolver perfiles, carpetas conocidas, perfiles redirigidos y ubicaciones funcionales.
8. **Evaluación de dependencias:** inspeccionar servicios, controladores, almacenes del sistema y rutas configuradas relevantes.
9. **Evaluación de candidatos secundarios:** comprobar que el volumen no contiene dependencias del sistema o del entorno de usuarios y que el inventario es suficientemente completo.
10. **Resolución de contradicciones:** comparar configuración, psutil, identidad nativa y evidencia de dependencias. No descartar evidencia discrepante.
11. **Clasificación:** asignar PRIMARY, SECONDARY o UNKNOWN con evidencia, procedencia, certeza y limitaciones.
12. **Revalidación:** volver a comprobar identidad, rutas y topología antes del recorrido y antes de cada transformación.

Si una fase obligatoria no puede completarse, no se puede declarar que el volumen es una unidad secundaria validada.

## 5. Reglas de clasificación por volumen

### 5.1 Evidencia suficiente de pertenencia al ámbito principal

Un volumen debe asociarse al ámbito principal cuando aloje uno o más componentes confirmados de la instalación activa, por ejemplo:

- Directorio Windows o directorio de sistema efectivo.
- Archivos de arranque utilizados por la instalación activa.
- Perfiles de usuario que forman parte del entorno de usuarios.
- Archivos o datos cuya dependencia de un servicio esencial esté confirmada.
- Recursos necesarios para autenticación, almacenamiento, seguridad, actualización o recuperación del sistema.

La pertenencia funcional puede extenderse a varios volúmenes.

### 5.2 Requisitos para clasificar como secundario

La clasificación SECONDARY exige conjuntamente:

- Identidad del volumen resuelta y revalidable.
- Inventario y consulta de dependencias obligatorias completados.
- Ausencia de componentes de arranque o de la instalación activa en el volumen.
- Ausencia de perfiles y ubicaciones funcionales de usuario alojados en él.
- Ausencia de dependencias críticas de servicios o controladores.
- Ausencia de contradicciones entre la configuración declarada y la observada.
- Compatibilidad del sistema de archivos y del volumen con el perfil validado.

No basta con que el volumen tenga letra distinta de la utilizada por Windows, sea extraíble o esté etiquetado como datos.

### 5.3 Volúmenes no accesibles

Los volúmenes sin letra o punto de montaje, cifrados y bloqueados, desconectados o con permisos insuficientes deben permanecer en el inventario cuando puedan identificarse. La imposibilidad de inspeccionar su contenido impide certificar que son secundarios.

ASP no debe desbloquear volúmenes, montar particiones ni alterar la configuración de arranque como parte automática del descubrimiento.

## 6. Datos de aplicaciones y archivos activos

Las bases de datos, credenciales, secretos, certificados, tokens y configuraciones de aplicaciones son elegibles para aseguramiento. No deben excluirse por extensión, nombre, ubicación, sensibilidad, propietario o aplicación que los utilice.

Esta regla comprende, entre otros:

- Bases de datos locales y sus archivos auxiliares, journals, WAL y logs.
- Almacenes de credenciales, contraseñas, cookies, tokens, certificados y claves de aplicaciones.
- Configuración, preferencias, perfiles, estado y archivos de datos de aplicaciones.
- Datos de navegadores, clientes de correo, herramientas de desarrollo, máquinas virtuales y contenedores.

La regla no convierte en elegibles los archivos que Windows necesita para arrancar, iniciar sesión o mantener funciones esenciales. La dependencia debe demostrarse como dependencia del sistema operativo, no inferirse únicamente porque el archivo sea una base de datos, una credencial o una configuración.

Si un archivo de aplicación está abierto, bloqueado o cambiando y no puede obtenerse una vista consistente, ASP-X debe aplazar su transformación y registrar el motivo. Debe permanecer pendiente de reintento; no se convierte en una exclusión permanente.

## 7. Particularidades del sistema de archivos

El perfil debe definir y probar el tratamiento de:

- NTFS y cualquier otro sistema de archivos que se declare soportado.
- ACL, propietario, atributos, timestamps y flujos de datos alternativos (ADS).
- Reparse points, junctions, enlaces simbólicos y puntos de montaje.
- Archivos bloqueados, abiertos, mapeados o mantenidos por servicios.
- Archivos dispersos, comprimidos, cifrados por EFS o sujetos a atributos especiales.
- Volúmenes montados, puntos de montaje anidados y límites de recorrido.

La identidad de volumen y la identidad de archivo deben revalidarse. Las rutas DOS, rutas GUID y rutas NT no deben compararse como cadenas para determinar identidad.

No se debe asumir que una ruta conocida identifica por sí sola todos los archivos críticos ni que excluir una carpeta completa es suficiente.

## 8. Detección de actividad y consistencia

El diseño técnico debe determinar mecanismos Windows soportados para identificar uso activo y obtener consistencia, considerando bloqueos, handles abiertos, mapeos, servicios y cambios concurrentes.

Para bases de datos y archivos de aplicaciones activos se evaluarán mecanismos de coordinación o snapshot compatibles con la aplicación y el sistema. Si no existe una garantía de consistencia verificable, el archivo se aplaza; no se transforma mediante una lectura potencialmente incoherente ni se elimina de la cobertura futura.

La detección de un handle abierto no demuestra por sí sola que un archivo sea inconsistente. La decisión debe basarse en la semántica de acceso, el estado observado y las garantías reales del mecanismo de lectura/publicación.

## 9. Límites y condiciones de fallo seguro

- El proveedor no debe montar automáticamente volúmenes ocultos o sin punto de acceso.
- No debe modificar letras, puntos de montaje, BCD, Registro ni configuración de arranque.
- No debe inferir que una unidad es secundaria por su letra, etiqueta o tipo de conexión.
- No debe declarar inventario completo si una fuente obligatoria falló o si existen volúmenes relevantes sin correlación.
- Si una dependencia confirmada no puede delimitarse, el ámbito afectado no recibe la política amplia de secundaria.
- Si la topología cambia durante el descubrimiento o recorrido, se detiene el ámbito afectado y se vuelve a descubrir.
- La falta de privilegios no debe resolverse elevando permisos automáticamente; se registra la limitación y se aplica UNKNOWN cuando afecte a una capacidad obligatoria.

## 10. Pruebas obligatorias del perfil

Las pruebas deben ejecutarse en máquinas virtuales y volúmenes desechables. Como mínimo:

1. Identificación de Windows activo cuando no esté instalado en C:\.
2. Identificación de directorios Windows y System32 en volúmenes distintos cuando la configuración lo permita.
3. Identificación de volúmenes de arranque separados, incluidos escenarios UEFI y BIOS/MBR soportados.
4. Detección de instalaciones Windows adicionales que no sean la instalación activa.
5. Resolución de perfiles de usuario locales y perfiles alojados en otro volumen.
6. Detección de carpetas de usuario redirigidas y perfiles de servicio cuando estén soportados.
7. Identificación de servicios y controladores con binarios ubicados fuera de rutas convencionales.
8. Clasificación desconocida cuando las interfaces de arranque o perfiles no permitan validar dependencias obligatorias.
9. Volumen secundario con una dependencia inesperada del sistema o del entorno de usuarios.
10. Volúmenes sin letra, montajes por carpeta, volúmenes cifrados y volúmenes inaccesibles.
11. Correlación de identidades entre psutil y APIs nativas.
12. Cambio de letra, punto de montaje, identidad o topología durante el proceso.
13. Conservación de ACL, propietario, atributos, ADS y metadatos definidos.
14. Tratamiento de reparse points, junctions, enlaces y montajes.
15. Detección de archivos bloqueados, abiertos y modificados concurrentemente.
16. Aseguramiento y recuperación de bases de datos, almacenes de credenciales y configuraciones de aplicaciones de prueba.
17. Reintento de archivos aplazados tras cerrar o estabilizar la aplicación.
18. Recuperación exacta con la pareja ASP-R de la misma versión.

## 11. Datos que deben cerrarse antes de declarar compatibilidad

- Versiones y ediciones exactas de Windows soportadas.
- APIs y mecanismos concretos de identificación de instalación, BCD y particiones de arranque por versión.
- Estrategia para resolver perfiles locales, móviles y redirigidos.
- Capacidades y permisos obligatorios para cada fuente de evidencia.
- Sistemas de archivos y tipos de volumen admitidos.
- Catálogo versionado de dependencias, servicios, controladores y rutas críticas.
- Interfaces soportadas para detectar handles, bloqueos y archivos mapeados.
- Mecanismo de consistencia para bases de datos y aplicaciones activas.
- Metadatos NTFS/ACL/ADS que ASP deba preservar por mecanismos complementarios.
- Resultados reproducibles de toda la matriz de pruebas.

Hasta cerrar estos puntos, las dependencias del sistema operativo no verificadas deben clasificarse conservadoramente. Esta incertidumbre no autoriza a excluir bases de datos, credenciales ni configuraciones de aplicaciones como categorías.


### Correlación física de particiones de arranque

La fase de arranque debe complementar BCD WMI y QueryDosDeviceW con los tres IOCTL siguientes, ejecutados sobre handles de volumen GUID en modo de solo lectura:

- `IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS`: disco físico, offset y longitud de las extensiones del volumen.
- `IOCTL_STORAGE_GET_DEVICE_NUMBER`: número de dispositivo y número de partición reportados por el stack de almacenamiento.
- `IOCTL_DISK_GET_PARTITION_INFO_EX`: estilo MBR/GPT, tipo GPT o indicador activo MBR, número, offset y longitud.

Solo se acepta correlación física completa para volúmenes de una extensión cuando las identidades y rangos coinciden. Los volúmenes dinámicos, multi-extent, no accesibles o con datos contradictorios permanecen sin confirmar. La implementación no abre `PhysicalDriveN`, no monta volúmenes, no asigna letras y no consulta ni modifica sectores.

La EFI System Partition queda confirmada únicamente si BCD identifica el volumen como partición de sistema, el modo de firmware es UEFI, la correlación física es consistente y el tipo GPT coincide con `c12a7328-f81f-11d2-ba4b-00a0c93ec93b`. En BIOS/MBR se registra por separado si la partición de sistema tiene el indicador activo; esto no basta para declarar completa la cadena de arranque. La entrada NVRAM seleccionada y el cargador realmente ejecutado siguen pendientes.


### 3.4.1 Correlación de la opción UEFI seleccionada

En firmware UEFI, el proveedor consulta las variables globales `BootCurrent`, `BootNext`, `BootOrder` y el `Boot####` referenciado por `BootCurrent` mediante `GetFirmwareEnvironmentVariableExW`. La lectura requiere que el proceso disponga de `SeSystemEnvironmentPrivilege`; ASP no eleva automáticamente el proceso. La consulta es exclusivamente de lectura.

`BootCurrent` identifica la opción UEFI seleccionada para el arranque actual según el contrato UEFI. `BootNext` identifica solamente la opción que se intentará en el siguiente arranque y no puede sustituir ni completar una ausencia de `BootCurrent`. `BootOrder` describe el orden configurado, no la selección actual.

El descriptor `EFI_LOAD_OPTION` se analiza con límites estrictos y el device path se recorre nodo por nodo. Cuando contiene un nodo Hard Drive GPT, se compara su GUID único de partición y número de partición con la metadata física de los volúmenes previamente correlacionados. Solo una coincidencia única, consistente y sin contradicciones permite identificar el volumen de la partición referida por la opción seleccionada.

Esta evidencia acredita la opción reportada por el firmware y la partición identificada por el device path; no acredita por sí sola que el ejecutable EFI terminara de ejecutarse ni que Windows completara su carga. La descripción textual de la opción, `BootOrder`, el objeto BCD predeterminado y `BootNext` nunca sustituyen esa evidencia. Los datos ausentes, permisos insuficientes, formatos no soportados, GUID ambiguos o contradicciones conservan el estado UNKNOWN.

En BIOS/MBR, BootCurrent no existe como contrato UEFI y no se consulta ni extrapola. La identificación de la partición activa MBR sigue siendo evidencia separada y no confirma por sí sola la cadena heredada completa.

## 12. Ciclo de vida del perfil y drift

Este perfil debe identificarse mediante una versión inmutable y asociarse a un baseline técnico de la instalación observada. Los cambios de versión de Windows, arquitectura, firmware/arranque, topología, perfiles, servicios o capacidades de evidencia deben evaluarse según la política de desviaciones; no se permite conservar una clasificación secundaria utilizando evidencia obsoleta. Véase [Ciclo de vida de perfiles y control de desviaciones](../profile-lifecycle-and-drift.md).
