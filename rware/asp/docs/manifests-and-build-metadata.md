# Manifiestos y metadatos de fabricación

## 1. Propósito y alcance

Este documento define el contrato de identidad, integridad, procedencia y trazabilidad de los artefactos ASP, de las parejas ASP-X/ASP-R y de los archivos procesados.

Se distinguen obligatoriamente tres dominios:

1. **Manifiestos de distribución:** identifican y describen los artefactos ejecutables y su pareja.
2. **Metadatos incorporados en archivos asegurados:** identifican la versión ASP y la copia que produjo el archivo, además de la versión del formato de datos.
3. **Registro privado de fabricación:** conserva la trazabilidad interna del propietario y no forma parte de la entrega al usuario.

Estos dominios no son intercambiables. El registro privado no puede ser un requisito para recuperar archivos. Los metadatos de un archivo no son confiables hasta que el formato criptográfico haya autenticado los datos que los contienen. La firma de un manifiesto acredita procedencia e integridad del manifiesto, pero no sustituye la autenticación AEAD del contenido asegurado.

## 2. Principios normativos

- ASP-X y ASP-R de una pareja deben compartir exactamente asp_version y copy_id.
- Cada artefacto y cada pareja deben tener identificadores únicos e inmutables.
- Los manifiestos deben declarar todas las dimensiones de compatibilidad requeridas por version-compatibility.md.
- Los hashes identifican bytes; por sí solos no acreditan quién produjo un artefacto ni que el contenido sea seguro.
- La firma digital autentica el manifiesto conforme a una clave pública de fabricante confiable; no cifra ni autentica por sí sola los archivos asegurados.
- La autenticación del contenido de cada archivo corresponde al formato criptográfico gestionado por fscryptography.
- Ningún manifiesto, metadato o registro debe contener claves criptográficas, licencias completas, secretos de usuario ni material privado.
- La recuperación no puede depender de conexión de red, licencia vigente de ASP-X ni acceso al registro privado del fabricante.
- Solo una pareja con estado READY puede distribuirse.
- La fabricación debe ser nativa para el sistema operativo y hardware objetivo, conforme a rules.md y manufacturing.md.

## 3. Identificadores y representación

### 3.1 Identificadores

| Campo | Significado |
|---|---|
| copy_id | Identificador único de la pareja ASP-X/ASP-R fabricada. |
| pair_id | Identificador del manifiesto de pareja. |
| artifact_id | Identificador único de un artefacto ejecutable. |
| build_id | Identificador único de una ejecución de fabricación. |
| file_id | Identificador opcional de instancia de archivo, si el formato lo requiere. |

Los identificadores deben generarse mediante un mecanismo con suficiente entropía y no deben reutilizarse. copy_id identifica la copia distribuible, no a un usuario ni a un dispositivo. No debe derivarse de información personal.

### 3.2 Codificación canónica

Los manifiestos deben utilizar una representación canónica, versionada y determinista. La serialización elegida debe definir inequívocamente:

- codificación UTF-8;
- normalización de nombres de campos;
- orden de propiedades;
- representación de enteros, booleanos, cadenas y valores nulos;
- formato de fechas UTC;
- representación de bytes y hashes;
- tratamiento de campos desconocidos.

No se permite firmar una representación ambigua ni una serialización que pueda producir bytes diferentes para el mismo objeto lógico. La implementación deberá seleccionar y fijar una especificación de canonicalización antes de implementar firmas.

Los campos críticos desconocidos, ausentes, duplicados o con tipo incorrecto deben provocar rechazo. Los campos informativos adicionales no pueden alterar la interpretación de seguridad.

## 4. Manifiesto individual de artefacto

Cada ejecutable debe disponer de un manifiesto que identifique el artefacto exacto. Debe incluir, como mínimo:

