# ASP — Reglas del proyecto

Este documento establece reglas obligatorias para el diseño, fabricación, distribución y operación de ASP (ASP-X y ASP-R).

## 1. Metadatos obligatorios

Los programas y los archivos con los que operan deberán portar metadatos. Entre otros, estos metadatos incluirán:

- **Versión del software:** identifica la versión exacta de ASP asociada al programa o al archivo.
- **Identificación de copia:** identificador único de la copia o instancia de fabricación a la que pertenece.

> Los metadatos de fabricación se generan durante la fabricación de la copia y se utilizan para control interno.

Los metadatos deberán permitir identificar de forma inequívoca la versión y la copia correspondiente. Su formato, ubicación y mecanismos de validación se definirán en el diseño técnico, manteniendo esta obligación como requisito.

## 2. Protección del código fuente y distribución

**Al usuario NUNCA se le entregará el código fuente.** El código fuente será privativo, cerrado y protegido. Únicamente se entregará el software distribuible y utilizable.

La distribución al usuario se limitará a los artefactos ejecutables o paquetes de uso previstos para su plataforma. Los repositorios de desarrollo y fabricación no forman parte de la distribución.

## 3. Control de acceso a repositorios

**El propietario será el único con acceso al repositorio de aplicaciones, versiones y software de fabricación de copias.**

Este control comprende, como mínimo:

- El código fuente de ASP-X y ASP-R.
- El historial y las ramas que contengan versiones de desarrollo o distribución.
- Los componentes, herramientas y procedimientos internos utilizados para fabricar las copias.
- Los recursos internos de gestión de versiones e identificación de copias.

El acceso de los usuarios finales se limita a los artefactos distribuibles que les correspondan.

## 4. Alcance de las operaciones sobre recursos

ASP trabajará exclusivamente a nivel de **archivos**, utilizando `fscryptography` para las operaciones criptográficas.

Queda fuera del alcance de ASP operar directamente sobre:

- Sectores físicos o lógicos de almacenamiento.
- Discos completos como dispositivos de bloques.
- Particiones, tablas de particiones o sistemas de archivos en bruto.
- Otros recursos de almacenamiento de nivel inferior al archivo.

La selección de una unidad de almacenamiento únicamente delimita el conjunto de archivos que ASP podrá examinar y procesar. Cada unidad deberá clasificarse como **principal** o **secundaria** antes de operar. La unidad principal contiene el sistema operativo y el entorno de usuarios; las unidades secundarias contienen exclusivamente datos. Esta distinción determina el nivel de protección aplicado: la unidad principal requiere clasificación estricta de dependencias del sistema operativo, mientras que las secundarias admiten una política de aseguramiento más amplia por no alojar el sistema operativo. La clasificación debe validarse y no inferirse únicamente por una letra, ruta o punto de montaje. No autoriza operaciones de cifrado sobre la estructura de la unidad ni sobre sus sectores.

ASP-X deberá escanear de forma amplia los archivos de las unidades seleccionadas y asegurar todos los que resulten elegibles conforme al tipo de unidad. En la principal aplicará la protección estricta del sistema operativo y del entorno de usuarios; en las secundarias, al ser unidades exclusivamente de datos, aplicará una política más amplia, manteniendo las salvaguardas de consistencia, integridad y límites del sistema de archivos. Se excluirán o protegerán los archivos cuya transformación pueda comprometer el arranque, la estabilidad o las funciones esenciales del sistema. ASP-R escaneará la unidad seleccionada y detectará automáticamente los archivos asegurados, sin exigir selección individual. Ambas aplicaciones respetarán los límites del sistema de archivos.

## 5. Relación entre ASP-X y ASP-R

ASP se compone de dos aplicaciones distribuibles:

- **ASP-X (ASP Executor):** escanea las unidades seleccionadas y asegura automáticamente todos los archivos elegibles, protegiendo los componentes necesarios para mantener operativo el sistema operativo. Su interfaz será CLI o ejecución sin interfaz.
- **ASP-R (ASP Recovery):** escanea las unidades seleccionadas, detecta automáticamente los archivos asegurados y los recupera sin selección individual. Ofrece CLI y WebGUI.

ASP-X requiere una licencia vigente. ASP-R puede recuperar archivos aunque la licencia de ASP-X haya expirado; la recuperación sigue requiriendo la clave criptográfica correcta y una versión compatible.

Ambas aplicaciones constituyen una pareja de la misma versión exacta. La versión de ASP-R debe corresponder exactamente con la versión de ASP-X que generó los archivos que se van a recuperar.

No se presupone compatibilidad entre versiones distintas. Cada pareja distribuida deberá conservar su correspondencia y sus identificadores de versión.

## 6. Dependencia criptográfica

ASP delegará el procesamiento criptográfico de archivos en `fscryptography`. ASP no deberá duplicar ni implementar por su cuenta los mecanismos criptográficos que correspondan a esa biblioteca.

La integración deberá respetar el contrato público y las garantías de seguridad de la versión de `fscryptography` adoptada por el proyecto.

## 7. Fabricación y registro de copias

La fabricación de copias distribuibles será una actividad exclusiva del propietario y deberá realizarse mediante **compilación nativa**. Para cada plataforma y arquitectura de hardware objetivo, el propietario deberá utilizar el sistema operativo y el hardware correspondientes a ese objetivo. El entorno de fabricación deberá coincidir con la plataforma y arquitectura para las que se produce el artefacto; no se considerará equivalente fabricar en un entorno distinto.

 El propietario utilizará el software interno de fabricación, seleccionará la versión que desea producir y obtendrá una pareja de copias ASP-X y ASP-R de esa misma versión.

Cada pareja fabricada deberá contar con una identificación única de copia, compartida o vinculada de forma inequívoca entre sus dos artefactos. La creación de cada pareja deberá registrarse en un registro interno de fabricación, que podrá implementarse como archivo o base de datos NoSQL.

Una vez fabricada y registrada correctamente, la pareja podrá ser entregada por el propietario al usuario. El registro, el software de fabricación y sus recursos internos no se entregarán al usuario.

El formato del registro, su tecnología definitiva y el esquema de identificación se especificarán en el diseño técnico.


## 8. Archivo obligatorio de copias fabricadas

Cada copia fabricada por el propietario debe conservarse en un archivo interno organizado por su identificación única, bajo una estructura de carpetas equivalente a:

```text
/copy/<copy_id>/apps/...
```

El archivo debe almacenar el software exacto producido y distribuido, incluyendo la pareja ASP-X/ASP-R y los metadatos necesarios para identificarla. Su finalidad es permitir al propietario volver a entregar al usuario la misma copia si este pierde sus archivos.

Las copias archivadas son inmutables: no deben sustituirse por reconstrucciones posteriores ni mezclarse con artefactos de otra identificación. El archivo es privado, no se distribuye al usuario y solo puede ser utilizado por el propietario o procesos internos autorizados.

## 12. Compatibilidad estricta entre versiones

ASP-X y ASP-R se distribuyen como pareja de la misma versión entera exacta. No se asumen rangos, negociación ni compatibilidad automática entre versiones. Los formatos, esquemas, proveedores, perfiles y dependencias criptográficas deben estar fijados y validados por versión. ASP-R conserva la recuperación histórica mediante la pareja exacta correspondiente, sin depender de la licencia vigente de ASP-X. Véase [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).
