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

## 9. Separación agnóstica y dependiente de plataforma

El núcleo agnóstico contendrá modelos normalizados, reglas de negocio, políticas, orquestación, validación común, estados, reportes e integración con la API pública de fscryptography.

Las operaciones que requieran conocimiento nativo —descubrimiento de volúmenes, identificación del sistema y entorno de usuarios, inspección de metadatos, límites del sistema de archivos y detección de actividad— quedarán encapsuladas en adaptadores y proveedores de plataforma.

El núcleo no debe importar implementaciones concretas ni distribuir condicionales de Windows o GNU/Linux por sus módulos. Las capas de adaptabilidad traducen los resultados nativos a los contratos y modelos comunes.

## 10. Mecanismo de proveedores

Las capacidades dependientes del sistema operativo se implementarán mediante proveedores con contratos explícitos. Se definen las familias StorageProvider, SystemDependencyProvider, FilesystemProvider y ActivityProvider.

Las responsabilidades, operaciones conceptuales, modelos normalizados, capacidades, errores, ciclo de vida, revalidación y pruebas de conformidad se especifican en [provider-contracts.md](provider-contracts.md).

Windows y GNU/Linux tendrán implementaciones independientes. La ausencia de proveedor, contrato compatible o capacidad obligatoria detiene la operación dependiente o produce una clasificación conservadora. No se permite un fallback implícito que convierta incertidumbre en elegibilidad.

La arquitectura extensible no declara soporte automático para macOS ni para otra plataforma.

## 11. Descubrimiento de almacenamiento

El descubrimiento común utilizará psutil mediante un adaptador encapsulado. psutil aporta información sobre particiones montadas, puntos de montaje, sistemas de archivos y uso disponible; no determina por sí misma si una unidad es principal o secundaria.

Los proveedores de plataforma combinan esa información con evidencia nativa y funcional para identificar la instalación del sistema operativo, el entorno de usuarios y las dependencias distribuidas entre volúmenes. El contrato y el procedimiento se detallan en [storage-discovery.md](storage-discovery.md).
