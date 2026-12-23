# ASP — Modelos de datos normalizados

## 1. Propósito y alcance

Este documento fija el contrato semántico de los modelos que intercambian el núcleo agnóstico de ASP, los proveedores de plataforma, el inventario, la clasificación y el orquestador.

Los modelos son independientes de Windows y GNU/Linux. Los proveedores traducen sus resultados nativos a estos modelos; el núcleo no recibe objetos de psutil, estructuras Win32, objetos de /proc ni tipos específicos de un sistema de archivos.

Este contrato es normativo para el diseño del MVP. No congela todavía nombres de módulos, firmas Python ni una API pública distribuida. Esos detalles se concretarán al implementar v1 sin alterar la semántica aquí definida.

El MVP será de solo lectura: descubrirá unidades, recorrerá únicamente los ámbitos autorizados, inspeccionará metadatos, clasificará entradas y producirá un informe. No cifrará, descifrará, renombrará, eliminará ni modificará archivos.

## 2. Reglas generales

1. Todos los registros pertenecen a una ejecución identificada por `run_id`.
2. Los identificadores internos (`volume_id`, `entry_id`, `evidence_id`) son únicos dentro de esa ejecución. No se presentan como identidades persistentes entre ejecuciones.
3. La identidad nativa se conserva como dato opaco y tipado por el proveedor. El núcleo no interpreta su formato.
4. Una ruta es un localizador de acceso, no una identidad estable. Toda operación posterior debe revalidar identidad, volumen y ámbito.
5. Los datos no disponibles se representan explícitamente como desconocidos o ausentes. No se inventan valores ni se sustituyen por inferencias silenciosas.
6. Los modelos conservan por separado observación, estado de inspección, clasificación y autorización para continuar.
7. Los resultados parciales nunca se convierten en resultados completos por agregación.
8. Los errores nativos se normalizan sin perder el código y detalle originales cuando sea seguro registrarlos.
9. Los registros no contienen contenido de archivos, claves criptográficas, credenciales, tokens ni secretos.
10. Los tiempos se expresan como instantes UTC con zona horaria. La serialización deberá utilizar ISO 8601.
11. Los modelos deben poder serializarse a JSON sin incluir objetos nativos, descriptores abiertos, excepciones vivas ni referencias a memoria.
12. La clasificación y los motivos se expresan mediante códigos estables, no mediante texto localizado.

## 3. Enumeraciones comunes

### 3.1 Estado de inspección

`InspectionStatus`:

- `COMPLETE`: se completaron las comprobaciones requeridas para ese registro.
- `PARTIAL`: existe información válida, pero faltan comprobaciones o metadatos.
- `INACCESSIBLE`: no se pudo acceder al recurso.
- `DISCONNECTED`: el recurso desapareció o se desconectó.
- `UNSUPPORTED`: el proveedor no admite el tipo o característica necesaria.
- `ERROR`: ocurrió un error que impide confiar en el resultado.

### 3.2 Rol funcional de volumen

`VolumeRole`:

- `PRIMARY`: forma parte funcional del entorno principal, que incluye sistema operativo y entorno de usuarios.
- `SECONDARY`: se ha demostrado, conforme al perfil aplicable, que contiene exclusivamente datos.
- `UNKNOWN`: no existe evidencia suficiente, completa y coherente para asignar uno de los roles anteriores.

Un volumen puede estar físicamente separado y seguir siendo parte funcional de PRIMARY. El rol no se deduce de letra, ruta, etiqueta o punto de montaje.

### 3.3 Tipo de entrada

`EntryType`:

- `REGULAR_FILE`
- `DIRECTORY`
- `SYMBOLIC_LINK`
- `REPARSE_POINT`
- `SPECIAL`
- `UNKNOWN`

Un tipo nativo no representable se traduce a `SPECIAL` o `UNKNOWN`, conservando el dato de origen en el descriptor opaco del proveedor cuando sea necesario.

### 3.4 Clasificación de entrada

`EntryClassification`:

- `ELIGIBLE`
- `PROTECTED`
- `ACTIVE`
- `UNSUPPORTED`
- `UNKNOWN`
- `ERROR`

Estas categorías conservan la semántica definida en `classification-policy.md`. Los modelos no deciden por sí solos la política: almacenan el resultado emitido por el clasificador común.

### 3.5 Certeza y resultado de evidencia

`EvidenceConfidence`:

