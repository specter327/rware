# ASP — Contratos de proveedores y capacidades de plataforma

## 1. Propósito

Este documento define los contratos que conectan el núcleo agnóstico de ASP con las capacidades dependientes del sistema operativo. Su objetivo es permitir implementaciones independientes para Windows y GNU/Linux sin distribuir lógica específica de plataforma por el núcleo.

Los contratos son normativos para el diseño. No constituyen todavía una API Python congelada ni declaran plataformas compatibles. Las firmas definitivas, los tipos concretos y las versiones admitidas se fijarán durante la implementación y validación de v1.

El procesamiento criptográfico permanece fuera de estos proveedores y se delega exclusivamente en la API pública de `fscryptography`.

## 2. Principios obligatorios

1. **Núcleo agnóstico:** las reglas de negocio, clasificación común, selección, orquestación y reportes no dependen de APIs nativas.
2. **Proveedor explícito:** toda capacidad nativa se obtiene mediante un contrato declarado; no se permiten llamadas nativas dispersas en el núcleo.
3. **Evidencia trazable:** una clasificación debe incluir evidencias, procedencia, estado y motivos. No basta con devolver una etiqueta.
4. **Fallo seguro:** ausencia, error, incompatibilidad o incertidumbre nunca se convierten en autorización implícita.
5. **Capacidades declaradas:** cada proveedor anuncia qué operaciones puede realizar y con qué limitaciones.
6. **Revalidación:** la identidad y las condiciones relevantes se vuelven a comprobar antes de iniciar una transformación y cuando cambie la topología.
7. **Sin autoridad ampliada:** un proveedor no puede ampliar por sí mismo el ámbito solicitado ni omitir las políticas comunes.
8. **Sin dependencia de implementación:** el núcleo no importa clases concretas ni inspecciona atributos privados del proveedor.
9. **Separación criptográfica:** los proveedores no implementan cifrado, descifrado, formatos criptográficos ni gestión de claves.
10. **Compatibilidad verificable:** la presencia de un proveedor no significa que la plataforma esté soportada; se requiere superar la matriz de pruebas correspondiente.

## 3. Capas y responsabilidades

La comunicación seguirá este flujo:

1. El núcleo solicita una operación mediante un contrato.
2. El resolvedor selecciona un proveedor compatible con la plataforma actual.
3. El proveedor utiliza adaptadores comunes —incluido el adaptador de psutil— y mecanismos nativos encapsulados.
4. El proveedor devuelve modelos normalizados, capacidades, evidencias y errores.
5. El núcleo valida el resultado y aplica la política agnóstica.
6. Antes de operar sobre archivos, el núcleo solicita la revalidación que corresponda.

El adaptador de psutil es una dependencia compartida de descubrimiento, no un proveedor de clasificación. Su API y sus tipos no se exponen al núcleo.

## 4. Familias de proveedores

Los contratos se separan por responsabilidad. Una implementación de plataforma puede reunirlos en un mismo paquete o clase interna, pero debe satisfacer cada contrato de forma independiente y declarar sus capacidades.

### 4.1 StorageProvider

Responsable del inventario, identidad y topología de unidades y volúmenes.

Operaciones conceptuales obligatorias:

- `discover()`: obtiene el inventario disponible mediante psutil y fuentes nativas.
- `inspect(volume_id)`: enriquece un volumen concreto con información nativa.
- `resolve_primary_system()`: identifica la instalación activa y los volúmenes que forman parte funcional de la unidad principal.
- `evaluate_data_volume(volume_id)`: determina si un volumen candidato contiene exclusivamente datos.
- `revalidate(volume_identity)`: confirma que la identidad y topología siguen correspondiendo al descubrimiento original.

No puede declarar un volumen secundario únicamente por letra, ruta, etiqueta, sistema de archivos o punto de montaje.

### 4.2 SystemDependencyProvider

Responsable de aportar evidencia sobre dependencias del sistema operativo y del entorno de usuarios.

Operaciones conceptuales:

- `identify_system_components(scope)`: identifica componentes funcionales de arranque, autenticación, servicios, administración, actualización y recuperación.
- `inspect_resource(path, context)`: determina si un recurso tiene una dependencia conocida o probable del sistema.
- `get_dependency_profile()`: identifica el perfil y la revisión de reglas utilizados.

El resultado no debe limitarse a una lista de rutas. Debe representar la función detectada, el tipo de dependencia, la evidencia y el nivel de certeza. Las reglas comunes deciden la categoría final del recurso.

### 4.3 FilesystemProvider

Responsable de inspeccionar las propiedades del sistema de archivos que afectan al descubrimiento y recorrido.

Operaciones conceptuales:

- `inspect_entry(path)`: obtiene el tipo real de entrada y los atributos disponibles.
- `resolve_identity(path)`: obtiene la identidad estable disponible para el recurso.
- `inspect_boundary(path)`: identifica enlaces, reparse points, montajes, bind mounts, pseudo-filesystems y otros límites.
- `enumerate_children(directory)`: enumera entradas sin seguir límites no autorizados.
- `revalidate_entry(identity)`: comprueba que la entrada mantiene su identidad y tipo.

Debe distinguir archivos regulares, directorios, enlaces, recursos especiales y tipos desconocidos. Nunca debe seguir un enlace o cruzar un límite por un comportamiento predeterminado no declarado.

### 4.4 ActivityProvider

Responsable de detectar condiciones dinámicas que impidan obtener una vista consistente de un archivo.

Operaciones conceptuales:

- `inspect_activity(path)`: consulta bloqueos, handles/descriptores abiertos, mapeos o actividad que la plataforma permita detectar.
- `assess_consistency(path, operation)`: indica si puede obtenerse una vista suficientemente estable para la operación solicitada.
- `revalidate_activity(identity)`: vuelve a comprobar las condiciones antes de transformar.

Detectar que un archivo está abierto no equivale siempre a demostrar inconsistencia; la semántica debe documentarse por plataforma. Cuando no exista garantía suficiente, el núcleo aplaza el archivo y programa su reintento. El proveedor no puede convertirlo en exclusión permanente.

## 5. Modelo común de proveedor

Todo proveedor debe exponer metadatos de identidad y compatibilidad equivalentes a:

- Identificador único del proveedor.
- Plataforma y familia de sistema operativo.
- Versión del proveedor.
- Versión del contrato implementado.
- Arquitecturas declaradas.
- Capacidades soportadas.
- Capacidades no soportadas o limitadas.
- Versión/revisión del perfil de plataforma asociado.

La identidad del proveedor y sus versiones deben quedar incluidas en el reporte de ejecución para reproducibilidad.

El proveedor no debe declararse compatible con una versión de Windows, distribución GNU/Linux o arquitectura que no haya sido validada.

## 6. Modelo de capacidades

Las capacidades se declaran individualmente, no mediante un único booleano de compatibilidad. Como mínimo se contemplan:

| Identificador conceptual | Descripción |
| --- | --- |
| `storage.enumerate` | Inventario de volúmenes y montajes |
| `storage.identity` | Identidad de volumen y revalidación |
| `storage.primary-system` | Identificación de instalación y ámbito principal |
| `storage.data-volume` | Validación de volumen exclusivamente de datos |
| `system.dependencies` | Identificación de dependencias del sistema |
| `filesystem.entry-type` | Identificación del tipo real de entrada |
| `filesystem.identity` | Identidad de archivo/directorio |
| `filesystem.boundaries` | Detección de límites, enlaces y montajes |
| `filesystem.metadata` | Lectura de metadatos admitidos |
| `activity.open-state` | Detección de archivos abiertos o en uso |
| `activity.consistency` | Evaluación de estabilidad para transformación |

Cada capacidad debe indicar si es obligatoria u opcional para el perfil y la operación. Una capacidad opcional ausente puede limitar la cobertura o producir una clasificación conservadora; una capacidad obligatoria ausente impide ejecutar la operación que depende de ella.

No se permite sustituir una capacidad ausente por una aproximación no validada ni elevar la certeza de un resultado.

## 7. Modelos de resultado normalizados

Los modelos de intercambio son normativos y se definen en [data-models.md](data-models.md). Ese documento fija los campos, enumeraciones, invariantes, relaciones, serialización y criterios de aceptación de:

- `ProviderDescriptor`: identidad, plataforma, arquitectura, versión de contrato, perfil y capacidades declaradas.
- `VolumeRecord`: identidad y topología de volumen, puntos de acceso, sistema de archivos, rol funcional y evidencias.
- `EntryRecord`: identidad y metadatos de entrada, tipo, límites, estado de inspección y clasificación.
- `EvidenceRecord`: observación, resultado, certeza, procedencia, perfil y limitaciones.
- `OperationResult`: estado, decisión de continuidad, registros asociados, incidencias y resumen reconciliable.

Los proveedores producen observaciones y modelos normalizados; el núcleo conserva la responsabilidad de aplicar las políticas y decidir la clasificación. Ningún proveedor puede asignar por sí solo `ELIGIBLE` ni autorizar `SECONDARY` sin satisfacer los invariantes de los modelos.

Este documento define cuándo y cómo los proveedores producen esos registros. [data-models.md](data-models.md) es la referencia única para la estructura detallada, evitando definiciones divergentes entre contratos.

## 8. Errores y resultados parciales

