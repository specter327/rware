# ASP — evidencia operacional Windows: firmware y SCM

## Alcance implementado

WindowsOperationalDependencyProvider complementa a WindowsSystemDependencyProvider con dos fuentes:

- GetFirmwareType identifica el modo de firmware reportado por Windows (BIOS o UEFI).
- Service Control Manager (SCM) enumera servicios y controladores registrados y consulta su configuración mediante OpenSCManagerW, EnumServicesStatusExW, OpenServiceW y QueryServiceConfigW.

Para cada servicio se conserva nombre, tipo, inicio, cuenta configurada, dependencias declaradas y ruta binaria. Las rutas ejecutables que pueden interpretarse sin ambigüedad se correlacionan con los puntos de acceso observados. Una ruta sin extensión ejecutable reconocible o con sintaxis ambigua se registra como incidencia y no se convierte en una ruta inferida.

## Evidencia

Una imagen de servicio/controlador correlacionada inequívocamente produce VOLUME_WINDOWS_SERVICE_DEPENDENCY_ASSESSED con evidencia positiva HIGH. Esto puede identificar como parte del ámbito principal una unidad secundaria aparente que aloje servicios o controladores.

El resultado de firmware se registra a nivel de ejecución. Conocer BIOS o UEFI no identifica por sí solo el volumen de arranque ni la EFI System Partition.

Los fallos de acceso al SCM, enumeración parcial, configuración inaccesible o rutas no correlacionadas generan incidencias. No se produce evidencia negativa ni se clasifica un volumen como SECONDARY.

## Límites explícitos

Esta fase no resuelve todavía:

- objeto BCD activo, Windows Boot Manager ni correlación de la partición de arranque;
- identidad de la EFI System Partition sin asignar letra ni montar particiones ocultas;
- cadena BIOS/MBR y partición de sistema;
- dependencias transitivas y grupos/orden de carga de servicios y controladores;
- perfiles y almacenes de credenciales de cuentas de servicio;
- dependencias de BitLocker, desbloqueo, recuperación y autenticación;
- servicios o controladores externos al SCM local y dependencias de otros sistemas instalados.

La enumeración de SCM es configuración registrada, no una prueba completa de ejecución efectiva ni de todas las dependencias de runtime. El proveedor devuelve siempre complete=false.

## Seguridad

La consulta es de solo lectura. No ejecuta comandos externos, no modifica el Registro, no monta volúmenes, no asigna letras y no abre contenido de los archivos de servicio. Los proveedores de firmware y SCM son inyectables para pruebas deterministas en runners Windows y Ubuntu.

La integración nativa debe validarse adicionalmente en máquinas Windows desechables y con configuraciones BIOS/UEFI variadas. La prueba unitaria del contrato no sustituye esa validación.


## Fase BCD y partición de sistema

Se incorpora WindowsBootDependencyProvider, que consulta el proveedor BCD WMI oficial en modo de solo lectura. Abre el almacén de sistema y consulta GetSystemPartition y GetSystemDisk. También intenta recuperar el objeto predeterminado configurado del Windows Boot Manager y su elemento OSDevice. El objeto predeterminado se registra como configuración BCD; no se afirma que sea necesariamente el cargador seleccionado en el arranque actual.

El acceso nativo requiere el extra opcional pywin32 para enlazar con WMI/COM y los privilegios Backup/Restore junto con impersonation. Si no están disponibles, el proveedor registra la consulta como no resuelta. No ejecuta bcdedit ni analiza texto localizado.

Los métodos BCD WMI usados (`OpenStore`, `GetSystemPartition` y `GetSystemDisk`) declaran `ReturnValue` de tipo booleano: un valor verdadero indica éxito. La implementación interpreta ese contrato explícitamente; no trata cero como código de éxito HRESULT. La consulta del objeto Windows Boot Manager y de sus elementos es complementaria: si falla, conserva la evidencia ya obtenida de la partición de sistema y registra la limitación específica.

La ruta NT del volumen de sistema se correlaciona con el nombre GUID de volumen mediante QueryDosDeviceW. El inventario de volúmenes permanece sin montar: los volúmenes sin letra ni punto de acceso siguen siendo identificables por su GUID y vínculo de dispositivo si la API lo permite.

La evidencia positiva resultante identifica la partición de sistema como dependencia del ámbito principal. Si el firmware es UEFI se etiqueta como candidata a ESP; si es BIOS, como candidata a partición de sistema BIOS. No se afirma que la ESP esté confirmada hasta validar el tipo de partición GPT y la cadena de firmware. Tampoco se confirma el indicador activo MBR.

El proveedor devuelve complete=false y no produce evidencia negativa. Siguen pendientes la entrada de firmware NVRAM/BootNext, la selección real del cargador, la validación GPT/MBR y BitLocker/pre-boot unlock.