- `HIGH`
- `MEDIUM`
- `LOW`
- `UNASSESSED`

`EvidenceOutcome`:

- `CONFIRMED`
- `REFUTED`
- `INCONCLUSIVE`
- `ERROR`

Certeza y resultado son dimensiones distintas. Una evidencia puede ser de baja certeza y confirmar una observación limitada; una evidencia de alta certeza puede refutar una hipótesis. Ninguna puntuación agregada puede neutralizar una dependencia crítica confirmada.

### 3.6 Resultado de operación

`OperationStatus`:

- `SUCCESS`
- `PARTIAL`
- `UNAVAILABLE`
- `CANCELLED`
- `ERROR`

`ContinuationDecision`:

- `CONTINUE`: las condiciones requeridas para la siguiente fase se han satisfecho.
- `STOP`: no se autoriza continuar en el ámbito afectado.
- `REDISCOVER`: la topología o identidad cambió y debe repetirse el descubrimiento.
- `RETRY_LATER`: condición transitoria que permite aplazamiento y reintento.
- `NOT_APPLICABLE`: la operación no solicita decisión de continuidad.

## 4. ProviderDescriptor

Identifica una implementación de proveedor y el contrato/capacidades que ofrece durante una ejecución.

| Campo | Tipo semántico | Obligatorio | Descripción |
| --- | --- | --- | --- |
| `provider_id` | ID estable | Sí | Identificador del proveedor. |
| `provider_version` | versión | Sí | Versión de la implementación. |
| `contract_version` | versión | Sí | Versión del contrato normalizado implementado. |
| `platform` | código | Sí | Plataforma declarada, por ejemplo `WINDOWS` o `GNU_LINUX`. |
| `architecture` | código | Sí | Arquitectura validada por el proveedor. |
| `profile_id` | ID | Sí | Perfil de plataforma y revisión utilizados. |
| `capabilities` | lista de `ProviderCapability` | Sí | Capacidades declaradas individualmente. |
| `initialized_at` | instante UTC | Sí | Momento de inicialización. |

**ProviderCapability** contiene `capability_id`, `available`, `mandatory_for_profile`, `limitations` y `version` cuando aplique. La disponibilidad no demuestra por sí sola conformidad: el proveedor debe superar las pruebas del perfil. Una capacidad obligatoria ausente impide las operaciones que dependan de ella.

El descriptor no debe incluir secretos, rutas de instalación privadas ni detalles que permitan al núcleo importar o inspeccionar clases concretas.

## 5. VolumeRecord

Representa un volumen o sistema de archivos descubierto. No representa necesariamente un dispositivo físico ni una partición. La identidad del volumen se mantiene separada de sus puntos de acceso.

### Campos normativos

| Campo | Tipo semántico | Obligatorio | Descripción |
| --- | --- | --- | --- |
| `run_id` | ID | Sí | Ejecución que produjo el registro. |
| `volume_id` | ID | Sí | Identificador único dentro de la ejecución. |
| `native_identity` | `NativeIdentity` opcional | No | Identidad nativa opaca aportada por el proveedor. |
| `access_points` | lista de `AccessPoint` | Sí | Uno o más puntos de montaje/acceso; puede estar vacía si no existe acceso. |
| `filesystem` | `FilesystemDescriptor` opcional | No | Tipo y propiedades conocidas del sistema de archivos. |
| `topology` | `VolumeTopology` | Sí | Relaciones con otros volúmenes y montajes. |
| `capacity` | `StorageCapacity` opcional | No | Capacidad, uso y espacio libre, si están disponibles. |
| `inspection_status` | `InspectionStatus` | Sí | Completitud del descubrimiento e inspección. |
| `functional_role` | `VolumeRole` | Sí | PRIMARY, SECONDARY o UNKNOWN. |
| `classification_reasons` | lista de códigos | Sí | Motivos normalizados que explican el rol. |
| `evidence_ids` | lista de ID | Sí | Evidencias que sustentan el registro y su clasificación. |
| `provider_id` | ID | Sí | Proveedor que produjo/enriqueció el registro. |
| `observed_at` | instante UTC | Sí | Momento de observación. |
| `revalidated_at` | instante UTC opcional | No | Última revalidación satisfactoria. |

### Tipos auxiliares

**NativeIdentity**

