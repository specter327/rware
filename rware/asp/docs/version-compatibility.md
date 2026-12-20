# ASP — contrato de compatibilidad entre versiones y componentes

## 1. Propósito

Este documento establece cómo se determina la compatibilidad entre ASP-X, ASP-R, formatos de archivos asegurados, metadatos, perfiles de plataforma, proveedores, configuración y dependencias criptográficas.

La compatibilidad no se deduce porque dos componentes puedan instalarse juntos, compartan una plataforma o utilicen nombres de formato similares. Debe existir una relación explícita, versionada, validada y registrada.

Este contrato es normativo para el diseño y la fabricación. No declara por sí mismo una versión distribuible ni una plataforma soportada.

## 2. Principios obligatorios

1. ASP-X y ASP-R de una pareja distribuida deben tener exactamente la misma versión principal entera de ASP.
2. Las versiones de ASP son enteras e incrementales: `v1`, `v2`, `v3`. No se utilizan rangos, comodines ni negociación automática entre versiones.
3. Una versión publicada es inmutable. Una modificación incompatible o semántica requiere una versión nueva.
4. ASP-R debe conservar la capacidad de recuperar los formatos generados por la versión de ASP-X correspondiente, utilizando la pareja histórica exacta.
5. ASP-R no debe asumir que puede recuperar formatos de versiones anteriores o posteriores por compartir dependencias.
6. Los componentes internos se identifican y validan por separado. La coincidencia de versión ASP no sustituye la comprobación de sus contratos.
7. Ningún componente puede ampliar unilateralmente la compatibilidad declarada por el manifiesto de fabricación.
8. La licencia, el perfil de plataforma y la clave criptográfica son dominios independientes. Ninguno sustituye a los otros.
9. La recuperación de datos ya asegurados no puede depender de que la licencia de ASP-X continúe vigente.
10. Si falta una identidad, versión o evidencia obligatoria, la compatibilidad queda sin demostrar y la operación se bloquea.

## 3. Identidad de una pareja distribuible

Cada pareja fabricada debe incluir un manifiesto autenticado que identifique, como mínimo:

- `asp_version`: versión entera exacta.
- `copy_id`: identificación única de la pareja fabricada.
- Identidad y rol de cada artefacto: ASP-X o ASP-R.
- Hash criptográfico y tamaño de cada artefacto.
- Plataforma y arquitectura objetivo de cada artefacto.
- Identificador y versión del formato de archivo asegurado.
- Versión del esquema de metadatos.
- Identificador y versión del contrato de configuración.
- Identificador y versión del contrato de proveedores.
- Identificador y versión de cada proveedor incorporado.
- Identificador y versión del perfil validado para cada objetivo.
- Identificador y versión de la API de `fscryptography`.
- Identidad de la dependencia criptográfica y backend realmente empaquetados.
- Identificador de compilación y entorno nativo de fabricación.
- Política de recuperación declarada por esa versión.

El manifiesto no debe contener claves criptográficas, credenciales, tokens ni secretos de licencia. Los hashes de artefactos deben calcularse sobre los binarios finales, después del empaquetado y de la incorporación de metadatos.

La identidad de pareja debe ser inequívoca: ambos artefactos comparten `copy_id`, versión ASP y contrato de formato. Un artefacto con metadatos ausentes, alterados o contradictorios no forma una pareja válida.

## 4. Dimensiones independientes de compatibilidad

ASP debe evaluar cada dimensión por separado. La compatibilidad global es la conjunción de todos los requisitos obligatorios para la operación solicitada.

