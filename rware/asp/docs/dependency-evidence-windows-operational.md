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
