# ASP-B — ASP Builder

## 1. Identidad y naturaleza

ASP-B (ASP Builder) es la herramienta interna de fabricación de ASP, reservada operativamente al propietario y ejecutada desde el entorno de desarrollo.

ASP-B no se compila, no se empaqueta como ejecutable distribuible y no forma parte de la pareja entregada al usuario. Su ejecución requiere el entorno de desarrollo y el intérprete/dependencias definidos para la herramienta. El código fuente de ASP-B no forma parte de la pareja distribuible. Su visibilidad sigue la configuración del repositorio rware y no debe suponerse privada si el repositorio es público.

ASP-B no es ASP-X ni ASP-R y no participa en las operaciones de aseguramiento o recuperación de archivos del usuario.

## 2. Objetivo

ASP-B coordina el proceso controlado de fabricación de parejas ASP-X/ASP-R. Su responsabilidad es producir artefactos distribuibles verificables, registrar su identidad y conservar exactamente la pareja fabricada para futuras reentregas.

La fabricación de los artefactos de destino debe cumplir el requisito de compilación nativa. ASP-B no debe convertir la fabricación cruzada en una alternativa al uso del sistema operativo y hardware correspondientes a cada plataforma y arquitectura objetivo.

## 3. Actor y control de acceso

- El único actor autorizado para utilizar ASP-B es el propietario.
- ASP-B, su configuración interna, herramientas auxiliares y registros no se distribuyen al usuario como parte de la pareja ASP-X/ASP-R. La visibilidad de sus fuentes sigue la configuración del repositorio.
- Los procesos de fabricación deben ejecutarse con permisos mínimos suficientes.
- ASP-B no debe incluir secretos de producción en el código fuente ni en los registros ordinarios.
- La autorización de uso de ASP-B es independiente de las licencias que ASP-X valide durante su operación.

La autenticación del propietario, el almacenamiento de credenciales y la protección del entorno de fabricación quedan sujetos a una especificación de seguridad interna.

## 4. Responsabilidades

ASP-B coordina, como mínimo:

1. Selección explícita de la versión de ASP.
2. Selección de plataforma y arquitectura objetivo.
3. Validación de disponibilidad e integridad de los recursos de entrada.
4. Comprobación del entorno nativo de fabricación.
5. Preparación y ejecución del proceso de fabricación de ASP-X y ASP-R.
6. Asignación de un identificador único de copia.
7. Incorporación de metadatos de versión e identificación de copia.
8. Verificación de que ambos artefactos forman una pareja coherente.
9. Cálculo y comprobación de identificadores de integridad de los artefactos.
10. Registro de fabricación.
11. Archivo inmutable de la pareja exacta.
12. Publicación interna como disponible para entrega, solo tras completar y verificar todos los pasos anteriores.
13. Localización y reentrega de una copia previamente archivada, sin reconstruirla.

ASP-B coordina estas operaciones; no debe implementar por sí mismo algoritmos criptográficos de fscryptography ni alterar el comportamiento funcional de ASP-X/ASP-R.

## 5. Fabricación nativa

Cada artefacto debe fabricarse en un entorno nativo correspondiente a su plataforma y arquitectura objetivo. ASP-B debe identificar y registrar, como mínimo, el sistema operativo, la arquitectura, la versión del entorno de fabricación y las herramientas relevantes.

No debe declarar como nativa una fabricación cruzada ni ocultar que el entorno no corresponde al objetivo.

Si ASP-B se ejecuta desde un entorno que no coincide con el objetivo, debe delegar la fabricación a un entorno nativo autorizado y verificar el resultado recibido. Esa delegación no elimina el requisito de que la fabricación efectiva ocurra en el sistema operativo y hardware correspondientes.

Las plataformas y arquitecturas admitidas se habilitarán únicamente después de definir sus procedimientos y superar las pruebas de fabricación.

## 6. Pareja y ciclo de fabricación

La unidad indivisible de fabricación es la pareja formada por ASP-X y ASP-R de la misma versión. Ambos artefactos comparten el mismo identificador de copia.

Estados mínimos:

