# ASP-X — Perfil de descubrimiento y clasificación para GNU/Linux

## 1. Estado y alcance

Este perfil define los mecanismos específicos que el proveedor GNU/Linux utilizará para descubrir sistemas de archivos montados, identificar el entorno del sistema operativo en ejecución y reconstruir el ámbito funcional del sistema y de los usuarios.

**Estado:** perfil inicial en elaboración. No declara compatible ninguna distribución, versión o configuración concreta hasta completar la matriz de sistemas, reglas verificables y pruebas de aceptación.

El perfil se aplica exclusivamente a archivos regulares accesibles mediante el sistema de archivos. No autoriza operaciones sobre sectores, particiones ni dispositivos de bloques. La inspección de metadatos nativos y de configuración del sistema se utiliza únicamente como evidencia de clasificación; no convierte dispositivos de bloques en objetivos de ASP.

## 2. Tipos de unidad en GNU/Linux

### 2.1 Unidad principal

La unidad principal contiene el sistema operativo y el entorno de usuarios. / es el ejemplo habitual, pero no representa necesariamente un único volumen.

El ámbito funcional principal puede comprender sistemas de archivos separados o montados en rutas como:

- /boot y /boot/efi o el punto EFI configurado.
- /home y directorios personales alojados en otros volúmenes.
- /var y ubicaciones de estado utilizadas por servicios esenciales.
- /usr, /etc, /opt u otras ubicaciones separadas según la distribución.
- Montajes adicionales que contengan componentes de arranque, autenticación, servicios o entorno de usuarios.

Un montaje independiente no convierte automáticamente su volumen en secundario. La clasificación se basa en su función, no en la separación física ni en el punto de montaje.

### 2.2 Unidades secundarias