- `provider_id`: proveedor que interpreta la identidad.
- `namespace`: espacio de nombres estable definido por ese proveedor.
- `value`: valor opaco serializable, no una ruta.
- `stability`: `STABLE`, `SESSION_ONLY` o `UNVERIFIED`.

**AccessPoint**

- `path`: ruta de acceso observada.
- `kind`: `MOUNT_POINT`, `DRIVE_LETTER`, `VOLUME_PATH`, `NAMESPACE_PATH` u `OTHER`.
- `is_primary_access`: indica el acceso preferido por el proveedor, no un rol funcional.
- `accessible`: `true`, `false` o desconocido.
- `mount_options`: opciones normalizadas disponibles.
- `parent_volume_id`: relación opcional cuando existe anidamiento/superposición conocido.

**FilesystemDescriptor**

- `type`: identificador normalizado del sistema de archivos, si se conoce.
- `label`: etiqueta observada, si existe.
- `features`: propiedades normalizadas relevantes.
- `native_type`: identificador nativo opcional, tratado como dato opaco.

**VolumeTopology**

- `parent_volume_ids`: volúmenes que contienen o sustentan el punto de acceso.
- `child_volume_ids`: volúmenes montados o superpuestos dentro del ámbito.
- `alias_volume_ids`: referencias a la misma identidad de volumen detectadas por el proveedor.
- `relations_complete`: indica si las relaciones relevantes pudieron resolverse.

**StorageCapacity**

- `total_bytes`, `used_bytes`, `free_bytes`: enteros no negativos opcionales.
- `observed_at`: instante UTC de la consulta.
- `source`: mecanismo que obtuvo la medición.

### Invariantes

- `SECONDARY` exige `inspection_status=COMPLETE`, identidad verificable, topología relevante completa y evidencias suficientes y no contradictorias.
- `PARTIAL`, `INACCESSIBLE`, `DISCONNECTED`, `UNSUPPORTED` o `ERROR` impiden clasificar como SECONDARY.
- Una dependencia crítica confirmada invalida SECONDARY aunque existan otras evidencias favorables.
- Varios `VolumeRecord` pueden formar parte del mismo ámbito funcional PRIMARY. La relación funcional se expresa mediante evidencias y relaciones, no fusionando identidades de volumen.
- `volume_id` no se reutiliza para otro volumen dentro de la misma ejecución.

## 6. EntryRecord

Representa una entrada encontrada durante el recorrido. La unidad de inventario es el recurso del sistema de archivos; ASP procesa criptográficamente únicamente archivos regulares elegibles.

### Campos normativos

| Campo | Tipo semántico | Obligatorio | Descripción |
| --- | --- | --- | --- |
| `run_id` | ID | Sí | Ejecución de origen. |
| `entry_id` | ID | Sí | Identificador único de entrada dentro de la ejecución. |
| `volume_id` | ID | Sí | Volumen al que pertenece la entrada. |
| `access_path` | ruta | Sí | Ruta observada usada para acceder al recurso. |
| `relative_path` | ruta relativa opcional | No | Ruta relativa al punto de acceso seleccionado, si puede calcularse sin ambigüedad. |
| `native_identity` | `NativeIdentity` opcional | No | Identidad nativa de archivo/entrada. |
| `entry_type` | `EntryType` | Sí | Tipo real inspeccionado. |
| `metadata` | `EntryMetadata` | Sí | Metadatos disponibles, con campos opcionales. |
| `boundary` | `BoundaryDescriptor` | Sí | Enlaces, montajes u otros límites detectados. |
| `inspection_status` | `InspectionStatus` | Sí | Estado de inspección. |
| `classification` | `EntryClassification` | Sí | Resultado del clasificador común. |
| `classification_reasons` | lista de códigos | Sí | Motivos normalizados. |
| `evidence_ids` | lista de ID | Sí | Evidencias asociadas. |
| `observed_at` | instante UTC | Sí | Momento de inspección. |
| `revalidated_at` | instante UTC opcional | No | Última revalidación satisfactoria. |

### EntryMetadata

Incluye, cuando estén disponibles:

- `size_bytes`: tamaño lógico no negativo.
- `created_at`, `modified_at`, `changed_at`, `accessed_at`: instantes UTC; cada marca conserva su semántica de origen.
- `mode`: permisos normalizados, si son representables.
- `owner`: identificador de propietario en el espacio de nombres del proveedor.
- `link_count`: número de enlaces duros cuando esté disponible.
- `attributes`: atributos normalizados relevantes.
- `native_attributes`: información opaca del proveedor cuando la normalización pierda semántica.

