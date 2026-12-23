# ASP — Arquitectura del producto

## 1. Propósito

ASP es un producto compuesto por dos aplicaciones complementarias: ASP-X (ASP Executor), que asegura archivos, y ASP-R (ASP Recovery), que recupera los archivos asegurados por la pareja compatible. ASP-B (ASP Builder) es la herramienta privada que utiliza el propietario para fabricar y conservar las parejas distribuibles.

ASP coordina la selección, validación, preparación y ejecución de las operaciones. El procesamiento criptográfico de contenido se delega en la biblioteca fscryptography.

## 2. Aplicaciones y límites de responsabilidad

- **ASP-X:** identifica el conjunto de archivos autorizado, valida los parámetros efectivos y ejecuta el aseguramiento mediante fscryptography.
- **ASP-R:** identifica archivos asegurados compatibles y ejecuta su recuperación mediante fscryptography.
- **ASP-B:** aplicación privada de fabricación, ejecutada directamente desde código fuente por el propietario. Coordina la fabricación, identificación, verificación, registro, archivo y reentrega de parejas ASP-X/ASP-R. No se compila ni se distribuye.
- **fscryptography:** proporciona las operaciones criptográficas y las garantías de procesamiento de archivos. ASP no debe reimplementar esos mecanismos.
- **Capa de interfaz:** expone las modalidades de ASP-X y ASP-R sin alterar las reglas de seguridad ni el contrato de ejecución.

ASP-B no forma parte de la pareja distribuida y no interviene en el aseguramiento ni recuperación del usuario. ASP y fscryptography deben permanecer desacoplados: ASP consume la API pública de la biblioteca y no depende de sus módulos internos.

## 3. Unidad de operación

La unidad de operación es siempre el archivo. Una unidad de almacenamiento seleccionada es únicamente un ámbito de descubrimiento y procesamiento de archivos; no es un objetivo de cifrado de bloques.

ASP no debe abrir dispositivos de bloques ni modificar sectores, particiones, tablas de particiones o estructuras de sistemas de archivos en bruto. ASP-X debe clasificar las unidades seleccionadas como principal o secundarias. La principal contiene el sistema operativo y el entorno de usuarios; las secundarias contienen exclusivamente datos. ASP-X debe escanear ampliamente las unidades seleccionadas y asegurar todos los archivos elegibles, incluidos bases de datos, credenciales, secretos y configuraciones de aplicaciones, aplicando una política más amplia a las unidades secundarias. La clasificación protege dependencias esenciales del sistema operativo, no categorías de datos de aplicaciones. Windows y GNU/Linux utilizan perfiles de clasificación independientes: [Windows](profiles/windows.md) y [GNU/Linux](profiles/gnu-linux.md). ASP-R debe escanear la unidad seleccionada y detectar automáticamente los archivos asegurados, sin selección individual.

## 4. Versionado y correspondencia

ASP-X y ASP-R se fabrican y distribuyen como una pareja de la misma versión entera: v1, v2, v3, etc.

- Cada versión es una línea de producto identificable y no se presupone compatibilidad entre versiones.
- ASP-R de una versión solo recupera archivos producidos por la versión correspondiente de ASP-X.
- Cada pareja distribuida debe conservarse como artefacto inmutable para permitir la recuperación histórica.
- No se sustituirán las parejas antiguas por una única pareja más reciente.
- ASP-B y sus versiones internas no forman parte del versionado distribuible de ASP-X/ASP-R; su compatibilidad con los formatos y procesos de fabricación se controlará internamente.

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

- Interfaz y lógica de ASP-B.
- Interfaz de usuario y CLI/web de ASP-X y ASP-R.
- Resolución y validación de parámetros de ejecución.
- Descubrimiento y selección de archivos.
- Orquestación de ASP-X y ASP-R.
- Integración con fscryptography.
- Identidad de versión y copia de fabricación.
- Licenciamiento y validación local.
- Registro, progreso, cancelación y reporte.

Esta separación es conceptual; los módulos y paquetes concretos se definirán durante el diseño técnico de v1. ASP-B tendrá su propio ciclo de vida privado y no se incluirá en los artefactos distribuibles.

## 8. Fabricación de copias y ASP-B

ASP-B es la aplicación interna que ejecuta el propietario desde código fuente. No se compila, empaqueta ni entrega al usuario. Su función es coordinar la fabricación nativa de ASP-X/ASP-R, asignar una identidad única de copia, incorporar metadatos, verificar la pareja, registrar el resultado y conservar los artefactos exactos para su reentrega.

El propietario selecciona la versión y el objetivo. La fabricación efectiva de cada artefacto debe ocurrir en el sistema operativo y hardware correspondientes a su plataforma y arquitectura. ASP-B no puede declarar como nativa una fabricación cruzada. Si coordina entornos remotos, debe comprobar y registrar la identidad del entorno nativo que realizó la fabricación.