- `REQUESTED`: solicitud de fabricación creada.
- `VALIDATING`: comprobaciones previas en curso.
- `BUILDING`: fabricación en curso.
- `VERIFYING`: validación de artefactos y correspondencia.
- `ARCHIVING`: conservación de los artefactos exactos.
- `REGISTERING`: registro de la fabricación.
- `AVAILABLE`: pareja completa, archivada y registrada, lista para entrega.
- `FAILED`: proceso fallido; no distribuible.
- `INTERRUPTED`: proceso interrumpido; requiere reconciliación antes de reanudarse o descartarse.

No se permite que un artefacto aislado o una pareja incompleta alcance el estado `AVAILABLE`.

El procedimiento de recuperación ante interrupciones debe verificar el estado real de los artefactos y del registro antes de continuar. No debe reutilizar un identificador de copia si la fabricación ya produjo artefactos asociados a él.

## 7. Identidad, metadatos e integridad

Cada pareja fabricada recibe un identificador único e irrepetible. La identificación se incorpora a ambos artefactos junto con la versión de software.

ASP-B debe producir un manifiesto interno que relacione:

- Identificador de copia.
- Versión de ASP.
- Identidad de ASP-X y ASP-R.
- Plataforma y arquitectura objetivo.
- Identidad del entorno de fabricación.
- Hash criptográfico de cada artefacto.
- Resultado de las verificaciones.
- Estado de archivo y registro.

El algoritmo de hash, el formato del manifiesto y su mecanismo de protección se definirán en el diseño técnico. El manifiesto interno no debe contener claves de usuario ni secretos de licencia.

Los metadatos de identificación no sustituyen los mecanismos de verificación criptográfica de los archivos asegurados por fscryptography.

## 8. Archivo y reentrega

ASP-B debe conservar los artefactos exactos que se entregaron. La estructura conceptual se define en [manufacturing.md](manufacturing.md).

Una reentrega recupera la pareja archivada por su identificador de copia y verifica su integridad antes de ponerla a disposición del propietario. No se vuelve a compilar una versión histórica para simular la copia original.

La política de respaldo, redundancia, retención y recuperación del archivo se definirá por separado.

## 9. Registro

ASP-B registra las transiciones de estado y el resultado de cada fabricación. El registro es privado, pertenece al propietario y no se entrega con ASP-X/ASP-R.

El registro no es una dependencia operativa de ASP-R: la recuperación de archivos previamente asegurados no debe requerir acceso al registro interno ni a ASP-B.

El formato vigente es JSONL esquema 3. La integración de ASP-B debe utilizar `ProcessSafeJsonlBuildRegistry`: bloquea el diario mediante un archivo de lock del sistema operativo, recarga el historial bajo el bloqueo antes de cada operación y serializa escritores concurrentes de procesos distintos. El registro requiere un directorio privado controlado por el propietario. No es una base de datos distribuida ni un registro criptográficamente inviolable.

## 10. Pruebas de ASP-B

Las pruebas de ASP-B se ejecutarán desde el código fuente y en entornos de prueba aislados. Como mínimo deben verificar:

- Validación de versiones y objetivos.
- Rechazo de entornos no nativos.
- Asignación única de identificadores.
- Asociación de una misma identidad a ASP-X y ASP-R.
- Rechazo de parejas con versiones distintas.
- Verificación de hashes y metadatos.
- Transiciones válidas de estado.
- Ausencia de estado disponible ante fallo o interrupción.
- Archivo exacto y reentrega de los mismos bytes.
- Detección de alteración, pérdida o sustitución de artefactos archivados.
- Reconciliación segura de procesos interrumpidos.
- Ausencia de secretos en registros y manifiestos.

Las pruebas unitarias no ejecutarán una fabricación real ni accederán a credenciales, licencias o archivos de producción. Las pruebas de fabricación nativa utilizarán artefactos de prueba y entornos desechables.

## 11. Decisiones pendientes

- Estructura del código fuente y módulos internos de ASP-B.
- Interfaz de uso del propietario.
- Método de autenticación y autorización.
- Mecanismo de delegación a entornos nativos.
- Herramientas de compilación y empaquetado por objetivo.
- Formato y algoritmo de identificación de copias.
- Hash, manifiesto y protección de integridad.
- Tecnología del registro.
- Reconciliación, respaldo y retención del archivo.
- Flujo de aprobación y entrega al usuario.

