# ASP — evidencia operacional de dependencias GNU/Linux

## 1. Estado y alcance

Este documento define la especificación operativa para ampliar la evidencia de dependencias GNU/Linux más allá de la primera correlación de rutas implementada por `LinuxSystemDependencyProvider`.

**Estado:** diseño pendiente de implementación y validación. Las fases descritas aquí no deben interpretarse como capacidades ya disponibles. La implementación actual únicamente confirma dependencias positivas de rutas del sistema y homes que logra resolver; no confirma la ausencia de dependencias ni clasifica volúmenes como `SECONDARY`.

El objetivo es reconstruir el ámbito funcional del sistema operativo y del entorno de usuarios a partir de evidencia observable en el sistema activo. La unidad protegida por ASP continúa siendo el archivo. La inspección de firmware, topología, configuración y servicios solo aporta evidencia de clasificación: no autoriza lectura de sectores, modificación de particiones ni operaciones sobre dispositivos de bloques.

## 2. Principios de evidencia

Cada observación debe conservar:

- Identificador de ejecución y perfil GNU/Linux aplicado.
- Fuente exacta y mecanismo de consulta.
- Recurso, montaje o volumen al que se refiere.
- Resultado: confirmado, refutado, inconcluso o no evaluado.
- Confianza y alcance de la afirmación.
- Timestamp y estado de la fuente.
- Limitaciones, errores y contradicciones.
- Relación con otras evidencias que permitan reconstruir la conclusión.

La evidencia positiva de dependencia puede proteger un volumen o recurso concreto aunque otras fases estén incompletas. La ausencia de observaciones positivas no es evidencia negativa.

Una evidencia negativa solo puede producirse cuando la fuente tiene cobertura definida, la consulta terminó correctamente, el ámbito está delimitado y la relación consultada se ha evaluado de forma exhaustiva para ese perfil. Una consulta fallida, una ruta inaccesible, una cuenta NSS no resuelta o una variable EFI ausente nunca equivalen a ausencia de dependencia.

La confianza HIGH se reserva para una correlación directa y reproducible. Una coincidencia por nombre, ruta convencional, etiqueta, tipo de filesystem o salida parcial no basta.

## 3. Identidad del ámbito de observación

Antes de evaluar dependencias, el proveedor debe determinar qué sistema está observando:

1. Identificar kernel, arquitectura, distribución y versión cuando las fuentes lo permitan.
2. Registrar namespace de montaje del proceso y, si es accesible, compararlo con el de PID 1.
3. Resolver la raíz del proceso, la raíz de PID 1 y la relación entre ambas.
4. Analizar `/proc/self/mountinfo` y, como evidencia contextual, `/proc/1/mountinfo`.
5. Detectar overlay, chroot, contenedor, user namespace y otras formas de aislamiento cuando existan señales verificables.
6. Registrar si el proceso observa el host, un contenedor, un entorno de recuperación o una vista parcial.

No se debe asumir que PID 1 representa el host: en un contenedor puede ser el init del propio contenedor. Tampoco se debe inferir que la raíz visible es la raíz física del host.

Si no puede demostrarse el alcance del inventario, el resultado debe indicar `scope_complete=false`. La clasificación de unidades que dependa de conocer el host completo permanece `UNKNOWN`.

## 4. Evidencia de arranque

### 4.1 Firmware y modo de arranque

El proveedor debe detectar la presencia de `/sys/firmware/efi` y consultar `/sys/firmware/efi/efivars` cuando estén disponibles. La presencia de efivarfs es evidencia del entorno EFI expuesto al proceso, pero su ausencia no demuestra que el sistema no haya arrancado mediante UEFI: puede deberse a permisos, configuración del kernel, virtualización o restricciones del entorno.

Debe distinguirse entre:
- modo de firmware detectado;
- acceso al almacén de variables;
- variable concreta leída;
- entrada de arranque seleccionada;
- partición física correlacionada;
- ejecución efectiva del cargador.

Estas afirmaciones no son equivalentes. El proveedor no debe afirmar que un ejecutable EFI se completó únicamente porque una variable identifica una entrada seleccionada.

### 4.2 Variables EFI