| Dimensión | Identidad que debe verificarse | Consecuencia de incompatibilidad |
|---|---|---|
| Pareja ASP | Versión exacta, rol y `copy_id` | Rechazar pareja mezclada o incompleta. |
| Formato asegurado | ID y versión exacta del formato | ASP-R no transforma el archivo. |
| Metadatos | ID y versión del esquema | No interpretar ni modificar con esquema desconocido. |
| Contrato de configuración | ID y versión | Rechazar parámetros no definidos para esa versión. |
| Proveedores | ID, versión y contrato | Bloquear capacidades que no satisfagan el perfil. |
| Perfil de plataforma | ID, versión, revisión y estado | Aplicar política conservadora o bloquear el ámbito. |
| fscryptography | Versión/API y contrato criptográfico | No iniciar transformación ni recuperación. |
| Backend criptográfico | Identidad y capacidades declaradas | No sustituirlo silenciosamente por otro backend. |
| Licencia | Producto, versión, vigencia y autenticidad | Bloquea ASP-X; no bloquea la recuperación de ASP-R. |
| Fabricación | `copy_id`, hashes y entorno nativo | Rechazar artefactos cuya procedencia/integridad no se pueda verificar. |

Una dimensión opcional solo puede omitirse cuando el manifiesto de esa versión la declare expresamente no aplicable. La omisión no se interpreta como compatibilidad implícita.

## 5. Reglas de ASP-X

ASP-X puede iniciar una operación únicamente cuando:

1. El manifiesto de su copia es íntegro y corresponde a ASP-X.
2. La versión y el `copy_id` son válidos.
3. La licencia de esa versión es auténtica, vigente y aplicable al producto y entorno.
4. El formato de salida está definido por la misma versión de ASP-X.
5. La versión/API de `fscryptography` y el backend empaquetado cumplen exactamente el contrato aprobado para esa versión.
6. Los proveedores satisfacen los contratos y capacidades obligatorios.
7. El perfil de plataforma está aprobado y no presenta desviaciones bloqueantes.
8. Los metadatos que se incorporarán al archivo corresponden al formato y esquema declarados.
9. La política de clasificación y las comprobaciones de estabilidad autorizan la transformación.

ASP-X no debe generar archivos con un formato no declarado en su manifiesto ni cambiar de versión de formato durante una ejecución.

Una actualización de dependencia no puede incorporarse en tiempo de ejecución. La nueva combinación debe validarse y fabricarse como una versión ASP aprobada.

## 6. Reglas de ASP-R y recuperación histórica

ASP-R debe identificar automáticamente el formato y versión de cada archivo candidato mediante metadatos no confiables tratados como una pista, y después verificar criptográficamente el contenido antes de recuperar.

Para cada formato soportado por esa pareja, ASP-R debe conocer una implementación de recuperación exacta y explícitamente aprobada. No debe probar secuencialmente formatos arbitrarios ni degradar controles de autenticación.

La recuperación requiere:

- Formato y versión reconocidos.
- Compatibilidad exacta con el lector/recuperador incorporado.
- Clave criptográfica correcta.
- Integridad criptográfica válida.
- Metadatos coherentes con el contenido verificado.
- Identidad y estabilidad del archivo revalidadas.
- Destino de recuperación seguro y sin sobrescritura no autorizada.

ASP-R no requiere licencia vigente de ASP-X ni acceso al registro privado de fabricación. El registro de fabricación puede ayudar a auditar la procedencia, pero no es una dependencia operacional para recuperar.

La recuperación histórica se garantiza mediante conservación de parejas inmutables. Si un archivo fue generado por ASP-X v1, la ruta soportada es ASP-R v1 de la pareja compatible. ASP-R v2 no se considera recuperador de v1 salvo que una versión futura del contrato lo declare expresamente y se valide; la política actual no presupone esa capacidad.

La pareja histórica debe conservarse junto con la documentación necesaria para identificar sus formatos y dependencias. No se debe reemplazar el binario antiguo por uno nuevo bajo el mismo identificador.

## 7. Relación entre versión ASP y versión de fscryptography

Cada versión ASP fija una dependencia criptográfica aprobada, con:

- Versión exacta de distribución.
- Versión de API utilizada.
- Identificador de formato y versión.
- Primitivas y parámetros criptográficos aplicables.
- Backends admitidos y criterios de selección.
- Comportamiento de verificación, errores y publicación.
- Plataformas y arquitecturas validadas.
- Pruebas de interoperabilidad y recuperación.

Una versión posterior de `fscryptography` no se considera compatible por semver, nombre de paquete o compatibilidad de importación. Debe superar las pruebas de contrato y round-trip definidas para la versión ASP.