No se presupone que todos los sistemas de archivos ofrezcan las mismas marcas temporales, permisos o atributos. Un campo ausente no se interpreta como permiso o ausencia de riesgo.

### BoundaryDescriptor

- `is_symbolic_link`: true/false/desconocido.
- `is_reparse_point`: true/false/desconocido.
- `is_mount_boundary`: true/false/desconocido.
- `is_virtual_filesystem`: true/false/desconocido.
- `target_identity`: identidad resuelta opcional; no se sigue el enlace por defecto.
- `crossing_allowed`: decisión de política explícita; nunca se infiere del tipo de entrada.
- `boundary_reasons`: códigos normalizados.

### Invariantes

- Un `REGULAR_FILE` no implica `ELIGIBLE`; la clasificación requiere aplicar política y evidencias.
- Solo `REGULAR_FILE` puede alcanzar una operación criptográfica de archivo.
- `DIRECTORY` puede recorrerse si el ámbito y sus límites lo permiten; nunca se procesa como contenido.
- `SYMBOLIC_LINK`, `REPARSE_POINT`, `SPECIAL` y `UNKNOWN` no se transforman como archivos regulares.
- `inspection_status` distinto de COMPLETE impide `ELIGIBLE` salvo que el perfil defina expresamente que la información faltante no afecta a esa decisión; para el MVP, se aplicará la regla conservadora y no se asignará ELIGIBLE ante incertidumbre material.
- `access_path` no es identidad. Antes de cualquier operación posterior deben revalidarse volumen, tipo e identidad nativa.

## 7. EvidenceRecord

Representa una observación concreta que sustenta o contradice una hipótesis de clasificación, identidad, topología o actividad. Las evidencias son inmutables una vez emitidas; una nueva observación produce un nuevo registro.

### Campos normativos

| Campo | Tipo semántico | Obligatorio | Descripción |
| --- | --- | --- | --- |
| `run_id` | ID | Sí | Ejecución de origen. |
| `evidence_id` | ID | Sí | Identificador único de evidencia. |
| `subject_type` | `VOLUME`, `ENTRY`, `RUN` | Sí | Tipo de objeto observado. |
| `subject_id` | ID | Sí | Identificador del objeto observado. |
| `code` | código estable | Sí | Identificador semántico de evidencia. |
| `outcome` | `EvidenceOutcome` | Sí | Resultado observado. |
| `confidence` | `EvidenceConfidence` | Sí | Certeza según el perfil. |
| `source` | `EvidenceSource` | Sí | Proveedor, capacidad y mecanismo que originaron la observación. |
| `observed_at` | instante UTC | Sí | Momento de observación. |
| `profile_id` | ID | Sí | Perfil y revisión que interpretan la evidencia. |
| `details` | objeto JSON seguro | Sí | Datos mínimos que explican el resultado. |
| `limitations` | lista de códigos | Sí | Limitaciones, campos ausentes o errores que afectan la interpretación. |
| `supersedes_evidence_id` | ID opcional | No | Evidencia anterior que esta observación actualiza, sin borrarla. |

**EvidenceSource** contiene:

- `provider_id`
- `provider_version`
- `contract_version`
- `capability_id`
- `mechanism_id`

Los valores de `details` deben ser serializables y no sensibles. No deben incluir contenido de archivos, secretos, tokens, claves ni volcados de memoria.

### Invariantes

- Una evidencia no puede cambiar de objeto sujeto ni de resultado después de emitida.
- La ausencia de evidencia no equivale a evidencia refutada.
- `INCONCLUSIVE` y `ERROR` nunca se reinterpretan como `CONFIRMED`.
- La certeza no autoriza a ignorar una contradicción crítica.
- El perfil define la semántica de cada `code`; el mismo código no puede tener significados diferentes entre revisiones del mismo perfil.
- Una nueva inspección genera nueva evidencia y conserva trazabilidad temporal.

## 8. OperationResult

Representa el resultado de una operación del núcleo, adaptador, proveedor u orquestador. Puede contener resultados parciales sin ocultar los errores de cada elemento.

### Campos normativos