Cuando efivarfs sea accesible, la implementación podrá leer de forma no modificante las variables relevantes, incluyendo:

- `BootCurrent`: identificador de la opción seleccionada para el arranque actual.
- `BootNext`: opción solicitada para el siguiente arranque; nunca sustituye a `BootCurrent`.
- `BootOrder`: orden configurado de opciones.
- `Boot####`: descriptor EFI_LOAD_OPTION de una opción concreta.
- Variables de fabricante o plataforma solo cuando su semántica esté documentada y sea necesaria para el perfil.

El proveedor debe validar atributos, longitudes, terminadores, codificación y estructura del descriptor. Los datos malformados o parcialmente leídos se conservan como error/inconcluso, nunca como confirmación.

La lectura debe respetar las interfaces y permisos del kernel. ASP no debe escribir, borrar ni alterar variables NVRAM, cambiar el orden de arranque ni solicitar cambios persistentes de firmware.

### 4.3 Device paths y correlación de particiones

El parser de EFI_LOAD_OPTION debe validar los límites de cada nodo del device path y conservar los nodos desconocidos sin interpretarlos.

La correlación con un volumen requiere identidad de partición suficiente. Para GPT, se deben contrastar como mínimo el GUID único de partición, el número de partición y, cuando estén disponibles, los límites LBA con metadatos obtenidos de interfaces no destructivas. No se debe usar solo la descripción textual de la entrada.

Para BIOS/legacy, no se deben reutilizar variables UEFI ni presentar una correlación GPT como evidencia de arranque heredado. La cadena BIOS/MBR requiere un perfil específico que relacione configuración del cargador, dispositivo de arranque y partición correspondiente; si no puede demostrarse, permanece inconclusa.

### 4.4 Cargadores y archivos de arranque

El proveedor debe detectar el cargador instalado y la configuración que realmente corresponde al sistema activo. Entre los mecanismos que pueden requerir perfiles separados se encuentran:

- GRUB y sus archivos de configuración, scripts y módulos.
- systemd-boot y sus entradas y archivos de loader.
- Otros cargadores declarados expresamente por una distribución soportada.
- Kernel, initramfs/initrd, microcode y parámetros efectivos de arranque.
- Configuración de montaje de `/boot`, ESP y ubicaciones equivalentes.

La existencia de `/boot`, `/boot/efi`, una entrada de GRUB o un archivo de kernel no demuestra por sí sola que el recurso haya participado en el arranque actual. Debe documentarse si la evidencia identifica una configuración instalada, una entrada seleccionada o un artefacto efectivamente utilizado.

Cuando el sistema exponga `/proc/cmdline`, sus parámetros pueden complementar la correlación de raíz, initramfs, dispositivos cifrados y opciones de kernel. No son una fuente única de identidad: valores como `root=`, `resume=` o referencias UUID/PARTUUID pueden requerir resolución a través de device mapper, LVM, RAID, Btrfs u otras capas.

La imposibilidad de inspeccionar una ESP no montada no autoriza a montarla automáticamente. Se registra la dependencia potencial y se mantiene la política conservadora.

## 5. Evidencia de servicios e inicialización

### 5.1 Identificación del init

El proveedor debe identificar el sistema de inicialización efectivo, no asumir systemd. El perfil puede incluir systemd, OpenRC, SysV init, runit u otros mecanismos cuando exista una implementación validada.

La identificación debe apoyarse en la identidad del proceso init, el entorno de ejecución y las interfaces propias del sistema. La presencia de directorios como `/etc/systemd` o `/etc/init.d` solo demuestra instalación/configuración, no necesariamente que ese sistema gestione el arranque actual.

### 5.2 Servicios activos y configurados

Para cada mecanismo soportado, el proveedor debe distinguir:

- Servicios activos en el momento de la inspección.
- Servicios habilitados para futuros arranques.
- Servicios estáticos o activados bajo demanda.
- Servicios enmascarados, deshabilitados o fallidos.
- Unidades transitorias o generadas.
- Dependencias declaradas y relaciones de orden.
- Ejecutables, bibliotecas, configuración y estado persistente referenciados.

En systemd, las fuentes pueden incluir la API D-Bus del manager y los archivos de unidad efectivos, considerando drop-ins, aliases, generators y dependencias. En otros inits se utilizarán sus interfaces o formatos nativos documentados.