No se permite que ASP seleccione un backend distinto del validado solo porque esté disponible. Si la selección automática de backend forma parte del contrato de `fscryptography`, ASP debe registrar el backend efectivo y comprobar que figura entre los aprobados.

La actualización de `fscryptography`, incluso si mantiene la API pública, requiere revisión de formato, interoperabilidad, seguridad, empaquetado y recuperación antes de incorporarse a una versión ASP nueva.

## 8. Perfiles y proveedores

La compatibilidad de plataforma se rige por [ciclo de vida de perfiles y control de desviaciones](profile-lifecycle-and-drift.md).

Cada perfil aprobado debe declarar los contratos y versiones de proveedores requeridos. Un proveedor que implemente una versión distinta del contrato no se acepta por aproximación.

La matriz de compatibilidad debe relacionar:

- Versión ASP.
- Sistema operativo, edición/distribución y versión.
- Arquitectura de hardware y userspace.
- Perfil y revisión.
- Proveedores y contratos.
- Capacidades obligatorias.
- Sistemas de archivos y topologías validadas.
- Estado de conformidad y restricciones conocidas.

Una plataforma no listada como aprobada no se considera soportada. La presencia de un ejecutable compatible con la arquitectura no demuestra soporte funcional.

Un perfil nuevo o una actualización de proveedor no modifica la compatibilidad de artefactos ya fabricados. Los archivos históricos conservan la identidad de formato que tenían al generarse.

## 9. Configuración y parámetros

Cada versión ASP define un contrato de configuración propio, con identificador, versión y esquema exactos.

Los parámetros recibidos desde CLI, WebGUI o archivo se normalizan mediante el contrato de esa versión. La fuente de parámetros y su precedencia no pueden reinterpretarse usando un esquema de otra versión.

Los parámetros desconocidos, tipos inválidos, valores fuera de límites y opciones no admitidas se rechazan antes de iniciar el recorrido o transformación.

Un archivo de configuración de otra versión solo puede importarse mediante una migración explícita y validada que produzca una nueva configuración. ASP no debe migrar silenciosamente ni descartar opciones desconocidas.

## 10. Metadatos de archivos asegurados

Los metadatos de cada archivo deben identificar al menos:

- ID y versión del formato.
- Versión ASP-X que lo generó.
- `copy_id` de la pareja generadora.
- Versión del esquema de metadatos.
- Parámetros no secretos necesarios para interpretar el formato.
- Identificador de integridad/autenticación que corresponda al formato.

Los metadatos son datos no confiables hasta que la estructura y autenticación criptográfica se verifiquen. No deben usarse por sí solos para autorizar descifrado, asignar confianza, seleccionar rutas o sobrescribir destinos.

Los metadatos no almacenan la clave, licencia, token ni secreto de recuperación. La identificación de copia es de trazabilidad y no sustituye la autenticación criptográfica.

## 11. Matriz normativa de compatibilidad

Cada versión ASP debe publicar internamente una matriz inmutable equivalente a:

| Campo | Valor aprobado |
|---|---|
| ASP version | Versión entera exacta |
| ASP-X artifact | Identidad/hash del ejecutable |
| ASP-R artifact | Identidad/hash del ejecutable |
| Pair copy ID | Identificador único |
| File format | ID y versión exactos |
| Metadata schema | ID y versión exactos |
| Configuration schema | ID y versión exactos |
| Provider contract | ID y versión exactos |
| Provider builds | Identidades y versiones exactas |
| Platform profiles | IDs, versiones y revisiones |
| fscryptography | Versión/API exacta |
| Crypto backend | Identidad y versión aprobadas |
| Native build target | SO, hardware y arquitectura |
| Recovery tests | Resultado y referencia de ejecución |
| Approval | Estado, responsable y fecha |

La matriz se genera o valida durante fabricación y se conserva junto al registro privado de fabricación. La copia distribuible contiene únicamente la información necesaria para validar su propia identidad y funcionamiento, no el registro privado completo.

## 12. Pruebas obligatorias