- manifest_type y manifest_schema_version;
- artifact_id, pair_id y copy_id;
- artifact_role: ASP_X o ASP_R;
- asp_version;
- plataforma y arquitectura objetivo;
- identificador y versión del formato de datos compatible;
- versión del esquema de metadatos;
- contrato y versión del proveedor;
- identificador y versión del perfil validado;
- versión exacta de fscryptography y API utilizada;
- backend criptográfico aprobado;
- identidad de la herramienta y configuración de fabricación;
- indicador de fabricación nativa y entorno objetivo;
- fecha/hora UTC de fabricación;
- tamaño del artefacto;
- algoritmo y digest criptográfico del artefacto;
- referencia al manifiesto de pareja.

El manifiesto debe identificar los bytes finales del artefacto distribuible, no solamente el código fuente ni un archivo intermedio. El digest se calcula después del empaquetado final. Cualquier modificación posterior invalida la correspondencia entre el manifiesto y el artefacto.

## 5. Manifiesto de pareja

El manifiesto de pareja vincula ASP-X y ASP-R como una unidad distribuible. Debe incluir:

- pair_id, copy_id y asp_version;
- esquema y versión del manifiesto;
- referencias a ambos manifiestos individuales;
- artifact_id, rol, plataforma, arquitectura, tamaño y digest de ASP-X;
- artifact_id, rol, plataforma, arquitectura, tamaño y digest de ASP-R;
- identificadores de formato, esquema de metadatos y contrato de proveedor;
- dimensiones de compatibilidad aprobadas;
- fecha/hora de fabricación;
- estado de verificación de la pareja;
- identificador de la firma y versión de la política de confianza.

La pareja solo es válida si contiene exactamente un artefacto ASP-X y uno ASP-R, ambos con el mismo copy_id y asp_version, y si los hashes coinciden con los bytes entregados. Los artefactos de plataformas o arquitecturas distintas no deben combinarse salvo que la matriz de compatibilidad los declare expresamente como una misma pareja válida.

## 6. Firma y confianza del fabricante

Los manifiestos de distribución deben firmarse digitalmente por el propietario/fabricante. La firma debe cubrir una representación canónica del manifiesto y, mediante el manifiesto de pareja, los identificadores y hashes de ambos artefactos.

La distribución debe incorporar o disponer de una clave pública de verificación confiable. ASP-X y ASP-R deben poder validar los manifiestos sin conexión. La clave privada de firma nunca se incorpora en los ejecutables, manifiestos, archivos asegurados ni paquetes de distribución.

La política de confianza debe definir antes de producción:

- algoritmo de firma y parámetros;
- formato de firma;
- identificador de clave;
- almacenamiento y protección de la clave privada;
- rotación de claves;
- transición entre claves;
- revocación y tratamiento de manifiestos firmados por claves revocadas;
- procedimiento de recuperación si se pierde o compromete la clave.

La revocación y rotación deben ser compatibles con recuperación offline. No se debe diseñar ASP-R de forma que la indisponibilidad de un servicio remoto impida recuperar archivos. Una firma válida prueba que el manifiesto fue firmado por una clave aceptada y que no se alteró; no prueba que el artefacto esté libre de vulnerabilidades ni reemplaza la validación local de compatibilidad.

## 7. Metadatos incorporados en archivos asegurados

Cada archivo asegurado debe transportar metadatos suficientes para identificar la procedencia y el formato que requiere su recuperación. Como mínimo:

- versión ASP que produjo el archivo;
- copy_id de la pareja;
- identificador y versión del formato criptográfico;
- versión del esquema de metadatos;
- identificador de algoritmo/backend cuando sea necesario para interpretar el formato;
- parámetros no secretos necesarios para procesar el formato;
- identificador de instancia del archivo, si el formato lo requiere.

No se almacenan claves, secretos, credenciales ni datos de licencia. La información de plataforma o arquitectura del ejecutable no debe utilizarse como requisito para descifrar cuando no sea necesaria para interpretar el formato.

