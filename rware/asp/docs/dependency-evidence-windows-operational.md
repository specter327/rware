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