No se debe ejecutar un servicio ni iniciar/parar unidades para descubrir dependencias. Una consulta de estado es una observación temporal: debe registrar el momento y no inferir que el servicio permanecerá activo durante toda la operación ASP.

### 5.3 Resolución transitiva

La evaluación debe reconstruir, dentro de las capacidades del perfil, las dependencias transitivas necesarias para servicios esenciales. Debe incluir al menos:

- Ejecutable principal y argumentos configurados.
- Bibliotecas y módulos cargados o requeridos.
- Archivos de configuración y unidades dependientes.
- Directorios de estado y datos persistentes.
- Credenciales, sockets, certificados y almacenes utilizados.
- Dependencias de red, almacenamiento, autenticación y seguridad.
- Servicios activados por socket, timer, path o mecanismos equivalentes.

No basta con leer una lista de unidades habilitadas. Las rutas se resuelven a identidades de archivo y volúmenes, conservando enlaces, aliases y montajes intermedios. Si el grafo tiene nodos no resueltos, ciclos o dependencias externas no inspeccionables, la evaluación se marca incompleta.

## 6. Identidad, autenticación y entorno de usuarios

### 6.1 NSS y cuentas

La enumeración de cuentas debe utilizar la fuente efectiva de resolución de identidades, por ejemplo NSS, y registrar los módulos configurados y el resultado de cada consulta. `/etc/passwd` por sí solo no representa necesariamente todas las cuentas.

La consulta NSS puede acceder a servicios remotos como LDAP, NIS, SSSD o winbind. Deben existir límites de tiempo y errores explícitos. Una consulta remota fallida no puede interpretarse como ausencia de usuarios.

### 6.2 Homes, sesiones y perfiles

Para cada cuenta relevante deben resolverse:

- UID/GID y grupos cuando estén disponibles.
- Home declarado por la fuente efectiva.
- Home real o redirigido cuando difiera.
- Montaje que contiene el directorio.
- Automontajes y almacenamiento remoto.
- Sesiones activas y su gestor cuando sea accesible.
- Rutas funcionales de usuario adicionales declaradas por el perfil.

Un home ubicado en un filesystem separado sigue formando parte del entorno funcional principal. La ruta del usuario que ejecuta ASP no sustituye el inventario de todas las cuentas y sesiones relevantes.

### 6.3 PAM y proveedores de identidad

El perfil debe evaluar los mecanismos de autenticación configurados, incluidos PAM y sus módulos, SSSD, LDAP, Kerberos, winbind y equivalentes soportados. Debe identificar ejecutables, bibliotecas, configuración, bases de datos, keytabs, sockets, cachés y estado persistente necesarios para autenticación y autorización.

No se debe leer ni registrar el contenido de contraseñas, tokens, claves privadas o secretos para determinar la dependencia. Basta con identificar la existencia, ubicación, tipo y relación funcional mediante metadatos y configuración segura.

Si una fuente de identidad remota no está disponible, el proveedor registra una evaluación parcial y no genera evidencia negativa.

## 7. Almacenamiento, cifrado y recuperación del sistema

El proveedor debe detectar dependencias que puedan impedir el acceso al sistema o a sus datos tras una operación de ASP, incluyendo, según el perfil:

- LUKS/dm-crypt y configuración de desbloqueo.
- `crypttab`, `fstab`, unidades de montaje y automontaje.
- LVM, RAID, device mapper y volúmenes lógicos.
- Btrfs subvolumes y snapshots cuando se utilicen.
- ZFS y pools/datasets cuando se declaren soportados.
- Swap, resume/hibernación y volcados.
- Almacenamiento remoto requerido durante el arranque o inicio de sesión.
- Claves, metadatos y configuración necesarios para montar los volúmenes.

La detección de una capa de almacenamiento no autoriza a ASP a operar sobre ella. ASP continúa trabajando sobre archivos accesibles mediante el filesystem. Los dispositivos de bloques solo pueden consultarse mediante interfaces de metadatos no destructivas cuando el perfil lo permita.

Las tecnologías no soportadas o no resueltas impiden declarar completa la evaluación de los volúmenes relacionados.