Los metadatos deben estar vinculados criptográficamente al contenido mediante el formato autenticado de fscryptography. Deben validarse antes de confiar en ellos. Una extensión, nombre, copy_id o cabecera aparente no demuestra que el archivo esté asegurado. ASP-R debe verificar criptográficamente el archivo y validar el formato antes de recuperarlo.

La metadata debe permitir a ASP-R identificar la versión de recuperación correspondiente sin consultar el registro privado de fabricación. Cuando no pueda determinarse con seguridad la versión o el formato, ASP-R debe omitir el archivo y registrar un error explícito; no debe probar transformaciones incompatibles de manera especulativa.

## 8. Registro privado de fabricación

El propietario mantendrá un registro interno separado de los manifiestos distribuidos. El registro puede implementarse inicialmente como archivo estructurado o base de datos NoSQL; la tecnología definitiva queda pendiente.

Cada registro de fabricación debe conservar, como mínimo:

- build_id, pair_id y copy_id;
- versión ASP;
- plataforma y arquitectura objetivo;
- identidad y digest de los artefactos finales;
- identificadores y versiones de herramientas, dependencias y perfiles;
- entorno de fabricación nativa;
- inicio y fin de fabricación;
- etapas ejecutadas y resultados;
- resultado final (READY o estado de fallo);
- referencia a manifiestos y firmas;
- incidencias y motivo de fallo, sin secretos.

El registro no debe almacenar claves de cifrado, licencias completas, credenciales ni contenido de usuario. Debe contar con controles de acceso, respaldo, política de conservación y protección contra modificación no autorizada. Su integridad debe poder verificarse; el mecanismo concreto se especificará al seleccionar la tecnología.

El registro es una herramienta de trazabilidad del propietario. No es un servicio de activación, no constituye una dependencia de ejecución y no se entrega al usuario.

## 9. Ciclo de fabricación y estados

La fabricación debe modelarse como una transición controlada:

1. CREATED: se asignaron build_id, pair_id y copy_id.
2. PREPARING: se validan plataforma, arquitectura, perfiles, proveedores, dependencias y matriz de compatibilidad.
3. BUILT: ambos artefactos fueron generados en sus entornos nativos objetivo.
4. VERIFIED: se calcularon hashes, se validaron manifiestos, firmas, metadatos y correspondencia de pareja.
5. READY: pareja completa, verificada y autorizada para distribución.
6. FAILED: fabricación o validación fallida.
7. REVOKED: pareja previamente fabricada que el propietario ha revocado.

Solo se permite CREATED -> PREPARING -> BUILT -> VERIFIED -> READY. Cualquier fallo antes de READY conduce a FAILED. Una pareja READY puede pasar a REVOKED por decisión del propietario, pero nunca debe modificarse silenciosamente para reutilizar sus identificadores.

La pareja no puede marcarse READY si falta uno de los dos artefactos, si no coincide copy_id/versión, si la firma falla, si los hashes no coinciden, si el perfil o proveedor no están aprobados o si el entorno no cumple fabricación nativa.

Los paquetes temporales, incompletos o fallidos deben mantenerse fuera del directorio de distribución. La publicación de la pareja debe ser atómica desde el punto de vista del proceso de fabricación.

## 10. Verificación en ASP-X y ASP-R

### 10.1 ASP-X

Antes de iniciar el aseguramiento, ASP-X debe:

- validar la vigencia de la licencia;
- verificar identidad, firma y compatibilidad de su manifiesto;
- validar su pertenencia a una pareja coherente;
- comprobar que el formato y backend declarados están disponibles;
- comprobar la compatibilidad exacta con los perfiles y proveedores activos.

Una licencia vigente no corrige una firma inválida ni una incompatibilidad. La validación de licencia es independiente de la autenticación de manifiestos y de la clave criptográfica de los archivos.

### 10.2 ASP-R

ASP-R debe:

- validar el formato y la autenticidad criptográfica del archivo;
- leer y validar los metadatos autenticados;
- identificar la versión/formato de recuperación que corresponde;
- rechazar versiones, formatos o parámetros no soportados;
- recuperar sin depender del registro privado ni de la licencia de ASP-X.

La confianza en un manifiesto de distribución y la autenticidad del contenido son verificaciones distintas. ASP-R no debe aceptar un archivo únicamente porque su copy_id aparezca en un manifiesto o porque su nombre coincida con una convención.

## 11. Hashes, integridad y límites

Los hashes de artefactos deben utilizar un algoritmo criptográfico aprobado, inicialmente SHA-256 como mínimo, salvo que una decisión de seguridad posterior establezca un algoritmo más adecuado. El algoritmo debe quedar identificado explícitamente en el manifiesto.

Los hashes detectan diferencias respecto de un digest de referencia, pero no autentican por sí solos la fuente del digest. Por ello, el digest debe estar cubierto por una firma válida o por otro mecanismo de autenticidad aprobado.

Los hashes de artefactos no deben confundirse con:
- autenticación AEAD del contenido de archivos;
- firma de manifiestos;
- validación de licencia;
- identidad de copia;
- controles de integridad del registro privado.

## 12. Fallos y política conservadora

Se debe rechazar la pareja o el archivo cuando exista cualquiera de estas condiciones:

- firma ausente, inválida o emitida por una clave no confiable;
- manifiesto truncado, ambiguo o con campos críticos inválidos;
- hash o tamaño no coincidente;
- copy_id o asp_version discordante entre ASP-X y ASP-R;
- plataforma, arquitectura, formato o contrato incompatibles;
- esquema de metadatos no soportado;
- metadatos del archivo no autenticados;
- versión de formato no soportada;
- contradicción entre manifiestos, metadatos y formato criptográfico.

No se deben inferir versiones, completar campos críticos por heurística ni intentar descifrar con combinaciones arbitrarias. Los errores deben quedar registrados de forma útil, sin revelar claves ni datos sensibles.

## 13. Pruebas obligatorias

El conjunto de pruebas debe cubrir, como mínimo:

1. Manifiesto canónico estable para el mismo objeto lógico.
2. Rechazo de serializaciones ambiguas y campos críticos duplicados.
3. Firma válida y verificación offline.
4. Firma alterada, ausente, truncada o con clave no confiable.
5. Rotación de clave y transición de confianza.
6. Revocación de una clave y de una pareja.
7. Hash y tamaño correctos de cada artefacto.
8. Alteración de un byte del ejecutable.
9. Coincidencia exacta de copy_id y asp_version en la pareja.
10. Rechazo de artefacto ASP-X/ASP-R intercambiado o duplicado.
11. Rechazo de plataforma/arquitectura incompatible.
12. Rechazo de formato, backend, proveedor o perfil no aprobado.
13. Metadatos de archivo autenticados y no autenticados.
14. Modificación de copy_id o versión en cabecera.
15. Recuperación sin acceso al registro privado.
16. Recuperación con licencia ASP-X expirada.
17. Ausencia de secretos en manifiestos y metadatos.
18. Fabricación interrumpida en cada etapa.
19. Imposibilidad de distribuir estados distintos de READY.
20. Publicación atómica de pareja y ausencia de artefactos parciales.
21. Registro privado consistente y detección de alteración.
22. Fallos de respaldo/almacenamiento del registro.
23. Rechazo de versiones o esquemas desconocidos.
24. Verificación de compatibilidad contra la matriz versionada.

## 14. Decisiones pendientes

Antes de implementar el contrato se deben cerrar explícitamente:

- formato de serialización canónica;
- algoritmo y formato de firma;
- custodia, rotación y revocación de claves de fabricante;
- algoritmo de hash definitivo;
- esquema formal y estrategia de evolución;
- formato binario de metadatos de archivo y su integración autenticada con fscryptography;
- tecnología y formato del registro privado;
- política de respaldo, retención y auditoría del registro;
- mecanismo de publicación atómica del paquete de distribución.