| Campo | Tipo semántico | Obligatorio | Descripción |
| --- | --- | --- | --- |
| `run_id` | ID | Sí | Ejecución a la que pertenece. |
| `operation_id` | ID | Sí | Identificador único de la operación. |
| `operation` | código estable | Sí | Operación ejecutada, por ejemplo `storage.discover` o `inventory.scan`. |
| `status` | `OperationStatus` | Sí | Estado global de la operación. |
| `continuation` | `ContinuationDecision` | Sí | Decisión de continuidad. |
| `started_at` | instante UTC | Sí | Inicio. |
| `finished_at` | instante UTC opcional | No | Finalización; ausente mientras siga en curso. |
| `volume_ids` | lista de ID | Sí | Volúmenes involucrados. |
| `entry_ids` | lista de ID | Sí | Entradas producidas o afectadas. |
| `evidence_ids` | lista de ID | Sí | Evidencias producidas o consultadas. |
| `issues` | lista de `OperationIssue` | Sí | Advertencias y errores. |
| `summary` | `OperationSummary` | Sí | Contadores agregados sin sustituir registros individuales. |
| `provider_id` | ID opcional | No | Proveedor responsable, si aplica. |

**OperationIssue**:

- `code`: código de error/advertencia normalizado.
- `severity`: `INFO`, `WARNING`, `ERROR`, `CRITICAL`.
- `message`: descripción técnica segura y no localizada como clave primaria.
- `subject_type`, `subject_id`: recurso afectado, si aplica.
- `native_code`: código nativo opcional.
- `retryable`: true/false.
- `details`: objeto JSON seguro opcional.

**OperationSummary**:

- contadores no negativos por estado/categoría;
- `discovered`, `inspected`, `classified`, `skipped`, `failed`;
- `complete`: indica si el conjunto de resultados cubre el ámbito declarado.

Los contadores son derivados y deben poder reconciliarse con los registros individuales. No reemplazan el detalle por entrada.

### Invariantes

- `SUCCESS` requiere que la operación haya terminado sin errores que afecten a su objetivo.
- `PARTIAL` indica que existen resultados útiles, pero la cobertura o ejecución no fue completa.
- `UNAVAILABLE` indica que la capacidad requerida no pudo ejecutarse.
- `CANCELLED` no implica que todas las tareas individuales se hayan detenido instantáneamente; los resultados ya obtenidos deben conservarse.
- `ERROR` indica que no puede confiarse en la operación como resultado válido.
- `continuation=CONTINUE` solo puede emitirse si se satisfacen las precondiciones de la fase siguiente.
- Un inventario parcial nunca puede autorizar una fase que requiera inventario exhaustivo.
- `REDISCOVER` prevalece cuando la identidad o topología cambia.
- Los errores críticos y las advertencias de seguridad no pueden suprimirse por modo quiet.

## 9. Relaciones entre modelos

- Un `VolumeRecord` contiene cero o más `EntryRecord`.
- Un `EntryRecord` pertenece exactamente a un `VolumeRecord` dentro de una observación; si la relación no puede determinarse, no se inventa el volumen y la entrada queda como error/resultado no resuelto en el informe.
- Un `EvidenceRecord` se asocia a un volumen, entrada o ejecución mediante `subject_type` y `subject_id`.
- Un `OperationResult` referencia los registros que produjo o consultó; no duplica su contenido completo.
- Las relaciones entre volúmenes no fusionan sus identidades ni sus puntos de acceso.
- Una entrada puede tener múltiples evidencias que confirmen, refuten o dejen inconclusa una hipótesis.

## 10. Clasificación y flujo de datos

Flujo normativo:

1. El adaptador psutil y StorageProvider producen observaciones de almacenamiento.
2. El núcleo crea `VolumeRecord` y las `EvidenceRecord` correspondientes.
3. Los proveedores de sistema y archivos enriquecen volúmenes y entradas con nuevas evidencias.
4. FilesystemProvider produce `EntryRecord` para cada entrada inspeccionada.
5. El clasificador común consume registros y evidencias y asigna `functional_role` o `classification`, junto con motivos normalizados.
6. El orquestador emite `OperationResult` con cobertura, incidencias y decisión de continuidad.
7. Antes de cualquier operación de modificación futura, se revalidan identidad, topología, tipo, límites y estabilidad.