## 12. Control de compatibilidad antes de distribuir

ASP-B debe comprobar la matriz de compatibilidad aprobada antes de fabricar y antes de declarar una pareja disponible. Debe verificar artefactos, versiones, `copy_id`, formatos, esquemas, contratos, perfiles, proveedores, dependencia criptográfica, entorno nativo, hashes y pruebas de recuperación. La fabricación debe abortar ante cualquier diferencia no aprobada. Véase [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).


## Manifiestos y transición a READY

ASP-B debe generar y validar manifiestos individuales y de pareja, firmarlos, verificar hashes de los artefactos finales y registrar cada transición de fabricación. No debe publicar ni declarar distribuible una pareja que no haya alcanzado `READY`. El registro privado es independiente de los manifiestos entregados. Véase [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md).

## Registro privado y validación de compatibilidad

La implementación base `JsonlBuildRegistry` persiste el historial de fabricación en JSON Lines y valida las transiciones al cargarlo. Para el flujo real de ASP-B debe utilizarse `ProcessSafeJsonlBuildRegistry`, que adquiere un bloqueo de archivo del sistema operativo y recarga el diario dentro de la sección crítica antes de leer o modificarlo. Cada evento se sincroniza con `fsync`. El mecanismo coordina procesos sobre sistemas de archivos locales compatibles; no es un lock distribuido ni aporta resistencia criptográfica frente a un administrador o atacante con capacidad de modificar el almacenamiento. El directorio y archivo deben permanecer bajo control exclusivo del propietario.

ASP-B debe validar los manifiestos contra `CompatibilityContract` antes de permitir el estado `VERIFIED`. La futura firma digital y verificación de hashes de los binarios finales seguirán siendo requisitos previos a `READY`; los modelos actuales no simulan esas garantías.


## 13. Integración en el repositorio rware

ASP-B forma parte del código de rware bajo `rware/asp/builder/`. No se distribuye como parte de ASP-X/ASP-R, pero su código fuente sigue la visibilidad configurada para el repositorio rware. El propietario conserva el control operativo de la fabricación y de los recursos de producción.

Las claves privadas, credenciales, archivos de configuración con secretos, registros de fabricación y archivos maestros de parejas no deben incorporarse al repositorio. Las claves se cargan explícitamente desde almacenamiento controlado por el propietario; la configuración pública solo contiene identificadores de política y referencias no secretas.

## 14. Ciclo de vida persistido y subfases operativas

La máquina de estados persistida en `BuildRecord` es la autoridad del registro. Las fases detalladas de este documento son subfases operativas y no deben introducir estados persistidos alternativos:

| Estado persistido | Fase operativa | Requisito |
|---|---|---|
| `CREATED` | REQUESTED | Identificadores irrepetibles asignados antes de fabricar. |
| `PREPARING` | VALIDATING | Matriz, fuentes, dependencias y entorno nativo validados. |
| `PREPARING` | BUILDING | Fabricación de ambos artefactos en staging aislado. |
| `BUILT` | BUILD COMPLETE | Ambos binarios finales identificados por tamaño y digest. |
| `VERIFIED` | VERIFYING | Manifiestos de artefacto y pareja validados y firmados; pruebas aprobadas. |
| `VERIFIED` | ARCHIVING | Archivo temporal completo, inventariado y verificado. |
| `READY` | REGISTERED / AVAILABLE | Archivo final publicado atómicamente y su manifiesto de archivo verificado; transición persistida. |
| `FAILED` | FAILED | Fallo terminal de esa fabricación; el identificador no se reutiliza. |
| `REVOKED` | REVOKED | Copia previamente lista retirada de distribución, sin alterar sus bytes archivados. |

`INTERRUPTED` es una condición de ejecución, no un estado persistido adicional. Al reiniciar, ASP-B debe reconciliar el último evento persistido con staging, archivo y manifiestos. Nunca debe inferir `READY` únicamente por encontrar dos ejecutables en disco.

## 15. Protocolo de fabricación nativa

