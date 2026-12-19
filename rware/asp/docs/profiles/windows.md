# ASP-X — Perfil de clasificación para Windows

## 1. Estado y alcance

Este perfil define la estructura específica de clasificación de ASP-X para Windows. Es independiente del perfil GNU/Linux y no debe reutilizar sus rutas, mecanismos de inspección ni supuestos operacionales.

**Estado:** perfil inicial en elaboración. No declara compatible ninguna versión o edición concreta de Windows hasta completar la matriz de versiones, reglas verificables y pruebas de aceptación.

El perfil se aplica exclusivamente a archivos regulares accesibles mediante el sistema de archivos. No autoriza operaciones sobre sectores, particiones ni dispositivos de bloques.

## 2. Regla de cobertura de datos de aplicaciones

Las bases de datos, credenciales, secretos, certificados, tokens y configuraciones de aplicaciones son elegibles para aseguramiento. No deben excluirse por extensión, nombre, ubicación, sensibilidad, propietario o aplicación que los utilice.

Esta regla comprende, entre otros:

- Bases de datos locales y sus archivos auxiliares, journals, WAL y logs.
- Almacenes de credenciales, contraseñas, cookies, tokens, certificados y claves de aplicaciones.
- Configuración, preferencias, perfiles, estado y archivos de datos de aplicaciones.
- Datos de navegadores, clientes de correo, herramientas de desarrollo, máquinas virtuales y contenedores.

La regla no convierte en elegibles los archivos que Windows necesita para arrancar, iniciar sesión o mantener funciones esenciales. La dependencia debe demostrarse como dependencia del sistema operativo, no inferirse únicamente porque el archivo sea una base de datos, una credencial o una configuración.

Si un archivo de aplicación está abierto, bloqueado o cambiando y no puede obtenerse una vista consistente, ASP-X debe aplazar su transformación y registrar el motivo. Debe permanecer pendiente de reintento; no se convierte en una exclusión permanente.

## 3. Dependencias de Windows que deben evaluarse

El perfil debe identificar y validar, como mínimo, las dependencias de:

- Windows Boot Manager, BCD, partición del sistema y archivos requeridos para el arranque.
- Kernel, HAL, controladores, servicios de arranque y componentes cargados durante el inicio.
- Directorios del sistema, ejecutables, bibliotecas y almacenes de componentes esenciales.
- Registro de Windows y archivos hive necesarios para el funcionamiento del sistema.
- SAM, SECURITY y almacenes equivalentes utilizados por la identidad y autenticación de Windows.
- Servicios esenciales, tareas del sistema y componentes de administración.
- Configuración de red, almacenamiento, seguridad, actualización, reparación y recuperación del sistema.
- Pagefile, hibernación, volcados y archivos especiales de estado del sistema.
- Archivos necesarios para BitLocker u otros mecanismos de desbloqueo y montaje, cuando corresponda.

La enumeración anterior define áreas de análisis, no una lista final de rutas. Las rutas, identificadores de servicio, procesos y dependencias concretas deben validarse por versión y edición.

## 4. Particularidades del sistema de archivos

El perfil debe definir y probar el tratamiento de:

- NTFS y cualquier otro sistema de archivos que se declare soportado.
- ACL, propietario, atributos, timestamps y flujos de datos alternativos (ADS).
- Reparse points, junctions, enlaces simbólicos y puntos de montaje.
- Archivos bloqueados, abiertos, mapeados o mantenidos por servicios.
- Archivos dispersos, comprimidos, cifrados por EFS o sujetos a atributos especiales.
- Volúmenes montados, puntos de montaje anidados y límites de recorrido.

No se debe asumir que una ruta conocida identifica por sí sola todos los archivos críticos ni que excluir una carpeta completa es suficiente.

## 5. Detección de actividad y consistencia

El diseño técnico debe determinar mecanismos Windows soportados para identificar uso activo y obtener consistencia, considerando bloqueos, handles abiertos, mapeos, servicios y cambios concurrentes.

Para bases de datos y archivos de aplicaciones activos se evaluarán mecanismos de coordinación o snapshot compatibles con la aplicación y el sistema. Si no existe una garantía de consistencia verificable, el archivo se aplaza; no se transforma mediante una lectura potencialmente incoherente ni se elimina de la cobertura futura.

## 6. Pruebas obligatorias del perfil

Las pruebas deben ejecutarse en máquinas virtuales y volúmenes desechables. Como mínimo:

1. Arranque en frío, reinicio, apagado e inicio de sesión.
2. Autenticación local y disponibilidad de servicios esenciales.
3. Funcionamiento de red, almacenamiento, administración, actualización y recuperación.
4. Conservación de ACL, propietario, atributos, ADS y metadatos definidos.
5. Tratamiento de reparse points, junctions, enlaces y montajes.
6. Detección de archivos bloqueados, abiertos y modificados concurrentemente.
7. Aseguramiento y recuperación de bases de datos de prueba, incluyendo sus archivos auxiliares.
8. Aseguramiento y recuperación de almacenes de credenciales y configuraciones de aplicaciones de prueba.
9. Reintento de archivos aplazados tras cerrar o estabilizar la aplicación.
10. Recuperación exacta con la pareja ASP-R de la misma versión.

## 7. Datos que deben cerrarse antes de declarar compatibilidad

- Versiones y ediciones exactas de Windows soportadas.
- Sistemas de archivos y tipos de volumen admitidos.
- Catálogo versionado de rutas, servicios, procesos y dependencias protegidas.
- Interfaces soportadas para detectar handles, bloqueos y archivos mapeados.
- Mecanismo de consistencia para bases de datos y aplicaciones activas.
- Metadatos NTFS/ACL/ADS que fscryptography o ASP deban preservar por mecanismos complementarios.
- Resultados reproducibles de toda la matriz de pruebas.

Hasta cerrar estos puntos, las dependencias del sistema operativo no verificadas deben clasificarse conservadoramente. Esta incertidumbre no autoriza a excluir bases de datos, credenciales ni configuraciones de aplicaciones como categorías.