Estas decisiones no pueden resolverse implícitamente en una implementación. Deben reflejarse en la matriz de compatibilidad y en pruebas automatizadas.

## 15. Referencias normativas

- [Reglas generales](rules.md)
- [Arquitectura](architecture.md)
- [Configuración](configuration.md)
- [Seguridad](security.md)
- [Fabricación](manufacturing.md)
- [ASP-B (Builder)](builder.md)
- [Modelos de datos](data-models.md)
- [Contrato de compatibilidad](version-compatibility.md)
- [Pruebas y CI](ci-testing.md)


## 16. Estado de implementación del contrato

La primera capa de modelos y validación está implementada en `rware/asp/core/manifests.py`:

- `ArtifactManifest`: identidad y metadatos técnicos de un artefacto final.
- `PairArtifactReference` y `PairManifest`: asociación exacta de ASP-X y ASP-R.
- `validate_pair_manifests()`: correspondencia entre manifiestos individuales y referencias de pareja, incluidos identificadores, versión, destino, tamaño y digest.
- `BuildRecord`, `BuildState` y `transition_build()`: máquina de estados de fabricación con transiciones explícitas y terminales.

La validación actual exige una pareja con exactamente un artefacto ASP-X y uno ASP-R, mismo `copy_id`, versión ASP, plataforma y arquitectura. También rechaza artefactos que no declaren fabricación nativa.

En esta primera capa no se implementaban todavía canonicalización criptográfica, firma/verificación, almacén de claves, registro privado persistente, cálculo de hashes sobre ejecutables ni metadatos binarios autenticados. Las secciones posteriores documentan la evolución de los modelos y el registro. La canonicalización, el verificador criptográfico real, el almacén de claves, el cálculo de hashes sobre binarios finales y los metadatos binarios autenticados siguen pendientes.


## 17. Primera implementación de metadatos y registro

Se añadieron los modelos `SecuredFileMetadata` y `RecoveryCompatibility` en `rware/asp/core/file_metadata.py`. `validate_file_metadata()` compara exactamente versión ASP, `copy_id`, formato, versión de formato, esquema de metadatos y backend. Los parámetros de formato se limitan a pares escalares, con nombres únicos y rechazo de nombres asociados a secretos, credenciales, licencias o contenido de archivos.

La validación es estructural: **no autentica metadatos ni demuestra que pertenezcan a un archivo cifrado**. Esa garantía requiere que fscryptography incorpore los metadatos como datos autenticados y que ASP-R verifique el contenido antes de confiar en ellos.

Se implementó `JsonlBuildRegistry` como registro privado inicial basado en eventos JSONL append-only. Persiste snapshots de `BuildRecord`, valida el historial al abrirse, rechaza transiciones inválidas, detecta líneas incompletas y ejecuta `fsync` después de cada evento. En POSIX crea el archivo con permisos de propietario y exige un directorio sin acceso de grupo/otros.

**Límites conocidos del registro inicial:** está diseñado para un único proceso escritor de ASP-B; no proporciona transacciones multi-proceso, firma, cifrado ni resistencia criptográfica frente a un atacante que pueda modificar y reescribir el archivo. Debe protegerse mediante permisos del sistema operativo, respaldos y controles administrativos. Una futura implementación puede sustituirlo por una base NoSQL sin cambiar el contrato lógico.

`CompatibilityContract` y `validate_pair_compatibility()` validan que ambos artefactos coincidan exactamente con la matriz aprobada en versión ASP, plataforma, arquitectura, formato, esquema, contrato de proveedor, perfil, versión de fscryptography y backend. La validación también exige que los artefactos hayan sido fabricados nativamente.

Estas implementaciones no incorporan todavía canonicalización firmable, firma digital, cálculo de digest sobre ejecutables reales, metadatos binarios integrados en fscryptography ni un proceso de fabricación ASP-B completo.

