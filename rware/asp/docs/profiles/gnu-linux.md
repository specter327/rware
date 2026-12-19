# ASP-X — Perfil de clasificación para GNU/Linux

## 1. Estado y alcance

Este perfil define la estructura específica de clasificación de ASP-X para GNU/Linux. Es independiente del perfil Windows y no debe reutilizar sus rutas, mecanismos de inspección ni supuestos operacionales.

**Estado:** perfil inicial en elaboración. No declara compatible ninguna distribución, versión o configuración concreta hasta completar la matriz de sistemas, reglas verificables y pruebas de aceptación.

El perfil se aplica exclusivamente a archivos regulares accesibles mediante el sistema de archivos. No autoriza operaciones sobre sectores, particiones ni dispositivos de bloques.

## 2. Tipos de unidad en GNU/Linux

### 2.1 Unidad principal

La unidad principal contiene el sistema operativo y el entorno de usuarios. `/` es el ejemplo habitual. El perfil debe identificar la raíz efectiva y sus dependencias, teniendo en cuenta que `/boot`, `/boot/efi`, `/home`, `/var` u otros directorios pueden residir en sistemas de archivos separados montados en el árbol raíz. Una separación física o un montaje independiente no convierte automáticamente esos recursos en unidades secundarias de datos.

La clasificación debe considerar el papel funcional de cada sistema de archivos y sus dependencias del sistema operativo y del entorno de usuarios, no solo el punto de montaje.

### 2.2 Unidades secundarias

Las unidades secundarias contienen exclusivamente datos. Un ejemplo habitual son volúmenes montados bajo `/mnt/media/*`, pero el prefijo de montaje no demuestra por sí solo que el volumen sea secundario ni que contenga únicamente datos.

Antes de aplicar la política amplia, ASP-X debe verificar que el volumen no contiene el sistema operativo, componentes de arranque ni el entorno de usuarios. Si se detectan dependencias del sistema, estas deben protegerse y la contradicción debe registrarse. En una unidad secundaria validada como exclusivamente de datos, los archivos regulares de datos son elegibles de forma amplia, manteniendo las comprobaciones de consistencia, actividad, integridad y límites de montaje.

## 3. Regla de cobertura de datos de aplicaciones

Las bases de datos, credenciales, secretos, certificados, tokens y configuraciones de aplicaciones son elegibles para aseguramiento. No deben excluirse por extensión, nombre, ubicación, sensibilidad, propietario o aplicación que los utilice.

Esta regla comprende, entre otros:

- Bases de datos locales y sus archivos auxiliares, journals, WAL y logs.
- Almacenes de credenciales, contraseñas, cookies, tokens, certificados y claves de aplicaciones.
- Configuración, preferencias, perfiles, estado y archivos de datos de aplicaciones.
- Datos de navegadores, clientes de correo, herramientas de desarrollo, máquinas virtuales y contenedores.

La regla no convierte en elegibles los archivos que la distribución necesita para arrancar, iniciar sesión o mantener funciones esenciales. La dependencia debe demostrarse como dependencia del sistema operativo, no inferirse únicamente porque el archivo sea una base de datos, una credencial o una configuración.

Si un archivo de aplicación está abierto, bloqueado o cambiando y no puede obtenerse una vista consistente, ASP-X debe aplazar su transformación y registrar el motivo. Debe permanecer pendiente de reintento; no se convierte en una exclusión permanente.

## 4. Dependencias de GNU/Linux que deben evaluarse

El perfil debe identificar y validar, como mínimo, las dependencias de:

- Firmware/EFI, cargador de arranque, configuración de arranque, kernel e initramfs.
- Sistemas virtuales y pseudo-filesystems, incluidos procfs, sysfs, devtmpfs y tmpfs utilizados por el sistema.
- Ejecutables, bibliotecas, módulos y configuración esenciales de la distribución.
- Identidad, autenticación, cuentas, grupos, credenciales y políticas propias del sistema.
- Servicios esenciales, unidades, tareas programadas y componentes de inicialización.
- Configuración de red, almacenamiento, montaje, seguridad, auditoría, actualización y recuperación.
- Bases de datos de paquetes y estado de instalación/actualización.
- Datos de estado que los servicios esenciales necesiten para funcionar.
- Swap, hibernación, volcados y otros archivos especiales de estado del sistema.