El coordinador privado ASP-B prepara una solicitud inmutable que contiene `build_id`, `pair_id`, `copy_id`, versión, plataforma, arquitectura, matriz aprobada, revisión exacta de fuentes y referencias de dependencias. Los identificadores se generan antes de compilar porque deben incorporarse a ambos artefactos.

El ejecutor nativo recibe esa solicitud y solo debe operar en el entorno SO/hardware correspondiente. Antes de aceptar su resultado, ASP-B comprueba:
- Identidad de solicitud y objetivo, sin permitir que el ejecutor cambie versión o `copy_id`.
- Revisión de fuentes y dependencias esperadas.
- Evidencia de entorno nativo y herramientas aprobadas.
- Salidas limitadas al directorio de staging asignado.
- Artefactos regulares, no enlaces simbólicos, con nombres y roles esperados.
- Ausencia de archivos adicionales no declarados.

La identidad declarada por un ejecutor no es por sí sola una atestación confiable. El propietario debe controlar físicamente o administrativamente el entorno nativo y verificar el resultado allí. No se habilita una plataforma hasta que su procedimiento y hardware objetivo hayan superado pruebas.

## 16. Publicación atómica y archivo de parejas

La fabricación se realiza en un directorio de staging privado y exclusivo de `build_id`. Los dos ejecutables, manifiestos y resultados se verifican antes de preparar el archivo definitivo.

El manifiesto de archivo debe enumerar de forma determinista cada archivo relativo, su rol, tamaño y digest; rechazar rutas absolutas, componentes `..`, enlaces simbólicos, entradas duplicadas y archivos no declarados. Su digest SHA-256 se guarda como `archive_manifest_digest` en `BuildRecord`.

La publicación se realiza como una única operación atómica de directorio dentro del mismo volumen, con destino inexistente. No se permite publicar primero ASP-X y después ASP-R en ubicaciones visibles por separado. Si la plataforma no ofrece una operación segura de publicación no-overwrite, la fabricación no puede alcanzar `READY`.

La transición `VERIFIED → READY` exige el digest del manifiesto de archivo verificado. El registro persistente se actualiza después de confirmar la publicación y la lectura de verificación del archivo final. Si falla el registro después de publicar, la pareja queda en estado de reconciliación y no debe entregarse hasta que el registro y el archivo concuerden.

## 17. Reconciliación y reentrega

Al iniciar ASP-B, se deben detectar fabricaciones sin cierre:
- Staging sin evento final: validar si puede descartarse; no reanudar una compilación con identidad ambigua.
- Archivo publicado sin estado `READY`: verificar manifiestos y registro; bloquear entrega hasta reconciliar.
- Registro `READY` con archivo ausente o alterado: marcar incidencia crítica y bloquear reentrega.
- Registro `FAILED` o `REVOKED`: nunca reabrir esa identidad como una fabricación nueva.

La reentrega copia los bytes archivados; no recompila. Antes de entregar, ASP-B verifica el manifiesto de archivo, los digests de ambos binarios, los manifiestos firmados y la correspondencia de `copy_id`. La copia entregada debe conservar los mismos bytes y metadatos que el archivo maestro.



## 18. Verificación de firmas de manifiestos

Antes de registrar `VERIFIED`, el proceso privado debe verificar criptográficamente las firmas de los manifiestos ASP-X, ASP-R y pareja. Debe validar la representación canónica exacta, firma, clave pública, política de confianza y estado de autorización de esa clave. Los tres resultados se registran mediante `ManifestSignatureEvidence`, vinculados a los digests exactos de los manifiestos.

El modelo público solo valida la estructura y correspondencia de esos recibos; no realiza la verificación criptográfica. ASP-B no debe construir recibos a partir de valores declarados por el ejecutor nativo ni aceptar un booleano de éxito no autenticado. El recibo solo puede generarse a partir del resultado del verificador privado confiable.

Hasta que se implementen y prueben canonicalización, firma, almacén de claves y verificación, la ruta de fabricación debe permanecer deshabilitada para distribución de producción.


## 19. ASP-B integrado en rware