Los estados, responsabilidades, controles y pruebas de ASP-B se especifican en [builder.md](builder.md). La estructura del archivo y el registro de copias se detallan en [manufacturing.md](manufacturing.md).

## 9. Separación agnóstica y dependiente de plataforma

El núcleo agnóstico contendrá modelos normalizados, reglas de negocio, políticas, orquestación, validación común, estados, reportes e integración con la API pública de fscryptography. Los modelos normativos de intercambio —ProviderDescriptor, VolumeRecord, EntryRecord, EvidenceRecord y OperationResult— se especifican en [data-models.md](data-models.md).

Las operaciones que requieran conocimiento nativo —descubrimiento de volúmenes, identificación del sistema y entorno de usuarios, inspección de metadatos, límites del sistema de archivos y detección de actividad— quedarán encapsuladas en adaptadores y proveedores de plataforma.

El núcleo no debe importar implementaciones concretas ni distribuir condicionales de Windows o GNU/Linux por sus módulos. Las capas de adaptabilidad traducen los resultados nativos a los contratos y modelos comunes.

## 10. Mecanismo de proveedores

Las capacidades dependientes del sistema operativo se implementarán mediante proveedores con contratos explícitos. Se definen las familias StorageProvider, SystemDependencyProvider, FilesystemProvider y ActivityProvider.

Las responsabilidades, operaciones conceptuales, capacidades, errores, ciclo de vida, revalidación y pruebas de conformidad se especifican en [provider-contracts.md](provider-contracts.md). La estructura e invariantes de los modelos compartidos se mantienen centralizadas en [data-models.md](data-models.md).

Windows y GNU/Linux tendrán implementaciones independientes. La ausencia de proveedor, contrato compatible o capacidad obligatoria detiene la operación dependiente o produce una clasificación conservadora. No se permite un fallback implícito que convierta incertidumbre en elegibilidad.

La arquitectura extensible no declara soporte automático para macOS ni para otra plataforma.

## 11. Descubrimiento de almacenamiento

El descubrimiento común utilizará psutil mediante un adaptador encapsulado. psutil aporta información sobre particiones montadas, puntos de montaje, sistemas de archivos y uso disponible; no determina por sí misma si una unidad es principal o secundaria.

Los proveedores de plataforma combinan esa información con evidencia nativa y funcional para identificar la instalación del sistema operativo, el entorno de usuarios y las dependencias distribuidas entre volúmenes. El contrato y el procedimiento se detallan en [storage-discovery.md](storage-discovery.md).

## 12. Integración continua y pruebas

ASP utilizará GitHub Actions y runners nativos de Windows y GNU/Linux para validar continuamente el núcleo, los contratos, los proveedores y las aplicaciones a medida que se implementen.

La CI de ASP será independiente de las pruebas existentes de rware y no se considerará prueba de compatibilidad una ejecución en una plataforma distinta de la que implementa el proveedor. Los workflows, matrices, niveles de prueba, políticas de seguridad y criterios de aceptación se definen en [ci-testing.md](ci-testing.md).

Los cambios de código deben superar las pruebas obligatorias de su ámbito antes de considerarse validados. Los cambios documentales podrán ejecutar validaciones documentales mientras los componentes funcionales correspondientes aún no existan.

## 9. Ciclo de vida y validación de perfiles

La identidad, versionado inmutable, selección, baseline, detección de desviaciones y revalidación de perfiles se rigen por [Ciclo de vida de perfiles y control de desviaciones](profile-lifecycle-and-drift.md). La arquitectura debe mantener separada la plataforma observada del perfil validado y no permitir que un cambio de entorno amplíe automáticamente el ámbito elegible.

## 10. Compatibilidad entre componentes

La arquitectura debe resolver compatibilidad mediante identidades y versiones explícitas para parejas ASP-X/ASP-R, formatos, esquemas, contratos de proveedores, perfiles y dependencias criptográficas. La coincidencia de versión de aplicación no sustituye la validación de cada dependencia. Véase [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).



## 11. Frontera privada de fabricación

ASP-B es una aplicación interna y privada del propietario. Su código fuente, configuración, claves de firma, credenciales, herramientas auxiliares y archivo maestro de copias quedan fuera del repositorio público y de los artefactos de usuario. El proyecto público conserva únicamente los contratos, modelos compartidos y pruebas no sensibles que ASP-B consume mediante versiones exactas.

ASP-B coordina la fabricación, pero la compilación de cada objetivo debe ejecutarse en el SO y hardware nativos correspondientes. El resultado se recibe en staging privado, se verifica y se publica como una pareja indivisible. El contrato operativo y la reconciliación se definen en [ASP-B](builder.md).