El registro utiliza eventos con `schema_version` explícito y rechaza la reutilización de `pair_id` o `copy_id`, incluso después de reabrir el historial. La versión del esquema del manifiesto individual y de pareja también se valida contra `CompatibilityContract`.


Los registros de fabricación también conservan los dos `artifact_id`, sus tamaños y digests, los digests de los manifiestos individuales y el digest del manifiesto de pareja. La transición a `BUILT` exige ambos artefactos; la transición a `VERIFIED` exige además los manifiestos y el digest de pareja. Por ello, el estado `READY` no puede construirse a partir de un registro que carezca de identidad e integridad declarada para ambos binarios.



## 18. Evidencia del archivo antes de READY

El ciclo persistido de fabricación conserva ahora `archive_manifest_digest`. La transición `VERIFIED → READY` exige un digest SHA-256 del manifiesto de archivo, y los estados `READY` y `REVOKED` no pueden existir sin esa evidencia. El digest identifica el inventario determinista del archivo publicado, que debe enumerar rutas relativas, roles, tamaños y digests de cada artefacto y manifiesto.

El registro JSONL evoluciona a esquema de eventos 3 para conservar el digest del manifiesto de archivo y los tres recibos de verificación de firmas. Los esquemas anteriores no se interpretan como si contuvieran estas evidencias y no existe elevación automática a `READY`.

Esta validación de modelo no calcula ni verifica por sí misma el contenido del archivo. ASP-B debe generar el inventario, calcular el digest sobre su representación canónica, publicar el directorio de pareja de forma atómica y volver a verificar el archivo final antes de solicitar la transición a `READY`.



## 19. Recibos de verificación de firmas

El modelo `ManifestSignatureEvidence` registra la verificación de los tres manifiestos: ASP-X, ASP-R y pareja. Cada recibo conserva identidad y digest del manifiesto, algoritmo de firma, digest de la firma, identificador de clave de firma, política de confianza y versión, y timestamp de verificación.

La transición a `VERIFIED` exige exactamente tres recibos cuyos identificadores y digests coincidan con los dos manifiestos de artefacto y el manifiesto de pareja. Los estados `READY` y `REVOKED` conservan los mismos recibos; no se pueden sustituir después de verificar.

El registro JSONL evoluciona a esquema 3 para conservar estos recibos. Los esquemas anteriores no se interpretan automáticamente como si contuvieran evidencia de firma.

**Límite de implementación:** `ManifestSignatureEvidence` es un recibo estructurado; no verifica firmas criptográficas. El verificador privado de ASP-B debe validar realmente la firma, la clave pública contra la política de confianza, la canonicalización y la identidad del manifiesto antes de crear el recibo. La selección del algoritmo, canonicalización, formato de firma y gestión/rotación de claves sigue pendiente. Hasta que ese verificador exista y se pruebe, ningún artefacto debe considerarse distribuible en producción aunque el modelo permita representar el estado `READY`.



## 19. Recibos de verificación de firma

El registro de fabricación conserva tres recibos estructurales de verificación: manifiesto ASP-X, manifiesto ASP-R y manifiesto de pareja. Cada recibo vincula el identificador del manifiesto, su digest SHA-256, el algoritmo de firma declarado, el digest de la firma, el identificador de clave pública, la política de confianza y su versión, y la fecha de verificación.

Los recibos deben corresponder exactamente a los digests de manifiesto conservados en los artefactos y en la pareja. No pueden agregarse antes de `VERIFIED`, cambiarse después ni tener una fecha posterior a la actualización del registro.

El modelo de datos solo valida la estructura y coherencia de esos recibos; no implementa criptografía de firma ni convierte un recibo aportado por un llamador en prueba criptográfica autónoma. ASP-B debe realizar la verificación real con una clave pública confiable y una política aprobada antes de registrar los recibos. La elección definitiva de algoritmo, formato de firma, almacenamiento y rotación de claves sigue pendiente. El esquema del registro JSONL pasa a versión 3 para conservar estos recibos; no se reinterpretan registros anteriores como verificados.



