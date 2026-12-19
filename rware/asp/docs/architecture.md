# ASP — Arquitectura del producto

## 1. Propósito

ASP es un producto compuesto por dos aplicaciones complementarias: ASP-X (ASP Executor), que asegura archivos, y ASP-R (ASP Recovery), que recupera los archivos asegurados por la pareja compatible.

ASP coordina la selección, validación, preparación y ejecución de las operaciones. El procesamiento criptográfico de contenido se delega en la biblioteca fscryptography.

## 2. Límites de responsabilidad

- **ASP-X:** identifica el conjunto de archivos autorizado, valida los parámetros efectivos y ejecuta el aseguramiento mediante fscryptography.
- **ASP-R:** identifica archivos asegurados compatibles y ejecuta su recuperación mediante fscryptography.
- **fscryptography:** proporciona las operaciones criptográficas y las garantías de procesamiento de archivos. ASP no debe reimplementar esos mecanismos.
- **Capa de interfaz:** expone las modalidades CLI y web sin alterar las reglas de seguridad ni el contrato de ejecución.

ASP y fscryptography deben permanecer desacoplados: ASP consume la API pública de la biblioteca y no depende de sus módulos internos.

## 3. Unidad de operación

La unidad de operación es siempre el archivo. Una unidad de almacenamiento seleccionada es únicamente un ámbito de descubrimiento y procesamiento de archivos; no es un objetivo de cifrado de bloques.

ASP no debe abrir dispositivos de bloques ni modificar sectores, particiones, tablas de particiones o estructuras de sistemas de archivos en bruto. ASP-X debe clasificar las unidades seleccionadas como principal o secundarias. La principal contiene el sistema operativo y el entorno de usuarios; las secundarias contienen exclusivamente datos. ASP-X debe escanear ampliamente las unidades seleccionadas y asegurar todos los archivos elegibles, incluidos bases de datos, credenciales, secretos y configuraciones de aplicaciones, aplicando una política más amplia a las unidades secundarias. La clasificación protege dependencias esenciales del sistema operativo, no categorías de datos de aplicaciones. Windows y GNU/Linux utilizan perfiles de clasificación independientes: [Windows](profiles/windows.md) y [GNU/Linux](profiles/gnu-linux.md). ASP-R debe escanear la unidad seleccionada y detectar automáticamente los archivos asegurados, sin selección individual.

## 4. Versionado y correspondencia

ASP-X y ASP-R se fabrican y distribuyen como una pareja de la misma versión entera: v1, v2, v3, etc.

- Cada versión es una línea de producto identificable y no se presupone compatibilidad entre versiones.
- ASP-R de una versión solo recupera archivos producidos por la versión correspondiente de ASP-X.
- Cada pareja distribuida debe conservarse como artefacto inmutable para permitir la recuperación histórica.
- No se sustituirán las parejas antiguas por una única pareja más reciente.

## 5. Plataformas y artefactos previstos

| Plataforma | ASP-X | ASP-R |
| --- | --- | --- |
| Windows | aspx.exe | aspr.exe |
| GNU/Linux | aspx | aspr |
| Termux / Android | aspx.py | aspr.py |

Windows y GNU/Linux son las plataformas iniciales de validación. macOS queda fuera del soporte inicial y requerirá validación específica antes de declararse compatible.

Los artefactos se prepararán para distribución portable y autocontenida mediante un proceso de fabricación nativo. El propietario deberá realizar la fabricación de cada objetivo utilizando el sistema operativo y el hardware correspondientes a la plataforma y arquitectura de destino. Por tanto, cada combinación de plataforma y arquitectura requerirá un entorno de fabricación nativo equivalente.

PyInstaller podrá utilizarse como herramienta de empaquetado cuando corresponda, pero no elimina el requisito de fabricar en el entorno nativo del objetivo. Los artefactos de Termux/Android deberán prepararse en un entorno Termux/Android correspondiente al hardware objetivo.

## 6. Metadatos de fabricación

Los programas y los archivos procesados portarán metadatos que incluyan, como mínimo, la versión de software y la identificación de copia generada durante la fabricación.

El formato, ubicación, integridad, privacidad y procedimiento de validación de esos metadatos quedan pendientes de especificación técnica. Los metadatos de control no deben confundirse con la evidencia criptográfica de que un archivo está asegurado ni sustituir las verificaciones de fscryptography.