Los proveedores deben traducir errores nativos a códigos comunes, conservando el detalle técnico original en el registro cuando sea seguro.

Como mínimo, deben distinguirse:

- Proveedor o capacidad no disponible.
- Versión de contrato incompatible.
- Permiso denegado.
- Recurso inexistente o desconectado.
- Identidad no verificable.
- Topología modificada.
- Resultado incompleto.
- Tipo de entrada no soportado.
- Recurso ocupado o inestable.
- Error nativo no clasificado.

Un inventario parcial debe marcarse explícitamente como parcial. ASP no puede presentar un descubrimiento parcial como inventario exhaustivo ni iniciar una operación que requiera cobertura completa basándose en él.

Los errores no recuperables detienen el ámbito afectado. Los errores recuperables pueden producir aplazamiento y reintento, sin ocultarse en el reporte.

## 9. Resolución, selección y ciclo de vida

El resolvedor de proveedores debe:

1. Detectar la plataforma y arquitectura en ejecución.
2. Localizar implementaciones registradas para esa plataforma.
3. Validar versión del contrato y perfil requerido.
4. Comprobar las capacidades obligatorias para la operación.
5. Instanciar el proveedor y ejecutar su inicialización.
6. Obtener y registrar su descriptor.
7. Liberar recursos al finalizar o ante fallo.

No se permite seleccionar un proveedor solo porque su módulo pueda importarse. La selección requiere compatibilidad explícita.

Los proveedores no deben mantener estado global mutable compartido entre ejecuciones. Los recursos nativos abiertos deben tener ciclo de vida definido y liberarse de forma determinista.

Si la inicialización falla, la operación dependiente no comienza. No se cambia silenciosamente a otro proveedor salvo que el resolvedor pueda demostrar que el proveedor alternativo satisface el mismo contrato, perfil y capacidades requeridas; el cambio debe registrarse.

## 10. Revalidación y condiciones de carrera

El descubrimiento no concede autorización permanente sobre una ruta. Antes de transformar un archivo, ASP debe confirmar como mínimo:

- Que el volumen sigue siendo el mismo.
- Que la ruta continúa dentro del ámbito autorizado.
- Que el tipo e identidad de la entrada no han cambiado.
- Que no se ha cruzado un límite de montaje o enlace no permitido.
- Que las condiciones de actividad y consistencia siguen siendo aceptables.
- Que el archivo no ha cambiado de forma incompatible desde su inspección.

Si la identidad o topología no puede verificarse, el recurso se clasifica como desconocido o error y no se transforma. Si cambia el volumen, se detiene el ámbito afectado y se requiere un nuevo descubrimiento.

## 11. Reglas por tipo de unidad

La política funcional de unidad principal/secundaria se mantiene en el núcleo, utilizando evidencia del proveedor:

- **Principal:** contiene el sistema operativo y el entorno de usuarios, incluso si sus dependencias están distribuidas en varios volúmenes. Se aplica clasificación estricta de dependencias.
- **Secundaria:** contiene exclusivamente datos. Solo después de validar esa condición se aplica la política amplia de elegibilidad.
- **Desconocida/contradictoria:** nunca recibe automáticamente la política de secundaria.

Si un volumen candidato a secundario contiene componentes del sistema operativo, arranque o entorno de usuarios, el proveedor debe reportar la contradicción y aportar evidencia para proteger los recursos afectados.

La clasificación no se basa en constantes como `C:\\`, `E:\\`, `/` o `/mnt/media/*`. Son ejemplos dependientes de configuración.

## 12. Aplicación a ASP-X y ASP-R

### ASP-X

Antes de asegurar archivos necesita, según el perfil:

- Inventario completo de los ámbitos seleccionados.
- Identidad y clasificación funcional de cada volumen.
- Detección de dependencias del sistema operativo.
- Inspección de tipos y límites del sistema de archivos.
- Evaluación de actividad y consistencia.
- Revalidación inmediatamente anterior a la transformación.

La ausencia de una capacidad obligatoria impide asegurar el ámbito afectado.

### ASP-R

Debe descubrir el ámbito indicado, recorrerlo con límites seguros e identificar candidatos a recuperación. La detección por sufijo o metadatos es solo una preselección; la condición de archivo asegurado debe verificarse mediante fscryptography.

ASP-R también debe revalidar identidad, tipo y actividad antes de recuperar. La falta de capacidades de clasificación del sistema operativo no debe impedir la recuperación de datos de usuario, pero nunca autoriza a atravesar límites no validados ni a modificar archivos ajenos al ámbito.

ASP-R no depende de que exista una licencia vigente ni de consultar el registro privado de fabricación.

## 13. Diferencias de plataforma