El proveedor aporta hechos observados; el núcleo aplica la política. El proveedor no asigna por sí solo `ELIGIBLE` ni puede convertir una unidad en `SECONDARY` sin cumplir los invariantes. Para clasificar un archivo regular como `ELIGIBLE`, el clasificador MVP exige evidencias `ENTRY_ACTIVITY_ASSESSED` y `ENTRY_SYSTEM_DEPENDENCY_ASSESSED`, ambas de confianza HIGH, confirmadas, asociadas al mismo `entry_id` y coherentes con los metadatos normalizados. La ausencia, contradicción o baja confianza conserva `UNKNOWN`.

## 11. Serialización y versionado

- La representación de intercambio inicial será JSON UTF-8.
- Cada documento serializado incluirá `schema_version` y `run_id`.
- Los informes de inventario incluirán el objeto `inventory` con `kind` (`DIRECTORY` o `PLATFORM`), `profile_id`, `scope` y `complete`. Este sobre común identifica el ámbito y la cobertura sin sustituir los registros específicos del tipo de inventario.
- Los inventarios de directorio conservan `provider`, `volumes`, `entries`, `evidences` y `operations`; los de plataforma conservan `platform_assessment` con observaciones, proveedores, evidencias y decisiones de autorización. No se fabrican colecciones que un modo no produce.
- `complete` indica la cobertura del ámbito declarado; no implica que un volumen esté autorizado ni que un archivo sea elegible para aseguramiento.
- Las enumeraciones se serializarán por su valor textual exacto.
- Los instantes se serializarán como ISO 8601 UTC.
- Los tamaños y contadores se serializarán como enteros.
- Los campos opcionales ausentes se omitirán o se representarán como null de forma uniforme dentro de una misma versión de esquema.
- Las rutas se serializarán como cadenas sin normalizaciones que cambien su significado nativo.
- Las identidades nativas y detalles de evidencia se serializarán como objetos JSON opacos con límites de tamaño y validación.
- No se permitirá deserializar clases Python arbitrarias, ejecutar constructores indicados por datos ni cargar módulos desde el contenido serializado.
- Una versión de esquema desconocida o incompatible debe producir error explícito; no se intentará adaptar silenciosamente.

La versión inicial del esquema se identificará como `1`. El esquema de datos es independiente de la versión comercial ASP-X/ASP-R, aunque cada artefacto deberá registrar ambas identidades.

## 12. Criterios de aceptación de los modelos

Los modelos se consideran listos para el MVP cuando existan pruebas automatizadas que demuestren:

1. Validación de campos obligatorios y enumeraciones.
2. Rechazo de tamaños, contadores o identificadores mal formados.
3. Serialización/deserialización JSON determinista para la misma entrada.
4. Conservación de valores desconocidos sin inferencias.
5. Rechazo de `SECONDARY` cuando el inventario o topología sean parciales.
6. Rechazo de `ELIGIBLE` para entradas no regulares o materialmente desconocidas.
7. Trazabilidad bidireccional entre evidencias y sus sujetos.
8. Reconciliación de contadores de `OperationResult` con registros individuales.
9. Separación de identidad nativa y rutas de acceso.
10. Ausencia de datos sensibles o contenido de archivos en reportes.
11. Rechazo de versiones de esquema no soportadas.
12. Conservación de resultados parciales y errores sin convertirlos en éxito.

## 13. Estado de implementación y siguiente fase

La primera versión ejecutable del MVP está incorporada en el repositorio:

- `rware/asp/core/models.py`: enumeraciones y modelos validados.
- `rware/asp/core/serialization.py`: serialización JSON versionada (`schema_version=1`).
- `rware/asp/core/classifier.py`: clasificador conservador agnóstico.
- `rware/asp/providers/base.py`: contrato estructural `InventoryProvider`.
- `rware/asp/providers/fixture.py`: proveedor simulado sin acceso al sistema operativo.
- `rware/asp/providers/local.py`: inventario local de solo lectura.
- `rware/asp/cli.py`: CLI `asp-inventory` y `python -m rware.asp`.
- `.github/workflows/asp-core.yml`: matriz de pruebas Windows/GNU/Linux y Python 3.11–3.14.

La implementación local inspecciona metadatos mediante `stat` y `scandir`; no abre contenido. Rechaza raíces que sean enlaces simbólicos o reparse points, no sigue enlaces encontrados y evita cruzar límites de dispositivo/montaje detectables. La clasificación conserva UNKNOWN cuando no hay evidencia explícita de actividad y dependencia del sistema. El proveedor local no determina PRIMARY ni SECONDARY.