La decisión de integración sustituye la separación anterior: ASP-B se implementa dentro de `rware/asp/builder/` y forma parte del proyecto rware. No es un ejecutable distribuible; es una herramienta de fabricación invocada por el propietario desde el entorno de desarrollo. Si el repositorio rware es público, el código de ASP-B también es público. No se deben describir estos módulos como privados ni asumir confidencialidad del repositorio.

La implementación inicial incorpora detección del entorno nativo, validación estricta de plataforma/arquitectura, ejecución de comandos sin shell, hash SHA-256 de artefactos estables y escaneo físico del archivo sin seguir enlaces o reparse points. La publicación de directorios utiliza `renameat2(RENAME_NOREPLACE)` en Linux y `os.rename` en Windows; los demás hosts fallan de forma cerrada. El destino debe estar en el mismo volumen y no existir previamente.

La orquestación de fabricación, el adaptador PyInstaller, la firma Ed25519, la verificación de archivo, la reentrega y la reconciliación ya cuentan con implementación inicial. La producción real sigue condicionada a disponer de las aplicaciones ASP-X/ASP-R y sus dos especificaciones `.spec`, definir una matriz de compatibilidad aprobada y probar la cadena completa en Windows y GNU/Linux.


## 20. Orquestación implementada y adaptadores

El paquete `rware.asp.builder` incorpora ahora:

- `BuildCoordinator`: asigna identidades, valida el host nativo, ejecuta el adaptador de compilación, valida los dos binarios, genera manifiestos ASP-CJ1, firma y verifica los tres manifiestos, construye el paquete de cinco entradas, publica el directorio completo sin sobrescritura y persiste la transición a `READY` solo después de la verificación posterior.
- `PyInstallerPairBuilder`: ejecuta dos especificaciones `.spec` independientes en el host nativo, aislando los directorios de trabajo de los artefactos.
- `Ed25519ManifestSigner` y `Ed25519ManifestVerifier`: firma/verificación de bytes canónicos exactos, claves explícitas y política de confianza versionada. La clave privada se inyecta o se carga desde una ruta explícita con permisos restringidos; nunca se incorpora al repositorio ni a los manifiestos.
- `verify_archived_copy`: verifica inventario, digests, canonicalización, identidad y las tres firmas antes de reentrega.
- `deliver_archived_copy`: vuelve a verificar y publica una copia exacta mediante publicación atómica no-overwrite.
- `reconcile_builds`: reconcilia registros incompletos; marca builds interrumpidos como fallidos, recupera un archivo verificado que quedó antes de persistir `READY`, y revoca registros `READY` cuyo archivo falte o no supere la verificación.

El extra opcional `builder` instala PyInstaller y `cryptography`; las dependencias de fabricación no se añaden al runtime de ASP-X/ASP-R.

**Estado actual:** existen los módulos CLI ASP-X y ASP-R, los entrypoints y las dos especificaciones PyInstaller. ASP-X permite generar una clave Base64 en un archivo nuevo con permisos POSIX 0600 y ejecutar el inventario de solo lectura; no cifra archivos porque el verificador de licencias, la identidad de copia embebida y el motor de clasificación operacional aún no están cerrados. ASP-R implementa recuperación autenticada sobre un directorio explícito: previsualiza por defecto, verifica cada archivo con fscryptography, requiere `--yes` para modificar, no sigue enlaces ni atraviesa límites de montaje y conserva el origen ante colisiones. La CLI no incorpora aún WebGUI ni descubrimiento de unidades completas.

La dependencia de fscryptography está fijada al commit semántico `5717b1539cb9d7fb95878dd95ccd4a8ccc90ecd1`, que expone `Manager.file.status.verify_encrypted()` y `Manager.file.decrypt.replace()`. La recuperación no consulta licencia ni registro privado. Esta integración es una fase controlada, no una versión lista para distribución: requiere que el CI confirme Windows/GNU-Linux, Python 3.11–3.14, pruebas reales de round-trip y fabricación PyInstaller; además faltan licencia, metadatos autenticados de versión/copia, perfiles completos, WebGUI de ASP-R y pruebas de recuperación en discos virtuales desechables.


## 21. Estado de las aplicaciones ASP-X y ASP-R