## Fase de identidad física y tipo de partición

Se incorpora WindowsPartitionMetadataProvider como consulta de solo lectura sobre cada volumen GUID del inventario. Abre el volumen con acceso de lectura y comparte lectura/escritura/borrado; no lee sectores ni modifica estructuras. Consulta:

- IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS para obtener disco físico, desplazamiento y longitud de cada extensión.
- IOCTL_STORAGE_GET_DEVICE_NUMBER para obtener el número de dispositivo y partición reportado por el stack de almacenamiento.
- IOCTL_DISK_GET_PARTITION_INFO_EX para recuperar estilo MBR/GPT, número, desplazamiento, longitud y los campos específicos de la tabla de particiones.

La evidencia se considera consistente únicamente cuando el volumen tiene una sola extensión y coinciden el número de disco, número de partición cuando está disponible, desplazamiento y longitud entre las tres fuentes. Volúmenes dinámicos, distribuidos en varios discos, inaccesibles o con respuestas parciales quedan sin clasificación física; generan incidencias y no se infiere evidencia negativa.

Para UEFI, la ESP se confirma solamente cuando la partición asociada por BCD a la partición de sistema está correlacionada físicamente y su GUID de tipo GPT es `c12a7328-f81f-11d2-ba4b-00a0c93ec93b`. Para BIOS/MBR, se confirma el indicador activo de la partición de sistema cuando el campo BootIndicator está establecido. Esto no confirma toda la cadena BIOS/MBR: todavía deben validarse el código/archivos de arranque y la selección efectiva del cargador. De igual forma, una ESP confirmada no demuestra por sí sola qué entrada NVRAM se ejecutó.

El proveedor compara además el número de disco devuelto por BCD con el disco físico de la partición. Una discrepancia bloquea la confirmación y se registra como contradicción. Los números de disco son identificadores de sesión y no identidades persistentes entre reinicios.

La integración nativa debe ejecutarse en runners Windows y en máquinas Windows desechables. Los tests de parsing y correlación usan respuestas sintéticas; no sustituyen la validación en hardware/VM real.



## Fase UEFI NVRAM: entrada seleccionada para el arranque actual

Se incorpora `WindowsUefiBootEntryProvider` para consultar en modo de solo lectura las variables UEFI del espacio de nombres global (`8be4df61-93ca-11d2-aa0d-00e098032b8c`) mediante `GetFirmwareEnvironmentVariableExW`:

- `BootCurrent`: opción UEFI seleccionada para el arranque actual.
- `BootNext`: opción que el firmware intentará en el siguiente arranque; nunca se interpreta como la opción actual.
- `BootOrder`: orden configurado de opciones.
- `Boot####`: descriptor `EFI_LOAD_OPTION` asociado a `BootCurrent`.

El acceso nativo solicita el privilegio `SeSystemEnvironmentPrivilege` al token del proceso, sin elevar automáticamente el proceso ni modificar privilegios persistentes. Si el privilegio no está asignado, la API no está disponible, el firmware no expone la variable o el contenido es inválido, la fase queda sin confirmar y registra una incidencia. No se consulta ni modifica ninguna variable mediante APIs de escritura.

El parser valida límites de tamaño, terminación UTF-16, longitud de `FilePathList`, longitud de cada nodo y terminador del device path. Conserva nodos desconocidos como datos opacos. Para correlación física solo acepta nodos Hard Drive GPT con GUID de partición y número de partición coincidentes con metadatos físicos previamente consistentes y con GUID único en el inventario. No se interpreta una coincidencia de nombre/descripción como identidad.

La salida distingue:
- `BootCurrent` y la opción que el firmware declaró seleccionada para el arranque actual.
- `BootNext`, exclusivamente como dato del próximo arranque.
- La partición física correlacionada con el nodo GPT del device path.
- La validación incompleta cuando hay variables ausentes, permisos insuficientes, device paths no compatibles, GUID duplicados o contradicciones.

Una correlación positiva confirma la opción UEFI seleccionada y su partición GPT identificada; no demuestra por sí sola que el ejecutable EFI terminó de ejecutarse ni que Windows completó su carga. Tampoco valida el contenido del binario EFI, Secure Boot, todos los nodos de hardware ni el desbloqueo preboot de BitLocker. El proveedor de dependencias sigue devolviendo `complete=False` y no genera evidencia negativa para SECONDARY.

En BIOS/MBR no se consulta BootCurrent: estas variables UEFI no se extrapolan al arranque heredado. La fase no abre discos físicos, no lee sectores, no monta particiones, no asigna letras y no modifica BCD, NVRAM ni contenido de volúmenes.