La enumeración anterior define áreas de análisis, no una lista final de rutas. Las rutas, unidades de servicio, procesos y dependencias concretas deben validarse por distribución, versión y configuración.

## 5. Particularidades del sistema de archivos

El perfil debe definir y probar el tratamiento de:

- ext4 y cualquier otro sistema de archivos que se declare soportado.
- Propietario, grupo, permisos, ACL, atributos extendidos y timestamps.
- Enlaces simbólicos, hard links y archivos con múltiples nombres.
- Montajes anidados, bind mounts, namespaces y límites de recorrido.
- procfs, sysfs, devtmpfs, tmpfs y otros sistemas virtuales o pseudo-filesystems.
- Archivos abiertos, bloqueados, mapeados o modificados concurrentemente.
- Archivos dispersos, atributos especiales, capacidades y mecanismos de seguridad específicos.

No se debe asumir que una jerarquía de directorios fija representa todas las distribuciones ni que excluir una carpeta completa es suficiente.

## 6. Detección de actividad y consistencia

El diseño técnico debe determinar mecanismos GNU/Linux soportados para identificar uso activo y obtener consistencia, considerando descriptores abiertos, bloqueos, mapeos, procesos, servicios y cambios concurrentes.

Para bases de datos y archivos de aplicaciones activos se evaluarán mecanismos de coordinación o snapshot compatibles con la aplicación y el sistema. Si no existe una garantía de consistencia verificable, el archivo se aplaza; no se transforma mediante una lectura potencialmente incoherente ni se elimina de la cobertura futura.

## 7. Pruebas obligatorias del perfil

Las pruebas deben ejecutarse en máquinas virtuales, imágenes loopback y árboles desechables. Como mínimo:

1. Arranque en frío, reinicio, apagado e inicio de sesión.
2. Autenticación local y disponibilidad de servicios esenciales.
3. Funcionamiento de red, almacenamiento, administración, actualización y recuperación.
4. Conservación de propietario, grupo, permisos, ACL, atributos extendidos y metadatos definidos.
5. Tratamiento de enlaces, hard links, montajes, namespaces y pseudo-filesystems.
6. Detección de archivos abiertos, bloqueados, mapeados y modificados concurrentemente.
7. Aseguramiento y recuperación de bases de datos de prueba, incluyendo sus archivos auxiliares.
8. Aseguramiento y recuperación de almacenes de credenciales y configuraciones de aplicaciones de prueba.
9. Reintento de archivos aplazados tras cerrar o estabilizar la aplicación.
10. Recuperación exacta con la pareja ASP-R de la misma versión.

## 8. Datos que deben cerrarse antes de declarar compatibilidad

- Distribuciones y versiones exactas soportadas.
- Método para identificar la raíz del sistema, los sistemas de archivos que forman parte del entorno principal y validar los montajes secundarios exclusivamente de datos.
- Sistemas de archivos y tipos de volumen admitidos.
- Catálogo versionado de rutas, servicios, procesos y dependencias protegidas.
- Interfaces soportadas para detectar descriptores abiertos, bloqueos y archivos mapeados.
- Mecanismo de consistencia para bases de datos y aplicaciones activas.
- Metadatos POSIX/ACL/xattrs/capabilities que ASP deba preservar.
- Resultados reproducibles de toda la matriz de pruebas.

Hasta cerrar estos puntos, las dependencias del sistema operativo no verificadas deben clasificarse conservadoramente. Esta incertidumbre no autoriza a excluir bases de datos, credenciales ni configuraciones de aplicaciones como categorías.