Los puntos de entrada instalables son `aspx` y `aspr`. Las especificaciones `rware/asp/specs/aspx.spec` y `aspr.spec` usan rutas absolutas derivadas de `SPECPATH`, para que PyInstaller no resuelva los entrypoints respecto al directorio de especificaciones.

ASP-X:
- `--generate-key-file PATH` crea una clave Base64 nueva mediante fscryptography, en modo exclusivo y sin sobrescribir. En POSIX fija permisos 0600.
- `--inventory-only --root DIRECTORY` conserva el inventario de solo lectura.
- `--assure-root DIRECTORY --key-file PATH` descubre archivos regulares bajo un directorio explícito, verifica cuáles ya están asegurados y presenta una previsualización por defecto. `--yes` ejecuta el aseguramiento mediante `fscryptography` y `--suffix` controla el sufijo. Esta capacidad está habilitada antes de PyArmor/licenciamiento por autorización del propietario; no valida licencia. No autoriza por sí misma unidades nativas ni sustituye la clasificación de volúmenes. No usarla sobre la unidad del sistema ni sobre datos de producción sin validar previamente el alcance.

Ejemplo de uso sobre un directorio de pruebas:

```bash
aspx --assure-root ./asp-test-data --key-file ./recovery.key
aspx --assure-root ./asp-test-data --key-file ./recovery.key --yes
aspr --recover-root ./asp-test-data --key-file ./recovery.key
aspr --recover-root ./asp-test-data --key-file ./recovery.key --yes
```

La primera ejecución de ASP-X solo previsualiza; la segunda transforma. ASP-R sigue el mismo patrón de previsualización y confirmación.

ASP-R:
- `--recover-root DIRECTORY --key-file PATH` escanea recursivamente el directorio indicado y autentica candidatos con la clave proporcionada.
- La ejecución normal es una previsualización. `--yes` autoriza la recuperación de los candidatos autenticados.
- `--suffix` permite definir la convención de nombre; `--no-suffix` desactiva el cambio de sufijo.
- Los destinos existentes nunca se sobrescriben. Los enlaces y puntos de reanálisis se omiten y los límites de montaje no se atraviesan.
- No requiere licencia de ASP-X ni el registro privado del fabricante.

La implementación actual no equivale todavía a la especificación de selección de unidades: el alcance es un directorio explícito. No ejecutar contra unidades reales ni datos de producción hasta completar la matriz de perfiles y la validación operacional.

## 22. Concurrencia del registro privado

`ProcessSafeJsonlBuildRegistry` es la implementación destinada al coordinador ASP-B cuando pueden existir más de una instancia o proceso escritor:

- Utiliza un archivo de bloqueo adyacente al diario; POSIX emplea `flock` y Windows emplea bloqueo de byte mediante `msvcrt.locking`.
- Mantiene la exclusión mutua local por hilo y por proceso.
- Recarga y valida el diario completo dentro del bloqueo antes de crear, transicionar, consultar o enumerar registros. Así, una instancia antigua no sobrescribe el estado que otra instancia ya persistió.
- Rechaza archivos de bloqueo que sean enlaces simbólicos y exige que el directorio del registro no conceda acceso a grupo u otros usuarios en POSIX.
- Mantiene el formato JSONL esquema 3 y la validación estricta de identidad, recibos, digests y transiciones.

El archivo de bloqueo debe residir junto al registro en un directorio privado. El mecanismo no debe utilizarse sobre sistemas de archivos de red ni compartidos cuya semántica de bloqueo no esté garantizada. No detecta ni repara automáticamente una alteración maliciosa del diario; los errores de integridad detienen la carga. La política de backup, retención y protección criptográfica del historial continúa pendiente.


## 23. Almacén de confianza del fabricante

`Ed25519TrustStoreVerifier` implementa la carga y evaluación de una política versionada de claves públicas. Se instancia mediante `from_json_file(path, expected_sha256=...)`; el digest esperado debe obtenerse independientemente y no desde el mismo archivo.

Cada registro contiene `key_id`, `public_key_base64`, `status` (`active` o `revoked`), `not_before`, `not_after` y `revoked_at`. Los timestamps deben incluir zona horaria. La política y versión declaradas por el almacén deben coincidir exactamente con los valores incluidos en el envelope de firma. Solo se aceptan firmas Ed25519 de claves activas y dentro de su periodo autorizado. La revocación prevalece sobre cualquier firma anterior.