Windows y GNU/Linux implementarán los mismos contratos, pero pueden declarar capacidades diferentes según sus APIs, sistemas de archivos y límites técnicos.

Los perfiles de plataforma definirán:

- Capacidades obligatorias y opcionales.
- Mecanismos nativos admitidos.
- Semántica de cada evidencia.
- Errores específicos y su traducción.
- Tipos de sistema de archivos y entradas admitidos.
- Matriz de pruebas y limitaciones conocidas.

No se trasladarán supuestos de Windows a GNU/Linux ni viceversa. macOS y otras plataformas requieren implementación, perfil y validación propios antes de ser consideradas compatibles.

## 14. Pruebas de conformidad de proveedores

Cada proveedor debe superar pruebas comunes y pruebas específicas de plataforma.

Pruebas comunes mínimas:

1. Cumplimiento de la versión de contrato.
2. Descriptor de proveedor completo y coherente.
3. Declaración correcta de capacidades.
4. Resultados normalizados sin tipos nativos filtrados al núcleo.
5. Representación explícita de errores y resultados parciales.
6. Revalidación ante desmontaje, sustitución o cambio de identidad.
7. Detección de límites y rechazo de cruces no autorizados.
8. Clasificación conservadora ante evidencia insuficiente o contradictoria.
9. Liberación de recursos ante éxito, error y cancelación.
10. Reproducibilidad de los resultados y trazabilidad de evidencias.

Las pruebas de conformidad no sustituyen las pruebas funcionales de ASP-X/ASP-R ni las pruebas de continuidad del sistema operativo.

## 15. Criterios de madurez documental y MVP

No se iniciará el MVP operativo hasta que estén definidos y revisados:

- Los modelos normalizados de volumen, entrada, evidencia y resultado.
- Las capacidades obligatorias para el primer objetivo de prueba.
- La semántica de clasificación principal/secundaria/desconocida.
- Los límites del recorrido y la revalidación de identidad.
- El tratamiento de errores, resultados parciales y recursos desconocidos.
- El alcance explícito de lo que el MVP puede y no puede modificar.

Una vez alcanzada esa madurez, el primer MVP será deliberadamente de solo lectura:

1. Detectará plataforma y proveedor disponible.
2. Enumerará unidades mediante psutil y enriquecerá datos mediante el proveedor.
3. Identificará candidatos a unidad principal/secundaria/desconocida con evidencias.
4. Permitirá recorrer un árbol de prueba expresamente indicado, sin cruzar límites no autorizados.
5. Clasificará entradas y generará un reporte estructurado.
6. No cifrará, descifrará, renombrará ni eliminará archivos.
7. No operará sobre unidades reales de forma automática ni tendrá privilegios elevados como requisito.

La siguiente etapa añadirá pruebas de revalidación y actividad. La integración con fscryptography y cualquier transformación real se habilitarán únicamente después de validar los resultados del MVP de solo lectura en entornos desechables.

El MVP es una herramienta de validación del diseño y no constituye una versión distribuible ni una declaración de compatibilidad de ASP.


## 11. Contrato ejecutable de descubrimiento de almacenamiento

La primera implementación concreta se encuentra en `rware/asp/providers/storage.py`:

- `StorageDiscoveryProvider.discover()` devuelve un `StorageSnapshot` inmutable.
- `VolumeObservation` conserva identidad nativa, puntos de acceso, filesystem, relaciones de montaje, estado, rol y limitaciones.
- `MountObservation` conserva cada montaje nativo sin fusionar registros que compartan identidad de dispositivo.
- `LinuxStorageProvider` y `WindowsStorageProvider` encapsulan las fuentes nativas.
- El proveedor no asigna PRIMARY ni SECONDARY. La clasificación sigue perteneciendo al núcleo y requiere evidencias del perfil de plataforma.
- Este contrato de descubrimiento no sustituye `InventoryProvider`; ambos cubren fases distintas.


## 16. Primera implementación de evidencia de dependencias GNU/Linux

`LinuxSystemDependencyProvider` implementa una parte limitada de `SystemDependencyProvider`: aporta evidencia positiva de que un volumen aloja rutas del sistema activo o homes de usuarios. No declara que un volumen sea exclusivamente de datos, no emite evidencia negativa y no sustituye la inspección de servicios, arranque o perfiles remotos.

La cobertura parcial se representa mediante incidencias y evidencia de ejecución inconclusa. La política del núcleo continúa siendo responsable de asignar PRIMARY/SECONDARY/UNKNOWN.

## 11. Versionado y compatibilidad

La versión de ASP debe fijar explícitamente las versiones de contrato, proveedores, capacidades y perfiles que acepta. No se permite compatibilidad aproximada ni negociación implícita entre contratos. La matriz y los rechazos obligatorios se definen en [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).