## 7. Componentes internos

El diseño deberá mantener separados, como mínimo, los siguientes ámbitos:

- Interfaz de usuario y CLI/web.
- Resolución y validación de parámetros de ejecución.
- Descubrimiento y selección de archivos.
- Orquestación de ASP-X y ASP-R.
- Integración con fscryptography.
- Identidad de versión y copia de fabricación.
- Licenciamiento y validación local.
- Registro, progreso, cancelación y reporte de resultados.

Esta separación es conceptual; los módulos y paquetes concretos se definirán durante el diseño técnico de v1.
## 8. Fabricación de copias

La fabricación de software distribuible se realizará mediante una herramienta interna de uso exclusivo del propietario y mediante compilación nativa. Para fabricar una pareja destinada a una plataforma y arquitectura determinadas, el propietario deberá utilizar el sistema operativo y el hardware correspondientes a ese objetivo. El propietario seleccionará la versión y el sistema producirá una pareja ASP-X/ASP-R de esa misma versión, asignándole una identificación única de copia.

La pareja fabricada se registrará en un registro interno antes de quedar disponible para entrega. El registro podrá residir en un archivo o en una base de datos NoSQL; la elección tecnológica se mantiene pendiente.

La herramienta de fabricación y el registro son componentes internos y no forman parte del software entregado al usuario. El propietario podrá distribuir la pareja producida una vez que su fabricación y registro hayan concluido correctamente.

La arquitectura deberá separar la selección de versión, la fabricación de artefactos, la asignación de identidad, el registro y la entrega, de modo que un fallo parcial no convierta artefactos incompletos en una pareja distribuible.


## 9. Separación entre componentes agnósticos y dependientes de plataforma

La arquitectura debe distinguir explícitamente los componentes agnósticos del sistema operativo y los componentes que requieren conocimiento o mecanismos específicos de una plataforma.

Los componentes agnósticos contienen reglas de negocio, modelos normalizados, orquestación, contratos, validación común, gestión de estados, informes e integración con la API pública de fscryptography. No deben contener llamadas nativas específicas de Windows o GNU/Linux ni distribuir condicionales de plataforma por todo el núcleo.

Los componentes dependientes del sistema operativo implementan las capacidades que no pueden expresarse de forma portable, incluyendo identificación de la instalación, detección de dependencias del sistema, consulta de atributos nativos, inspección de actividad, resolución de volúmenes y particularidades del sistema de archivos.

La arquitectura incorporará capas de adaptabilidad entre el núcleo y las plataformas. Estas capas exponen contratos estables y traducen los modelos y resultados específicos de cada sistema operativo a representaciones agnósticas.

## 10. Mecanismo de proveedores

Las capacidades dependientes de plataforma se implementarán mediante proveedores que cumplan contratos explícitos. Como mínimo, se prevén proveedores para descubrimiento de almacenamiento y clasificación de dependencias del sistema operativo.

Cada contrato deberá definir responsabilidades, operaciones, entradas, salidas normalizadas, errores, capacidades opcionales, versionado y condiciones de compatibilidad. El núcleo consumirá los contratos y no importará directamente las implementaciones concretas.

Las implementaciones de Windows y GNU/Linux serán independientes y deberán superar sus respectivas pruebas. La ausencia de un proveedor, una capacidad obligatoria o una versión compatible debe producir un error controlado o una clasificación conservadora; nunca debe habilitar una operación insegura por fallback implícito.

El mecanismo de proveedores deberá permitir incorporar otras plataformas sin modificar las reglas agnósticas, siempre que la nueva plataforma implemente los contratos y supere su matriz de validación. Esto no constituye por sí mismo una declaración de soporte para macOS u otra plataforma.

## 11. Descubrimiento de almacenamiento

El descubrimiento de unidades utilizará la biblioteca psutil como fuente común de información sobre particiones montadas, puntos de montaje, sistemas de archivos y datos de uso disponibles.

El acceso a psutil estará encapsulado en un adaptador. psutil no determinará por sí sola si una unidad es principal o secundaria: los proveedores de plataforma combinarán sus resultados con mecanismos nativos y evidencia funcional para identificar el sistema operativo, el entorno de usuarios y las dependencias distribuidas entre volúmenes.

El contrato, los modelos normalizados, la clasificación y las pruebas se especifican en [storage-discovery.md](storage-discovery.md).