## 20. Modelo canónico del manifiesto de archivo

El núcleo compartido incorpora `ArchiveManifest` y `ArchiveEntry`. El manifiesto identifica `pair_id`, `copy_id`, `asp_version` y exactamente cinco entradas: binario ASP-X, binario ASP-R, manifiesto individual de ASP-X, manifiesto individual de ASP-R y manifiesto de pareja.

Cada entrada registra ruta relativa POSIX, rol, tamaño y digest SHA-256. Se rechazan rutas absolutas, prefijos de unidad, separadores inversos, componentes vacíos, `.` y `..`, rutas duplicadas, tamaños no positivos, digests no canónicos y roles ausentes o repetidos. Los enlaces simbólicos y archivos no regulares deben rechazarse durante el inventario físico antes de construir el modelo.

`canonical_bytes()` serializa el manifiesto con claves ordenadas, separadores compactos y entradas ordenadas por ruta. `sha256()` calcula el digest de esa representación canónica. La implementación no abre archivos ni verifica que los tamaños y digests declarados correspondan a los bytes físicos: esa comprobación pertenece al ejecutor privado ASP-B, que debe calcularlos desde los archivos reales y volver a verificar el archivo publicado.


## 21. Contrato de verificación criptográfica de manifiestos

Se incorpora `rware/asp/core/verification.py` como contrato compartido para emitir evidencia de verificación únicamente después de una comprobación criptográfica delegada:

- `SignatureVerificationRequest` transporta los bytes exactos del manifiesto, la firma y los identificadores del algoritmo, clave y política de confianza.
- `ManifestSignatureVerifier` define la interfaz que debe implementar el adaptador criptográfico privado. Este debe verificar la firma sobre los bytes recibidos y aplicar la política de algoritmos, confianza, revocación y versión.
- `verify_manifest_signature()` exige que el verificador devuelva el booleano literal `True`; calcula SHA-256 de los bytes exactos del manifiesto y de la firma, y solo entonces construye `ManifestSignatureEvidence`.
- Una respuesta falsa, ambigua o una excepción del verificador impide emitir el recibo.
- El contrato no implementa algoritmo de firma, canonicalización, almacén de claves, rotación ni política de confianza. Tampoco interpreta ni serializa manifiestos.

El llamador debe entregar los bytes exactos cubiertos por la firma. La definición de canonicalización y del formato de firma sigue pendiente de decisión formal. El verificador real y la custodia de claves pertenecen a ASP-B privado; no deben incorporarse secretos ni implementación de firma privada al repositorio público.

Las pruebas usan verificadores falsos exclusivamente para comprobar el contrato, el fail-closed y la emisión de recibos. No constituyen validación criptográfica de producción.



## 22. Perfil canónico de manifiestos ASP-CJ1

Se establece el perfil determinista inicial **ASP-CJ1** para obtener los bytes que identifican manifiestos antes de firmarlos. No selecciona algoritmo ni formato de firma.

- Identificador explícito incorporado a los bytes: `canonicalization_profile: "ASP-CJ1"`.
- Codificación UTF-8, JSON sin BOM.
- Claves de objetos ordenadas lexicográficamente por puntos de código Unicode; separadores compactos `,` y `:`; caracteres Unicode emitidos sin escape innecesario.
- No se convierten claves de objeto a texto: las claves deben ser strings.
- Los valores admitidos son null, booleanos, enteros seguros, strings, arrays/tuplas, objetos y enums representados por su valor.
- Se rechazan todos los valores de punto flotante para evitar diferencias de representación entre runtimes.
- Los timestamps deben ser timezone-aware; se normalizan a UTC, con seis dígitos de microsegundos y sufijo `Z`.
- Los manifiestos llevan un campo `manifest_type` que separa dominios: `ASP_ARTIFACT_MANIFEST`, `ASP_PAIR_MANIFEST` y `ASP_ARCHIVE_MANIFEST`.
- `canonicalization_profile` y `manifest_type` son campos reservados; el payload no puede proporcionarlos ni sobrescribirlos.
- Las referencias de pareja se ordenan por rol; las entradas del archivo se ordenan por ruta POSIX. El orden de entrada no cambia la representación.
- El digest de la representación canónica es SHA-256, en hexadecimal minúsculo. Este digest es distinto del digest del binario contenido en el manifiesto.