La implementación todavía no equivale a los proveedores nativos descritos en los perfiles Windows y GNU/Linux. Tampoco autoriza operaciones criptográficas. El MVP no invoca `fscryptography` ni modifica archivos del ámbito inventariado.

Siguiente fase:

1. Completar deserialización tipada y validación integral de referencias entre registros.
2. Formalizar pruebas de conformidad del contrato `InventoryProvider`.
3. Implementar descubrimiento nativo de volúmenes en Windows y GNU/Linux.
4. Incorporar las fuentes de evidencia de dependencias del sistema, entorno de usuarios y límites de montaje.
5. Implementar clasificación de unidad principal/secundaria y perfiles versionados.
6. Ampliar CI con pruebas de integración nativas y fixtures de topología.

## 14. CLI de inventario del MVP

Desde la raíz del repositorio:

```console
python -m rware.asp --root ./directorio-de-prueba
python -m rware.asp --root ./directorio-de-prueba --output ./inventory.json
```

Tras instalar el proyecto, también está disponible el comando `asp-inventory`.

El usuario debe indicar expresamente un directorio. La herramienta genera un documento JSON con proveedor, volumen, entradas, evidencias y resultado de operación. El proveedor local mantiene los roles de volumen en `UNKNOWN` y no marca archivos como `ELIGIBLE` porque todavía no realiza el análisis nativo de dependencias del sistema operativo ni de actividad. El informe no debe interpretarse como autorización para cifrar.

## 15. Modelos de observación nativa de almacenamiento

La implementación inicial añade `MountObservation`, `VolumeObservation` y `StorageSnapshot` en `rware/asp/providers/storage.py`. Son modelos de observación de proveedor, no sustitutos de `VolumeRecord` ni una clasificación funcional definitiva.

Las observaciones preservan identidad nativa y relaciones sin convertir rutas en identidades. Los roles permanecen `UNKNOWN`; la inspección de volumen permanece `PARTIAL` hasta que las fases de correlación del perfil aporten evidencia suficiente. Una enumeración técnicamente correcta no equivale a una topología funcional completa.


## 16. Normalización y clasificación de volúmenes

`rware/asp/core/storage.py` conecta `StorageSnapshot` con `VolumeRecord` y `EvidenceRecord`. La normalización produce evidencias de identidad nativa, puntos de acceso, filesystem, relaciones de montaje y completitud de la fuente. La evidencia de completitud no se interpreta como completitud funcional del inventario.

El clasificador `classify_volume` exige evidencias de perfil explícitas, confirmadas y de confianza alta. `PRIMARY` requiere una dependencia principal confirmada. `SECONDARY` requiere tanto ausencia confirmada de dependencias principales como evidencia positiva de que el volumen contiene exclusivamente datos, además de identidad estable, inspección completa y topología completa. Cualquier carencia o contradicción conserva `UNKNOWN`.

## 14. Identidad y versión de los modelos

Los modelos serializados y los metadatos de archivo deben declarar identificadores y versiones de esquema. Un consumidor no debe interpretar un esquema desconocido ni inferir compatibilidad por similitud estructural. La relación entre esquema, versión ASP, formato de archivo y pareja fabricada se rige por [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).


## 15. Metadatos y manifiestos

Los modelos de datos de fabricación deben representar identificadores de artefacto, pareja, copia y ejecución, así como versiones de esquema, hashes, firmas y estados de fabricación. Los metadatos de archivos asegurados deben estar autenticados por el formato criptográfico; no deben tratarse como evidencia confiable por sí solos. Véase [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md).

## 16. Metadatos de archivos y fabricación

Los metadatos de un archivo asegurado se representan mediante `SecuredFileMetadata`, que contiene versión ASP, `copy_id`, identificador/versión de formato, versión del esquema, backend y parámetros no secretos. `RecoveryCompatibility` define el contrato exacto que una pareja ASP-R acepta; `validate_file_metadata()` rechaza cualquier discrepancia.

Los parámetros se limitan a valores escalares y nombres no sensibles. El modelo no es un contenedor criptográfico ni acredita autenticidad: la implementación del formato debe autenticar estos campos junto con el contenido.

`ArtifactManifest`, `PairManifest` y `CompatibilityContract` representan la identidad de los artefactos y su matriz de compatibilidad. `BuildRecord` representa el estado de fabricación. `JsonlBuildRegistry` conserva el historial privado de estos registros en almacenamiento local. Véase [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md).