## 12. Capas de adaptabilidad y separación multiplataforma

La arquitectura se organizará en capas para evitar que las particularidades de un sistema operativo contaminen las reglas comunes.

### 12.1 Componentes agnósticos

Pertenecen al núcleo agnóstico, entre otros:

- Modelos y estructuras normalizadas.
- Reglas de negocio y políticas funcionales.
- Resolución y validación común de parámetros.
- Orquestación de ASP-X y ASP-R.
- Gestión de estados, progreso, cancelación e informes.
- Resolución del ámbito a partir de resultados normalizados.
- Integración con la API pública de fscryptography.
- Metadatos y correspondencia de versiones/copia, en cuanto no dependan de mecanismos nativos.
- Contratos de proveedores y tratamiento común de errores.

Estos componentes no deben ejecutar llamadas nativas específicas ni contener lógica de plataforma distribuida en condicionales.

### 12.2 Componentes dependientes del sistema operativo

Se implementarán mediante adaptadores o proveedores específicos las capacidades que requieran conocimiento nativo, incluyendo:

- Descubrimiento y resolución de volúmenes.
- Identificación de la instalación del sistema operativo y del entorno de usuarios.
- Identificación de dependencias de arranque, autenticación y servicios.
- Inspección de atributos y metadatos propios del sistema de archivos.
- Detección de actividad, bloqueos y archivos abiertos cuando dependa de APIs nativas.
- Resolución de enlaces, reparse points, montajes y límites de recorrido.
- Obtención de información nativa que no esté disponible de forma portable.

Cada implementación traduce sus resultados al modelo común y declara sus capacidades. No debe modificar las reglas de negocio agnósticas.

### 12.3 Capas de adaptabilidad

La comunicación entre el núcleo y el sistema operativo seguirá este sentido:

1. El núcleo invoca un contrato agnóstico.
2. El mecanismo de resolución selecciona el proveedor compatible con la plataforma.
3. El proveedor utiliza adaptadores comunes, como el adaptador psutil, y mecanismos nativos cuando sean necesarios.
4. El proveedor traduce los resultados a modelos normalizados.
5. El núcleo valida los resultados y aplica las reglas comunes.

Las capas no deben permitir que un proveedor omita validaciones, amplíe el ámbito autorizado ni rebaje una clasificación conservadora.

## 13. Contratos y ciclo de vida de proveedores

Las capacidades dependientes de plataforma se expondrán mediante contratos explícitos. Se prevén, como mínimo, contratos independientes para:

- Descubrimiento y resolución de almacenamiento.
- Identificación de dependencias del sistema operativo.
- Inspección de características del sistema de archivos.
- Detección de actividad y mecanismos de consistencia cuando sean específicos de plataforma.

Cada contrato definirá responsabilidades, operaciones, modelos de entrada/salida, errores normalizados, capacidades obligatorias y opcionales, versionado y condiciones de compatibilidad.

Los proveedores serán implementaciones intercambiables del mismo contrato, no módulos que el núcleo invoque mediante nombres o estructuras particulares. La selección del proveedor debe comprobar la plataforma, versión y capacidades requeridas antes de iniciar operaciones.

Si no existe un proveedor compatible, falta una capacidad obligatoria o el proveedor devuelve información insuficiente, ASP debe detener la operación afectada o aplicar el resultado conservador establecido. No se permite un fallback que convierta incertidumbre en elegibilidad.

Windows y GNU/Linux tendrán proveedores independientes. Una plataforma adicional requerirá implementar los contratos, disponer de perfiles propios y superar la matriz de pruebas correspondiente; la arquitectura extensible no implica soporte automático.

## 14. Descubrimiento de almacenamiento mediante psutil

La biblioteca psutil será utilizada para el descubrimiento común de particiones montadas, puntos de montaje, sistemas de archivos y datos de uso disponibles. Su uso estará encapsulado en un adaptador común y no se expondrán tipos internos de psutil al núcleo.

psutil no decide si una unidad es principal o secundaria. El proveedor de plataforma debe combinar la información común con evidencia nativa y funcional para identificar la instalación del sistema operativo, el entorno de usuarios y las dependencias distribuidas entre volúmenes.

El contrato y las reglas detalladas se definen en [storage-discovery.md](storage-discovery.md).