## 8. Correlación de evidencias con volúmenes

Cada ruta o recurso identificado debe resolverse contra el grafo de montajes del snapshot actual. La correlación debe considerar:

- Mount ID y parent ID.
- Major:minor y raíz interna del filesystem.
- Punto de montaje y opciones.
- Bind mounts y subárboles compartidos.
- Overlay lower/upper/work.
- Filesystems virtuales y pseudo-filesystems.
- Capas de device mapper, LVM, RAID o cifrado cuando el perfil las soporte.
- Identidad de archivo obtenida mediante metadatos nativos.

La ruta más específica dentro de un namespace no siempre identifica el volumen físico subyacente. En particular, bind mounts y overlays requieren conservar la relación entre el montaje visible y sus capas.

Una dependencia confirmada debe vincularse al volumen o conjunto de volúmenes que pueda demostrarse. Si una ruta cruza capas o identidades no resueltas, se emite evidencia inconclusa y no se atribuye arbitrariamente a un único volumen.

## 9. Criterios para PRIMARY, SECONDARY y UNKNOWN

### PRIMARY

Puede confirmarse cuando exista evidencia positiva y trazable de que el volumen aloja componentes del sistema activo, arranque, autenticación, servicios esenciales, almacenamiento requerido o entorno de usuarios.

### SECONDARY

Solo puede confirmarse después de que el perfil aplicable demuestre conjuntamente:

1. Identidad del volumen estable y revalidable.
2. Ámbito de observación completo para el host declarado.
3. Inventario de montajes y relaciones de capas completo.
4. Evaluación satisfactoria de arranque y firmware aplicable.
5. Evaluación satisfactoria de init, servicios y dependencias transitivas requeridas.
6. Evaluación de cuentas, autenticación, homes, sesiones y perfiles remotos.
7. Evaluación de almacenamiento, cifrado, swap y recuperación aplicable.
8. Ausencia confirmada de dependencias del ámbito principal.
9. Ausencia de aliases, bind mounts u overlays no resueltos que conecten el volumen con el ámbito principal.
10. Ausencia de contradicciones, errores críticos o capacidades obligatorias no disponibles.

La ausencia de una ruta estándar o de una referencia en una única fuente no cumple estos criterios. La clasificación SECONDARY es una conclusión de cobertura del perfil completo, no una heurística.

### UNKNOWN

Se conserva cuando una fase obligatoria está incompleta, una fuente no está disponible, hay dependencias remotas no resueltas, la identidad es ambigua, el entorno está aislado o las fuentes se contradicen.

Una contradicción puede proteger recursos concretos como PRIMARY sin convertir automáticamente todo el volumen en PRIMARY. Si el alcance de la dependencia no puede delimitarse, el volumen permanece UNKNOWN y se aplica el comportamiento conservador.

## 10. Secuencia de evaluación y estados parciales

La evaluación debe producir un registro por fase, al menos:

1. Contexto y alcance del namespace.
2. Inventario y topología.
3. Identidad de raíz y sistema activo.
4. Firmware y variables EFI, si aplica.
5. Cargador, kernel e initramfs.
6. Init y servicios.
7. Identidad, autenticación y NSS.
8. Homes, sesiones y perfiles.
9. Almacenamiento, cifrado, swap y recuperación.
10. Correlación de recursos con volúmenes.
11. Contradicciones y dependencias externas.
12. Revalidación de topología.
13. Clasificación funcional final.

Cada fase tendrá estado `CONFIRMED`, `INCONCLUSIVE`, `UNASSESSED` o `ERROR`, más sus evidencias e incidencias. El estado global no puede ser completo si una fase obligatoria del perfil no está confirmada.

Una evaluación parcial puede justificar protección positiva, pero nunca la política amplia de SECONDARY.

## 11. Seguridad operacional