Cada versión debe probar como mínimo:

1. ASP-X y ASP-R de la misma versión y `copy_id`.
2. Rechazo de ASP-X/ASP-R con versiones distintas.
3. Rechazo de artefactos con `copy_id` distinto.
4. Rechazo de manifiesto ausente, alterado o contradictorio.
5. Detección de modificación de binarios mediante hash.
6. Rechazo de formato desconocido o versión incorrecta.
7. Rechazo de esquema de metadatos desconocido.
8. Rechazo de configuración de versión incompatible.
9. Rechazo de contrato de proveedor incompatible.
10. Rechazo de proveedor que omite capacidad obligatoria.
11. Rechazo de perfil no aprobado o suspendido.
12. Revalidación ante drift de perfil durante una operación.
13. Verificación de versión/API exacta de `fscryptography`.
14. Rechazo de backend criptográfico no aprobado.
15. Round-trip de archivos pequeños, grandes y procesados por bloques.
16. Recuperación con la pareja histórica exacta.
17. Rechazo de clave incorrecta, truncamiento, alteración y autenticación fallida.
18. Recuperación sin licencia vigente de ASP-X.
19. Rechazo de destino existente y de colisión concurrente.
20. Confirmación de que la actualización de dependencias no altera versiones históricas.
21. Confirmación de que los metadatos no contienen claves ni secretos.
22. Confirmación de que ASP-R no depende del registro privado de fabricación.
23. Confirmación de que una pareja incompleta nunca se marca como distribuible.

Las pruebas criptográficas deben utilizar fixtures de prueba y claves efímeras. No se deben registrar claves reales en logs ni artefactos de CI.

## 13. Fabricación y conservación

ASP-B debe validar la matriz de compatibilidad antes de iniciar fabricación y nuevamente antes de marcar la pareja como lista.

La fabricación debe fallar si:

- ASP-X y ASP-R no comparten versión y `copy_id`.
- Sus formatos, metadatos o contratos difieren.
- La dependencia criptográfica no coincide con la matriz aprobada.
- El perfil o proveedor no está aprobado para el objetivo.
- El entorno no es nativo para la plataforma y arquitectura objetivo.
- Los hashes posteriores al empaquetado no coinciden con los registrados.
- Las pruebas de recuperación de la pareja no concluyen correctamente.

El archivo de copias debe conservar artefactos exactos, manifiestos, matrices, dependencias identificadas, resultados de pruebas y registro de fabricación. Una nueva fabricación no sobrescribe ni sustituye una pareja anterior.

## 14. Criterios de aceptación

El contrato se considera implementado cuando:

- Toda pareja puede identificarse y validarse de forma inequívoca.
- Las dimensiones de compatibilidad se verifican por separado.
- ASP-X rechaza dependencias, perfiles y proveedores no aprobados.
- ASP-R recupera formatos reconocidos con la pareja exacta y sin licencia vigente.
- Las versiones históricas permanecen inmutables y recuperables.
- Los metadatos no se tratan como evidencia criptográfica suficiente.
- ASP-B impide distribuir parejas incompletas o incoherentes.
- La CI prueba combinaciones válidas e inválidas en los objetivos soportados.

## 15. Relación con otros documentos

- [Reglas del producto](rules.md): versiones y reglas obligatorias.
- [Arquitectura](architecture.md): componentes y límites.
- [Especificación funcional](functional-specification.md): comportamiento de ASP-X y ASP-R.
- [Modelos de datos](data-models.md): estructuras normalizadas.
- [Contratos de proveedores](provider-contracts.md): capacidades y versiones.
- [Ciclo de vida de perfiles](profile-lifecycle-and-drift.md): soporte y drift.
- [Fabricación](manufacturing.md) y [ASP-B](builder.md): producción, validación y archivo.
- [CI y pruebas](ci-testing.md): matrices y conformidad.

## Manifiestos y metadatos de fabricación

La identidad de artefactos, pareja, `copy_id`, firmas, hashes, metadatos incorporados en archivos y registro privado se rige por [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md). La matriz de compatibilidad debe validar esos campos antes y después de fabricar.