La implementación normativa Python está en `rware/asp/core/canonical.py`. `ArtifactManifest`, `PairManifest` y `ArchiveManifest` exponen bytes canónicos y digest. Los vectores congelados de `tests/test_asp_canonical_vectors.py` fijan bytes y SHA-256 esperados para los tres tipos de manifiesto.

La implementación de referencia independiente `tests/asp_cj1_reference.mjs` reproduce la serialización y el hash con JavaScript/Node.js, sin importar ni ejecutar código Python. Comprueba los mismos tres digests congelados. El workflow `ASP core MVP` ejecuta esta comprobación con Node.js 22 antes de la matriz Python. La referencia usa ordenación por puntos de código Unicode y rechaza números que no sean enteros seguros.

**Límite normativo:** ASP-CJ1 es un perfil propio y versionado, no una declaración de conformidad con RFC 8785/JCS. Su uso para firmas queda condicionado a que el formato del manifiesto identifique explícitamente este perfil. No se deben firmar manifiestos usando una canonicalización implícita o distinta.

La elección de algoritmo/formato de firma y la política de claves de fabricante permanecen pendientes. La serialización general de inventarios ASP no sustituye ASP-CJ1 ni debe reutilizarse como bytes firmables sin declarar el perfil.


## 23. Validación del inventario físico del archivo

Se amplía el contrato compartido de archivo con `ArchiveFileObservation` y `validate_archive_inventory()`. El verificador recibe observaciones producidas por el escáner privado y comprueba, sin realizar IO, que:

- Cada ruta observada es relativa POSIX y no contiene componentes ambiguos.
- No hay rutas duplicadas.
- Todas las entradas file-like observadas son archivos regulares; enlaces simbólicos y entradas especiales bloquean la validación.
- El conjunto de rutas observadas coincide exactamente con las cinco rutas declaradas por `ArchiveManifest`: no se aceptan archivos ausentes ni archivos adicionales.
- Para cada ruta coinciden exactamente rol, tamaño y digest SHA-256.

El escáner debe enumerar todos los archivos, enlaces y entradas especiales del directorio de archivo; las carpetas contenedoras no se incluyen como observaciones. Los archivos no declarados se representan con rol `None` para que el validador pueda rechazarlos como contenido adicional. Los enlaces y entradas especiales se representan sin tamaño, digest ni rol.

Este contrato no lee archivos, calcula hashes, resuelve enlaces ni autentica la fuente de las observaciones. ASP-B privado debe producirlas a partir de una exploración física segura, calcular SHA-256 sobre los bytes reales y volver a explorar el directorio después de publicarlo. La validación de inventario es una condición necesaria, no suficiente, para `READY`.

La publicación sigue siendo responsabilidad exclusiva del componente privado: staging aislado por `build_id`, destino inexistente, publicación atómica no-overwrite del directorio completo en el mismo volumen, verificación posterior del destino y solo entonces transición persistida a `READY`. Si no existe una primitiva segura de publicación atómica en el entorno, el proceso debe fallar cerrado; no se permite publicar ASP-X y ASP-R por separado ni recurrir a una secuencia de copias visibles parcialmente.

Las pruebas del contrato cubren inventario exacto, rutas ausentes/adicionales/duplicadas, discrepancias de rol/tamaño/digest, enlaces simbólicos y entradas no regulares. No simulan una publicación física ni sustituyen las pruebas nativas del ASP-B privado.