- Todas las consultas de esta fase son de solo lectura.
- No ejecutar servicios, scripts de init, instaladores ni comandos de reparación.
- No modificar firmware, NVRAM, cargadores, initramfs, fstab, crypttab, NSS, PAM ni configuración del sistema.
- No montar ni desmontar filesystems automáticamente.
- No asignar permisos ni elevar privilegios de forma automática.
- No abrir dispositivos de bloques para leer sectores.
- No registrar contenido de secretos, credenciales, keytabs, claves privadas ni tokens.
- Limitar consultas NSS/DBus y otras fuentes potencialmente remotas para evitar bloqueos indefinidos.
- Registrar errores de permisos y cobertura parcial sin convertirlos en ausencia de dependencia.
- Revalidar identidad y topología antes de cualquier recorrido o transformación posterior.

## 12. Pruebas obligatorias antes de declarar conformidad

La matriz del proveedor debe incluir, como mínimo:

1. UEFI con efivarfs disponible y `BootCurrent` válido.
2. UEFI sin permisos de lectura de variables.
3. UEFI con `BootCurrent` ausente o malformado.
4. Diferencia entre `BootCurrent` y `BootNext`.
5. Device path GPT con GUID y geometría coincidentes.
6. GUID duplicado, geometría contradictoria o partición no correlacionada.
7. BIOS/legacy sin extrapolación de variables UEFI.
8. GRUB con `/boot` separado y ESP separada.
9. systemd-boot con entradas y artefactos distribuidos.
10. Kernel/initramfs en volumen distinto de la raíz.
11. systemd con servicios activos, deshabilitados, estáticos y activados bajo demanda.
12. OpenRC, SysV init o runit para cada perfil que se declare soportado.
13. Dependencias transitivas de servicio y ruta externa a directorios convencionales.
14. NSS local y NSS remoto disponible.
15. NSS remoto inaccesible o con timeout.
16. Homes en volumen separado, home remoto y automontaje.
17. PAM/SSSD y almacenes de identidad en volúmenes separados.
18. LUKS/dm-crypt, LVM y RAID en perfiles soportados.
19. Swap/resume y dependencias de recuperación.
20. Bind mount de una ruta del sistema expuesto en un montaje secundario aparente.
21. Overlay con capas upper/lower en volúmenes distintos.
22. Namespace de montaje aislado, chroot y contenedor.
23. Pseudo-filesystems y montajes temporales.
24. Desconexión o cambio de topología durante el análisis.
25. Fuente inaccesible, resultado parcial y contradicción entre fuentes.
26. Confirmación SECONDARY únicamente cuando todas las precondiciones del perfil se satisfagan.

Los fixtures deben representar distribuciones y configuraciones versionadas. Las pruebas en runners Ubuntu no validan automáticamente todas las distribuciones ni sustituyen pruebas en hardware o máquinas virtuales representativas.

## 13. Criterios de aceptación

La ampliación se considera conforme únicamente cuando:

- Cada evidencia identifica su fuente, alcance, resultado y confianza.
- Las consultas incompletas se reflejan como tales.
- La implementación distingue configuración instalada, estado activo y selección efectiva.
- La correlación de rutas respeta namespaces, montajes y capas.
- No existe inferencia negativa por ausencia de datos.
- Ningún volumen se clasifica SECONDARY sin superar todos los requisitos obligatorios del perfil.
- Las pruebas de fallo, contradicción y permisos insuficientes mantienen el comportamiento conservador.
- La implementación no modifica el sistema ni accede a contenido de secretos.
- El perfil de distribución y versión probado queda registrado.

La primera implementación de `LinuxSystemDependencyProvider` sigue siendo una fase limitada de evidencia positiva. La especificación de este documento solo podrá marcarse como implementada por fases, con pruebas y resultados CI asociados a cada commit.


## 14. Primera implementación operacional parcial

Se añade `LinuxOperationalDependencyProvider` como fuente complementaria de evidencia positiva, sin modificar el alcance del proveedor inicial:

- Inspecciona de solo lectura unidades systemd ubicadas bajo `/etc/systemd/system` y `/run/systemd/system`, incluyendo enlaces de unidades cuando pueden resolverse.
- Limita el inventario a 4096 unidades y la lectura individual a 1 MiB.
- Extrae referencias absolutas declaradas en claves de servicio y montaje como `ExecStart`, `EnvironmentFile`, `WorkingDirectory`, `RootDirectory`, `RequiresMountsFor` y directorios de estado.
- Correlaciona archivos de swap activos enumerados en `/proc/swaps` con los montajes observados.
- Emite `VOLUME_PRIMARY_DEPENDENCY_ASSESSED` únicamente para rutas que se resuelven a un volumen del snapshot.
- Registra errores, rutas no resueltas y cobertura incompleta. No genera evidencia `data_only`, no confirma SECONDARY y nunca interpreta una consulta fallida como ausencia de dependencia.