Una unidad secundaria contiene exclusivamente datos. Un volumen montado bajo /mnt/media/* es un ejemplo, no una regla.

Antes de aplicar la política amplia, ASP-X debe verificar que el volumen no contiene el sistema operativo, componentes de arranque ni el entorno de usuarios. Debe también comprobar que el montaje no es un bind mount o alias de una ubicación perteneciente al ámbito principal.

### 2.3 Desconocida o contradictoria

Un sistema de archivos será UNKNOWN cuando no pueda identificarse con suficiente certeza, el inventario sea parcial, la topología no esté resuelta, una capacidad obligatoria no esté disponible o existan contradicciones no resueltas.

Si el proceso ASP se ejecuta dentro de un contenedor, chroot, namespace de montaje u otro entorno aislado y no puede demostrar que su raíz representa el sistema anfitrión que se pretende clasificar, no debe presentar el entorno visible como una clasificación completa del host. Debe registrar el ámbito observado y limitar la clasificación a lo que pueda demostrar.

## 3. Fuentes de evidencia y jerarquía

### 3.1 Inventario común mediante psutil

El adaptador psutil obtiene el inventario inicial de particiones y puntos de montaje. Sus resultados se conservan como evidencia auxiliar y se correlacionan con la topología nativa.

Los campos de dispositivo, punto de montaje y sistema de archivos no deben interpretarse como prueba de función. En GNU/Linux, los nombres de dispositivo pueden ser alias, rutas dinámicas o identificadores no persistentes.

### 3.2 Tabla de montajes del proceso

El proveedor debe inspeccionar /proc/self/mountinfo como fuente primaria de la topología de montajes visible para el proceso ASP.

El analizador debe interpretar el formato del kernel y conservar, como mínimo:

- Identificador de montaje.
- Identificador del montaje padre.
- Identificadores major:minor del dispositivo.
- Raíz del montaje dentro del sistema de archivos.
- Punto de montaje.
- Opciones de montaje.
- Campos opcionales de propagación y relaciones compartidas.
- Tipo de sistema de archivos.
- Fuente reportada.
- Opciones del superblock.

Los campos escapados deben decodificarse según el formato definido por el kernel. No se deben dividir registros de forma ingenua ni tratar espacios escapados como separadores.

El identificador major:minor ayuda a correlacionar montajes, pero no debe considerarse por sí solo una identidad persistente del volumen. Los bind mounts pueden compartir dispositivo y mostrar raíces distintas; los montajes superpuestos pueden ocultar contenido subyacente.

Cuando esté disponible y sea necesario, el proveedor puede consultar /proc/1/mountinfo para comparar el namespace de montaje del proceso con el de PID 1. Esta comparación es evidencia contextual: PID 1 puede ser el init del contenedor y no el init del host.

### 3.3 Identificación de la raíz en ejecución

El proveedor debe inspeccionar la raíz efectiva del proceso y del entorno de arranque mediante fuentes del kernel y metadatos de filesystem, incluyendo:

- / y su identidad de dispositivo/sistema de archivos.
- /proc/self/mountinfo para determinar el montaje que contiene la raíz del proceso.
- /proc/self/root cuando sea necesario resolver la raíz vista por el proceso.
- stat y, cuando esté disponible, statx para obtener identidad de dispositivo y el identificador de montaje.
- /proc/cmdline como evidencia auxiliar de parámetros de arranque, incluyendo posibles referencias root=.

El parámetro root= de la línea de comandos del kernel no debe ser la única fuente para identificar la raíz activa. Puede referirse a UUID, PARTUUID, etiquetas, dispositivos cifrados, volúmenes lógicos, RAID, subvolúmenes u otras capas que requieren resolución adicional.

La identidad del montaje que contiene / debe correlacionarse con el inventario y las relaciones de montaje. Si la raíz es overlay, un filesystem virtual o una vista aislada, el proveedor debe identificar sus capas cuando sea posible y marcar como desconocida la relación con el host si no puede demostrarse.

### 3.4 Arranque, firmware y cargador

El proveedor debe evaluar, según la plataforma y la configuración:

- Presencia de firmware EFI mediante interfaces del kernel, como /sys/firmware/efi.
- Variables EFI disponibles bajo /sys/firmware/efi/efivars, cuando sean accesibles.
- Configuración del cargador de arranque y entradas activas.
- Directorios y archivos de configuración de GRUB, systemd-boot u otros cargadores declarados por el perfil.
- Ubicación de kernel e initramfs utilizados o preparados para el arranque.
- Punto de montaje EFI y volumen que lo contiene.
- Configuración de montaje de /boot y rutas equivalentes.

La presencia de /boot o /boot/efi no demuestra por sí sola que el volumen contenga el arranque activo. Debe relacionarse con la configuración efectiva y el perfil de distribución.

Las variables EFI pueden estar ausentes por modo BIOS, permisos, virtualización o restricciones del entorno. La ausencia no prueba que no exista dependencia de arranque.

ASP no debe montar automáticamente una partición EFI ni alterar entradas, variables de firmware o configuración del cargador. Si el volumen de arranque no está accesible como sistema de archivos montado, se registra la dependencia no accesible y se aplica la política conservadora.

### 3.5 Entorno de usuarios

El proveedor debe identificar las cuentas y ubicaciones de usuario relevantes, no solo el usuario que ejecuta ASP.

Fuentes de evidencia:

- Base de cuentas efectiva del sistema, preferentemente mediante interfaces NSS disponibles, por ejemplo getent passwd.
- Configuración local de cuentas, como /etc/passwd, únicamente como fuente complementaria.
- Directorios home declarados para las cuentas relevantes.
- Sesiones activas y usuarios conectados mediante el gestor de sesiones disponible, por ejemplo logind/DBus cuando esté instalado y operativo.
- Configuración de directorios personales, perfiles, automontajes y almacenamiento de usuario.
- Configuración de servicios de autenticación y directorios de identidad.

No se debe asumir que todos los usuarios proceden de /etc/passwd: NSS puede resolver cuentas desde LDAP, NIS u otros proveedores. Tampoco se debe asumir que el usuario actual representa todos los perfiles o sesiones.

Cada directorio home y ubicación funcional detectada debe resolverse al montaje y volumen que lo contiene. Un /home separado sigue formando parte del entorno principal cuando aloja los perfiles de usuarios del sistema.

### 3.6 Servicios y dependencias del sistema

El proveedor debe identificar el sistema de inicialización y el mecanismo de servicios utilizado por la distribución. Puede incluir systemd, OpenRC, SysV init, runit u otro sistema validado.

Debe inspeccionar, según el mecanismo detectado:

- Unidades o scripts de servicios esenciales.
- Dependencias entre servicios.
- Ejecutables, bibliotecas, módulos y configuraciones de servicios.
- Servicios de autenticación, red, almacenamiento, seguridad, auditoría, actualización y recuperación.
- Configuración de montaje y automontaje.
- Rutas de estado persistente utilizadas por servicios esenciales.

Las rutas de configuración convencionales, como /etc, /usr/lib/systemd/system o /var/lib, no deben considerarse universales. El proveedor debe descubrir la configuración efectiva del sistema y resolver cada ruta a su montaje correspondiente.

### 3.7 Estado del sistema y sistemas virtuales

El perfil debe identificar las dependencias de:

- Kernel, módulos e initramfs.
- Ejecutables y bibliotecas esenciales.
- Identidad, autenticación, cuentas, grupos y políticas.
- Bases de datos de paquetes y estado de instalación/actualización.
- Configuración de red, almacenamiento, seguridad y recuperación.
- Swap, hibernación y volcados cuando estén configurados.
- Estado persistente de servicios esenciales.

Los sistemas virtuales y pseudo-filesystems —incluidos procfs, sysfs, devtmpfs, tmpfs, cgroupfs y otros equivalentes— deben identificarse por tipo y función. No se consideran volúmenes secundarios de datos ni objetivos ordinarios de aseguramiento.

## 4. Procedimiento de descubrimiento GNU/Linux

El proveedor debe ejecutar las fases siguientes y registrar el resultado de cada una:

1. **Identificación del contexto:** detectar kernel, arquitectura, distribución cuando pueda determinarse, namespace de montaje y capacidades disponibles.
2. **Inventario psutil:** enumerar particiones y puntos de montaje, conservando errores y resultados parciales.
3. **Inventario nativo:** analizar /proc/self/mountinfo y construir el grafo de montajes.
4. **Correlación de identidad:** correlacionar major:minor, tipo de filesystem, raíz del montaje, fuente y metadatos de stat/statx. No deduplicar solo por ruta o nombre de dispositivo.
5. **Identificación de raíz:** resolver el montaje que contiene / y determinar si es filesystem físico, lógico, overlay, virtual, contenedor o vista aislada.
6. **Identificación de arranque:** inspeccionar evidencia EFI, cargador, kernel, initramfs, configuración y montajes de arranque.
7. **Identificación del entorno de usuarios:** resolver cuentas, directorios home, sesiones y ubicaciones redirigidas o automontadas.
8. **Evaluación de dependencias:** inspeccionar servicios, autenticación, almacenamiento, configuración y estado persistente.
9. **Identificación de pseudo-filesystems:** registrar los montajes virtuales y excluirlos de la clasificación secundaria y del recorrido ordinario.
10. **Evaluación de candidatos secundarios:** comprobar que el volumen contiene exclusivamente datos y que no es alias, bind mount o dependencia del ámbito principal.
11. **Resolución de contradicciones:** comparar psutil, mountinfo, configuración y fuentes del sistema. No ocultar evidencia discrepante.
12. **Clasificación:** asignar PRIMARY, SECONDARY o UNKNOWN con evidencia, procedencia, certeza y limitaciones.
13. **Revalidación:** volver a comprobar identidad, namespace y topología antes del recorrido y antes de cada transformación.

Si una fase obligatoria no puede completarse, no se puede declarar que el volumen es una unidad secundaria validada.

## 5. Reglas de clasificación por montaje y volumen

### 5.1 Pertenencia al ámbito principal

Un volumen debe asociarse al ámbito principal cuando aloje componentes confirmados del sistema operativo o del entorno de usuarios, por ejemplo:

- Raíz efectiva del sistema en ejecución.
- /boot, EFI o archivos de arranque utilizados por la instalación activa.
- Directorios home de usuarios del sistema.
- Ejecutables, bibliotecas, módulos o configuración esenciales.
- Estado persistente requerido por servicios esenciales.
- Datos de autenticación, identidad, red o almacenamiento necesarios para el funcionamiento del sistema.

La pertenencia funcional puede extenderse a varios volúmenes y montajes separados.

### 5.2 Bind mounts y montajes superpuestos

El proveedor debe reconstruir las relaciones de montaje a partir de mountinfo y evitar tratar un bind mount como un volumen de datos independiente por el mero hecho de tener otro punto de montaje.

Cuando un montaje exponga una subruta de un filesystem que también participa en el ámbito principal, debe conservarse la relación entre ambos. Si el contenido subyacente o la relación funcional no puede determinarse, el montaje candidato permanece desconocido.

En montajes overlay, el proveedor debe identificar las capas lower/upper/work cuando la información esté disponible y sea segura de consultar. No debe considerar la capa visible como una unidad secundaria independiente sin resolver su relación con las capas subyacentes.

### 5.3 Requisitos para clasificar como secundario

La clasificación SECONDARY exige conjuntamente:

- Identidad del filesystem/volumen suficientemente resuelta y revalidable.
- Inventario de montajes completo para el ámbito declarado.
- Ausencia de dependencia confirmada de raíz, arranque, servicios esenciales o entorno de usuarios.
- Ausencia de home directories o datos funcionales de usuario alojados en el volumen.
- Ausencia de relaciones no resueltas con bind mounts, overlay u otros montajes del ámbito principal.
- Exclusión de pseudo-filesystems y sistemas virtuales.
- Ausencia de contradicciones entre configuración y topología observada.
- Compatibilidad del filesystem y del montaje con el perfil validado.

No basta con que el punto de montaje esté bajo /mnt, /media o /mnt/media, ni con que el filesystem sea extraíble.

### 5.4 Contenedores, chroot y namespaces

El proveedor debe determinar el ámbito de observación real del proceso ASP. Como mínimo, debe considerar:

- Diferencias entre /proc/self/mountinfo y /proc/1/mountinfo.
- Identidad de namespace de montaje.
- Raíz del proceso y raíz de PID 1.
- Filesystems overlay y señales de contenedor.
- Diferencias entre el entorno visible y el sistema anfitrión.

La detección de un contenedor no debe depender de un único archivo marcador o variable de entorno. Si ASP se ejecuta en un entorno aislado, solo puede clasificar con certeza el ámbito que realmente observa. No debe afirmar que ha descubierto todas las unidades del host.

## 6. Datos de aplicaciones y archivos activos

Las bases de datos, credenciales, secretos, certificados, tokens y configuraciones de aplicaciones son elegibles para aseguramiento. No deben excluirse por extensión, nombre, ubicación, sensibilidad, propietario o aplicación que los utilice.

Esta regla comprende, entre otros:

- Bases de datos locales y sus archivos auxiliares, journals, WAL y logs.
- Almacenes de credenciales, contraseñas, cookies, tokens, certificados y claves de aplicaciones.
- Configuración, preferencias, perfiles, estado y archivos de datos de aplicaciones.
- Datos de navegadores, clientes de correo, herramientas de desarrollo, máquinas virtuales y contenedores.

La regla no convierte en elegibles los archivos que la distribución necesita para arrancar, iniciar sesión o mantener funciones esenciales. La dependencia debe demostrarse como dependencia del sistema operativo, no inferirse únicamente porque el archivo sea una base de datos, una credencial o una configuración.

Si un archivo de aplicación está abierto, bloqueado o cambiando y no puede obtenerse una vista consistente, ASP-X debe aplazar su transformación y registrar el motivo. Debe permanecer pendiente de reintento; no se convierte en una exclusión permanente.

## 7. Particularidades del sistema de archivos

El perfil debe definir y probar el tratamiento de:

- ext4 y cualquier otro sistema de archivos que se declare soportado.
- Propietario, grupo, permisos, ACL, atributos extendidos y timestamps.
- Enlaces simbólicos, hard links y archivos con múltiples nombres.
- Montajes anidados, bind mounts, namespaces y límites de recorrido.
- procfs, sysfs, devtmpfs, tmpfs, cgroupfs y otros sistemas virtuales o pseudo-filesystems.
- Archivos abiertos, bloqueados, mapeados o modificados concurrentemente.
- Archivos dispersos, atributos especiales, capabilities y mecanismos de seguridad específicos.

La identidad del montaje y la identidad del archivo deben revalidarse. El dispositivo major:minor aislado no basta para distinguir todos los montajes ni para garantizar identidad persistente.

No se debe asumir que una jerarquía de directorios fija representa todas las distribuciones ni que excluir una carpeta completa es suficiente.

## 8. Detección de actividad y consistencia

El diseño técnico debe determinar mecanismos GNU/Linux soportados para identificar uso activo y obtener consistencia, considerando descriptores abiertos, bloqueos, mapeos, procesos, servicios y cambios concurrentes.

Para bases de datos y archivos de aplicaciones activos se evaluarán mecanismos de coordinación o snapshot compatibles con la aplicación y el sistema. Si no existe una garantía de consistencia verificable, el archivo se aplaza; no se transforma mediante una lectura potencialmente incoherente ni se elimina de la cobertura futura.

La existencia de un descriptor abierto no demuestra por sí sola que un archivo sea inconsistente. La decisión debe basarse en la semántica de acceso, el estado observado y las garantías reales del mecanismo de lectura/publicación.

## 9. Límites y condiciones de fallo seguro

- No montar automáticamente volúmenes, particiones EFI ni sistemas de archivos no montados.
- No modificar fstab, configuración del cargador, variables EFI, namespaces ni opciones de montaje.
- No inferir que un volumen es secundario por su punto de montaje, etiqueta o tipo de filesystem.
- No declarar inventario completo si mountinfo no puede leerse o interpretarse correctamente.
- No clasificar como secundario un volumen con relaciones de bind/overlay no resueltas.
- No tratar pseudo-filesystems como volúmenes de datos.
- No afirmar que se ha descubierto el host cuando el proceso solo observa un contenedor o namespace aislado.
- Si la topología cambia durante el descubrimiento o recorrido, detener el ámbito afectado y volver a descubrir.
- La falta de permisos no debe resolverse elevando privilegios automáticamente; se registra la limitación y se aplica UNKNOWN cuando afecte a una capacidad obligatoria.

## 10. Pruebas obligatorias del perfil

Las pruebas deben ejecutarse en máquinas virtuales, imágenes loopback y árboles desechables. Como mínimo:

1. Identificación de raíz cuando / no está en el volumen que contiene la mayoría del sistema.
2. Identificación de /boot y EFI separados y correlación con la configuración de arranque.
3. Detección de /home separado que sigue perteneciendo al entorno principal.
4. Detección de /var u otros directorios de estado montados por separado.
5. Correlación de psutil con /proc/self/mountinfo.
6. Montajes bind, anidados, compartidos y superpuestos.
7. Montajes overlay con capas identificables y no identificables.
8. Identificación de procfs, sysfs, devtmpfs, tmpfs y cgroupfs.
9. Diferencias entre namespaces del proceso y PID 1.
10. Ejecución en contenedor o chroot sin afirmar falsamente que se ha descubierto el host.
11. Identificación de homes de múltiples usuarios y cuentas resueltas mediante NSS.
12. Identificación de servicios y dependencias con rutas no convencionales.
13. Clasificación desconocida ante inventario parcial o relaciones no resueltas.
14. Volumen secundario con una dependencia inesperada del sistema o entorno de usuarios.
15. Desmontaje, sustitución y cambio de topología durante el proceso.
16. Conservación de propietario, grupo, permisos, ACL, xattrs y metadatos definidos.
17. Tratamiento de enlaces, hard links, montajes y pseudo-filesystems.
18. Detección de archivos abiertos, bloqueados, mapeados y modificados concurrentemente.
19. Aseguramiento y recuperación de bases de datos, almacenes de credenciales y configuraciones de aplicaciones de prueba.
20. Reintento de archivos aplazados tras cerrar o estabilizar la aplicación.
21. Recuperación exacta con la pareja ASP-R de la misma versión.

## 11. Datos que deben cerrarse antes de declarar compatibilidad

- Distribuciones y versiones exactas soportadas.
- Política de identificación del sistema de inicialización y del cargador de arranque.
- Estrategia para correlacionar mountinfo, psutil e identidades nativas.
- Tratamiento de Btrfs chunk allocation, LVM, RAID, dm-crypt, ZFS y otros volúmenes lógicos cuando se declaren soportados.
- Estrategia de identificación de cuentas, homes, sesiones y proveedores NSS.
- Sistemas de archivos y tipos de montaje admitidos.
- Catálogo versionado de dependencias, servicios y rutas críticas por distribución.
- Interfaces soportadas para detectar descriptores abiertos, bloqueos y archivos mapeados.
- Mecanismo de consistencia para bases de datos y aplicaciones activas.
- Metadatos POSIX/ACL/xattrs/capabilities que ASP deba preservar.
- Resultados reproducibles de toda la matriz de pruebas.

Hasta cerrar estos puntos, las dependencias del sistema operativo no verificadas deben clasificarse conservadoramente. Esta incertidumbre no autoriza a excluir bases de datos, credenciales ni configuraciones de aplicaciones como categorías.


## 12. Primera fuente ejecutable de evidencia de dependencias

`LinuxSystemDependencyProvider` correlaciona la raíz efectiva, directorios estándar del sistema, rutas de arranque existentes y homes de cuentas de usuario con los puntos de montaje del snapshot.

Cuando una ruta funcional se resuelve a un volumen observado, emite evidencia positiva `VOLUME_PRIMARY_DEPENDENCY_ASSESSED` de confianza HIGH. Esto permite clasificar ese volumen como PRIMARY.

La implementación no demuestra que los demás volúmenes sean exclusivamente de datos. No emite evidencia negativa de dependencia ni `data_only=true`. El análisis de servicios/controladores, configuración de arranque completa, almacenes de autenticación y perfiles redirigidos sigue pendiente; el resultado global permanece incompleto y los volúmenes sin evidencia positiva permanecen UNKNOWN.

El detalle de alcance y limitaciones de la implementación actual se especifica en [dependency-evidence-linux.md](dependency-evidence-linux.md). La especificación de ampliación operativa, todavía pendiente de implementación, se encuentra en [dependency-evidence-linux-operational.md](dependency-evidence-linux-operational.md).

## 13. Matriz de distribuciones y declaración de compatibilidad

Este perfil no declara soporte genérico para GNU/Linux. La selección de distribuciones, versiones, arquitecturas y configuraciones se rige por [gnu-linux-distribution-matrix.md](../gnu-linux-distribution-matrix.md).

La matriz define los estados de soporte, el descriptor de plataforma, los requisitos de cada perfil, las pruebas necesarias y el proceso de aprobación. Hasta que el propietario seleccione y apruebe una combinación concreta, su estado permanece `UNSELECTED` o el estado de trabajo que corresponda.

La ejecución de pruebas en `ubuntu-latest` no demuestra compatibilidad con todas las distribuciones. Las derivadas, versiones y arquitecturas requieren validación independiente o una justificación explícita dentro de un perfil versionado. La falta de una capacidad obligatoria mantiene la clasificación en `UNKNOWN`; no autoriza a clasificar una unidad como `SECONDARY`.

## 12. Ciclo de vida del perfil y drift

Este perfil debe identificarse mediante una versión inmutable y asociarse a un baseline técnico del entorno observado. Los cambios de distribución, kernel, libc, init, cargador, sistemas de archivos, montajes, namespaces o capacidades de evidencia deben evaluarse según la política de desviaciones; no se permite conservar una clasificación secundaria utilizando evidencia obsoleta. Véase [Ciclo de vida de perfiles y control de desviaciones](../profile-lifecycle-and-drift.md).


## 14. Evidencia operacional parcial implementada

El proveedor complementario `LinuxOperationalDependencyProvider` inspecciona configuraciones de unidades systemd disponibles en `/etc/systemd/system` y `/run/systemd/system`, extrae referencias absolutas declaradas por las unidades y correlaciona archivos de swap activos desde `/proc/swaps`. Las referencias resueltas pueden confirmar dependencia primaria del volumen que las contiene.

La implementación es de solo lectura, acotada por cantidad y tamaño de archivos, y emite únicamente evidencia positiva. Una unidad configurada no se interpreta como prueba de que su servicio esté activo. Las referencias que no pueden resolverse se registran como incidencias.

No se evalúan todavía dependencias transitivas en ejecución, inits alternativos, NSS/PAM, la cadena de arranque completa ni capas de almacenamiento. El resultado operacional permanece incompleto y ningún volumen puede clasificarse SECONDARY con esta evidencia. Véase [la especificación operacional](../dependency-evidence-linux-operational.md).

## 15. Evidencia parcial de arranque y almacenamiento implementada

`LinuxBootStorageDependencyProvider` inspecciona `/proc/cmdline`, `/etc/fstab` y `/etc/crypttab` en modo de solo lectura. Correlaciona rutas absolutas de arranque y keyfiles con montajes observados; para fstab limita la evidencia a montajes críticos y exige coincidencia entre fuente configurada y origen observado. Las referencias UUID/PARTUUID/LABEL y las capas de almacenamiento no resueltas permanecen inconclusas.

No lee contenido de keyfiles, no desbloquea ni monta dispositivos y no modifica configuración. Su resultado es siempre incompleto, no emite evidencia de datos exclusivos y no permite clasificar SECONDARY. La cobertura de EFI, cargador ejecutado, initramfs, device mapper/LVM/RAID y dependencias remotas sigue pendiente.

## 16. Evidencia parcial de identidad y autenticación implementada

`LinuxIdentityDependencyProvider` analiza `nsswitch.conf`, la enumeración de cuentas NSS, configuraciones PAM y archivos asociados a SSSD, LDAP, nslcd, Kerberos, Samba, pam_mount y automount. Correlaciona homes, directorios runtime de usuario visibles, configuraciones y estado persistente local con el volumen observado que los contiene.

La enumeración NSS utiliza la interfaz del sistema y puede consultar backends remotos configurados. La presencia de un directorio bajo `/run/user` no demuestra por sí sola que exista una sesión activa. La presencia de SSSD, LDAP, winbind o NIS se considera una dependencia no resuelta; no se interpreta la falta de respuesta como ausencia de usuarios o dependencias. El proveedor no realiza autenticaciones ni modifica cuentas o configuración.

La cobertura de módulos cargados, dependencias transitivas, políticas de grupos/privilegios, servicios activos, homes remotos y automontajes sigue incompleta. No emite evidencia de datos exclusivos ni permite clasificar SECONDARY.


## 17. Evidencia parcial de almacenamiento remoto

`LinuxRemoteStorageDependencyProvider` detecta montajes NFS/CIFS/SMB y otros filesystems de red, montajes `autofs`, referencias a mapas remotos en `/etc/auto.master` y algunas señales locales de dispositivos de bloque remotos mediante sysfs.

El proveedor solo inspecciona mountinfo, sysfs y configuración local. No establece conexiones, consulta DNS/LDAP/NIS, resuelve mapas remotos ni activa dispositivos. Emite evidencia global inconclusa y nunca declara volúmenes `SECONDARY` ni `data_only`. La correlación completa de dispositivos iSCSI/NBD/RBD/FC, interfaces, namespaces de red y dependencias de servicios queda fuera del MVP. Véase [evidencia de almacenamiento remoto GNU/Linux](../dependency-evidence-linux-remote-storage.md).


## 18. Evidencia parcial de topología de bloques implementada

`LinuxBlockTopologyDependencyProvider` correlaciona los identificadores major:minor observados en mountinfo con `/sys/dev/block`. Inspecciona relaciones de partición-padre, `slaves` y `holders`, además de metadatos acotados de dispositivos de bloque, incluyendo tamaño, tamaño de bloque lógico, device-mapper, MD RAID y loop cuando el kernel los expone.

La inspección es de solo lectura, limita profundidad y cantidad de nodos, valida que las rutas resueltas permanezcan dentro del árbol sysfs observado y vuelve a comprobar identidad, tamaño y relaciones al terminar para detectar cambios durante el recorrido.

El proveedor emite `VOLUME_BLOCK_TOPOLOGY_ASSESSED` cuando resuelve el grafo de bloque, o evidencia inconclusa ante nodos, atributos, relaciones o identidades no disponibles. Para pseudo-filesystems y tipos remotos/no-block reconocidos registra que la correlación de bloque local no aplica; esto no demuestra independencia del host ni condición exclusivamente de datos.

No lee sectores ni contenido de filesystem, no activa LVM/RAID, no desbloquea dispositivos, no monta volúmenes y no emite evidencia de ausencia de dependencia primaria ni `data_only=true`. La topología sysfs no cubre estructuras internas de filesystem, subvolúmenes Btrfs, capas overlay no resueltas, controladores/firmware ni servicios remotos. Por tanto, esta evidencia no autoriza por sí sola ningún volumen como SECONDARY. Véase [evidencia de topología de bloques GNU/Linux](../dependency-evidence-linux-block-topology.md).


## 19. Evidencia parcial de relaciones de backing OverlayFS

`LinuxOverlayStorageDependencyProvider` interpreta las opciones `lowerdir`, `upperdir`, `workdir` y `datadir` presentes en `mountinfo`. Resuelve cada ruta mediante el punto de montaje observado más específico y conserva los mount IDs y volúmenes correlacionados. La implementación respeta los escapes de delimitadores y rechaza rutas no normalizadas, asociaciones ambiguas y configuraciones upper/work incoherentes.

La evidencia `VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED` describe relaciones entre el montaje visible y los volúmenes de backing; no inventa relaciones padre-hijo en `VolumeTopology`. Un resultado completo solo confirma la cobertura de las opciones de los montajes overlay observados. No demuestra que el host esté completamente inventariado, no emite `data_only` ni autoriza volúmenes SECONDARY. El proveedor de topología de bloques solo delega la evaluación OverlayFS cuando recibe evidencia confirmada de cada montaje y el recibo global completo del proveedor dedicado; de lo contrario mantiene la clasificación inconclusa. Los volúmenes de backing siguen sujetos a evaluación independiente. Véase [evidencia de backing OverlayFS](../dependency-evidence-linux-overlay-storage.md).


## 20. Evidencia parcial de dispositivos y subvolúmenes Btrfs implementada

`LinuxBtrfsDependencyProvider` consulta la información del filesystem y del subvolumen montado mediante los ioctls de solo lectura `BTRFS_IOC_FS_INFO` y `BTRFS_IOC_GET_SUBVOL_INFO`. Correlaciona el FSID con `/sys/fs/btrfs/<FSID>/devices` y `devinfo`, identifica los dispositivos miembros mediante major:minor y comprueba el estado de presencia registrado por el kernel.

La evidencia conserva por separado la pertenencia de dispositivos al filesystem y la identidad de los subvolúmenes montados. Las relaciones `CONTAINED_IN_SUBVOLUME` y `SNAPSHOT_OF` solo se emiten cuando ambos extremos están observados. El inventario no enumera subvolúmenes no montados ni interpreta IDs de subvolumen como dispositivos.

El proveedor revalida FSID, número y tamaño de dispositivos, estado de miembros e identidad estructural de subvolúmenes. No trata un avance normal de generación de transacciones como drift topológico. La topología de bloques delega Btrfs solo cuando existe recibo completo del proveedor y consigue resolver el grafo sysfs de cada miembro.

Esta implementación no enumera la distribución de chunks DATA/METADATA/SYSTEM, perfiles RAID por clase, todos los snapshots ni qgroups. No emite `data_only`, no clasifica SECONDARY y no autoriza volúmenes. Véase [evidencia Btrfs GNU/Linux](../dependency-evidence-linux-btrfs.md).