Ejemplo de integración:

```python
from rware.asp.builder import (
    BuildCoordinator,
    Ed25519ManifestSigner,
    Ed25519TrustStoreVerifier,
)

verifier = Ed25519TrustStoreVerifier.from_json_file(
    "/secure/asp/trust-store.json",
    expected_sha256=trusted_digest_from_owner_configuration,
)
```

El archivo debe ser regular, no un symlink y no permitir escritura a grupo/otros en POSIX. El pin SHA-256 es un ancla externa: debe custodiarse y distribuirse por un canal independiente. Un cambio del almacén sin actualizar el pin detiene la verificación.

La clase no crea ni rota claves privadas, no distribuye políticas y no implementa HSM/ceremonias de doble control. Tampoco resuelve la confianza en el reloj del sistema usado para evaluar las ventanas temporales. Esos puntos deben cerrarse antes de fabricación de producción.


## 24. CLI de fabricación ASP-B

La interfaz de fabricación se invoca mediante `asp-build` desde el entorno de desarrollo del propietario. No forma parte de ASP-X/ASP-R ni se incluye en sus paquetes:

```text
asp-build build \
  --asp-version 3 \
  --platform gnu-linux \
  --architecture x86_64 \
  --project-root /workspace/rware \
  --archive-root /secure/asp/archive \
  --registry /secure/asp/registry/builds.jsonl \
  --compatibility-file /secure/asp/config/compatibility.json \
  --signing-key /secure/asp/keys/manufacturer-ed25519.pem \
  --signing-key-id manufacturer-key-1 \
  --trust-store /secure/asp/config/trust-store.json \
  --trust-store-sha256 <pin-independiente>
```

La CLI exige que la versión y el objetivo coincidan exactamente con el contrato de compatibilidad JSON. Ese contrato contiene los campos de `CompatibilityContract` y no admite campos adicionales ni ausentes. Las especificaciones por defecto son `rware/asp/specs/aspx.spec` y `rware/asp/specs/aspr.spec`; pueden sustituirse con `--aspx-spec` y `--aspr-spec`, siempre dentro del proyecto. La compilación debe ejecutarse en el mismo sistema operativo y arquitectura objetivo; no hay compilación cruzada.

La clave privada PEM debe ser un archivo regular, no un enlace simbólico y con permisos POSIX que excluyan grupo y otros usuarios. La CLI no acepta la clave por argumentos ni variables de entorno y nunca la imprime. El almacén de confianza se carga con el pin SHA-256 indicado explícitamente. El registro utiliza `ProcessSafeJsonlBuildRegistry`; el archivo final solo se informa si el coordinador alcanza `READY`.

La salida es un resumen JSON con versión, identificadores, objetivo, ubicación archivada y digest del manifiesto. Ante error la CLI devuelve código distinto de cero y no presenta la ejecución como distribuible. Esta interfaz no sustituye la aprobación de la matriz de compatibilidad ni la validación física del entorno nativo.

### Operación del archivo

La CLI también expone las operaciones de ciclo de vida que ya proporciona el coordinador:

- `asp-build verify --build-id ID`: vuelve a calcular el inventario y los hashes, valida los manifiestos canónicos y verifica las tres firmas contra el almacén de confianza fijado por SHA-256.
- `asp-build deliver --build-id ID --destination RUTA`: verifica primero la pareja archivada, crea una copia exacta en staging, vuelve a verificarla y la publica sin sobrescritura.
- `asp-build reconcile`: compara todos los registros persistidos con el archivo físico; completa una transición `VERIFIED` válida a `READY`, marca fabricaciones incompletas como `FAILED` y revoca registros `READY` cuyo archivo haya desaparecido o no supere la verificación.

Los tres comandos requieren `--archive-root`, `--registry`, `--trust-store` y `--trust-store-sha256`. `verify` y `deliver` requieren además `--build-id`; `deliver` requiere `--destination`. Ninguna operación entrega una pareja que no supere la verificación criptográfica y de integridad.