Limitaciones deliberadas: la configuración de una unidad no demuestra que el servicio esté activo; no se reconstruye el grafo transitivo de runtime, no se cubren OpenRC/SysV/runit, NSS/PAM, firmware/EFI, ni capas LUKS/LVM/RAID. El resultado permanece siempre `complete=False`. Esta implementación es una fase de evidencia positiva, no un perfil GNU/Linux completo ni una autorización de aseguramiento.

## 15. Evidencia parcial de arranque y almacenamiento

Se incorpora `LinuxBootStorageDependencyProvider`, que complementa la evidencia operacional mediante lectura de solo lectura de `/proc/cmdline`, `/etc/fstab` y `/etc/crypttab`.

- Analiza `root=`, `resume=`, `init=`, `initrd=` y `BOOT_IMAGE=`. Las rutas absolutas se correlacionan con montajes observados; identificadores UUID/PARTUUID/LABEL y dispositivos bajo `/dev` que no puedan resolverse se registran como inconclusos.
- Interpreta entradas fstab con escapes octales y considera únicamente puntos de montaje críticos. Una entrada solo aporta evidencia positiva cuando la fuente coincide con la identidad de origen de un volumen y el punto de montaje correspondiente aparece en el snapshot. Montajes de datos no críticos no se promueven por aparecer en fstab.
- Analiza crypttab sin leer contenido de keyfiles. Correlaciona dispositivos solo cuando coinciden con el origen observado de un volumen y correlaciona rutas absolutas de keyfiles mediante metadatos/rutas.
- No ejecuta comandos, no monta ni desmonta sistemas de archivos, no desbloquea dispositivos, no consulta sectores ni modifica configuración.
- Los errores, UUID/PARTUUID no resueltos, contradicciones y montajes no observados se registran como incidencias. No se generan evidencias negativas ni `data_only`.

La evaluación permanece siempre `complete=False`. No resuelve genéricamente device mapper, LVM, RAID, capas de filesystem, contenido de initramfs, variables EFI ni la cadena efectiva de ejecución del cargador. Ningún volumen puede clasificarse SECONDARY a partir de esta fase.

## 16. Evidencia parcial de identidad y autenticación

Se incorpora `LinuxIdentityDependencyProvider` para inspeccionar fuentes de identidad y autenticación en modo de solo lectura:

- Analiza las bases configuradas en `/etc/nsswitch.conf` y marca proveedores remotos como SSSD, LDAP, winbind y NIS para evaluación adicional.
- Enumera cuentas mediante la interfaz NSS de Python y correlaciona sus directorios home con los montajes observados.
- Inspecciona archivos PAM en `/etc/pam.d` y `/etc/pam.conf`, sigue inclusiones explícitas y registra módulos observados; las rutas absolutas de módulos se correlacionan con volúmenes.
- Inspecciona configuración presente de SSSD, LDAP, nslcd, Kerberos, Samba, pam_mount y automount, además del estado persistente convencional de servicios de identidad.
- Registra directorios runtime de usuario visibles bajo `/run/user`; su presencia no se interpreta como prueba de una sesión activa.

La enumeración NSS puede consultar los proveedores configurados y, si existen backends remotos, puede producir consultas de identidad a esos servicios. No realiza autenticaciones, no modifica cuentas ni políticas, no cambia configuración y no lee secretos. Las consultas remotas, dependencias transitivas, módulos PAM/NSS cargados, procesos/sesiones efectivamente activos y homes automontados o redirigidos no quedan completamente resueltos.

Solo se emite evidencia positiva de dependencia primaria para rutas y recursos locales correlacionados inequívocamente con un volumen observado. La evaluación permanece siempre `complete=False`; no se emite evidencia negativa ni `data_only`, y ningún volumen puede clasificarse SECONDARY con este proveedor.
