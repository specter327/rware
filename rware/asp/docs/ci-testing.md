# ASP — Integración continua y estrategia de pruebas

## 1. Objetivo

ASP utilizará GitHub Actions y runners de GitHub para ejecutar pruebas automatizadas de forma continua. La integración continua debe detectar regresiones en el núcleo agnóstico, contratos, proveedores, clasificación, ASP-B y las aplicaciones ASP-X/ASP-R conforme se incorpore su implementación.

La existencia de workflows no constituye por sí sola evidencia de compatibilidad. Los resultados deben asociarse a commits, plataformas, arquitecturas, versiones de Python y perfiles probados.

## 2. Eventos de ejecución

Los workflows de ASP deberán ejecutarse, como mínimo, en:

- Pull requests dirigidos a las ramas de integración autorizadas.
- Pushes a las ramas de desarrollo e integración configuradas.
- Ejecución manual mediante `workflow_dispatch`.
- Ejecuciones programadas para pruebas ampliadas cuando la duración o el coste lo justifiquen.

Los cambios documentales pueden ejecutar validaciones de formato y enlaces sin exigir pruebas funcionales que todavía no tengan implementación. Los cambios de código deben ejecutar las suites afectadas y las pruebas de regresión correspondientes.

Los workflows de ASP deben poder distinguirse de los workflows existentes de rware. No se debe modificar accidentalmente la cobertura ni los comandos de pruebas de rware.

## 3. Runners y plataformas iniciales

La validación inicial utilizará runners nativos de GitHub Actions para Windows y GNU/Linux:

- `windows-latest` para pruebas del proveedor Windows.
- `ubuntu-latest` para pruebas del proveedor GNU/Linux.

Cada proveedor se prueba en su plataforma nativa. Las pruebas específicas de una plataforma no deben simularse como evidencia de conformidad de la otra.

La matriz de versiones de Python, versiones de Windows, distribuciones GNU/Linux y arquitecturas se fijará en los perfiles de plataforma y en la configuración de CI cuando se determine la matriz oficial de soporte.

No se declarará soporte de macOS por incluir un runner de macOS. Android/Termux requerirá una estrategia de runner y hardware compatible; no se considerará validado por una ejecución Linux genérica.

## 4. Niveles de prueba

### 4.1 Validación estática y documental

- Sintaxis y formato de archivos de configuración.
- Enlaces internos de la documentación.
- Consistencia de identificadores y referencias cuando existan herramientas para validarlos.
- Análisis estático y comprobación de tipos cuando se incorporen al proyecto.

### 4.2 Pruebas unitarias del núcleo

- Modelos normalizados.
- Validación de datos.
- Clasificación agnóstica.
- Reglas de elegibilidad y protección.
- Resolución de capacidades.
- Manejo de errores y resultados parciales.
- Estados, cancelación y reintentos.
- Serialización de reportes.

Estas pruebas deben ejecutarse sin depender de APIs nativas ni de unidades reales.

### 4.3 Pruebas de contrato

Cada implementación debe superar una suite común de conformidad para:

- Descriptor y versión de contrato.
- Declaración de capacidades.
- Tipos de resultado normalizados.
- Evidencias y procedencia.
- Traducción de errores.
- Resultados parciales.
- Revalidación de identidad.
- Detección de límites.
- Liberación de recursos.

La suite común se ejecutará contra cada proveedor en su runner nativo.

### 4.4 Pruebas de integración por plataforma

- Descubrimiento de unidades mediante psutil.
- Enriquecimiento con información nativa.
- Identificación de unidad principal, secundaria y desconocida.
- Montajes y límites del sistema de archivos.
- Tipos de entrada y metadatos.
- Actividad y consistencia de archivos.
- Cambios de topología y desconexión.
- Reportes con evidencia trazable.

### 4.5 Pruebas de ASP-B

ASP-B se prueba ejecutando su código fuente, nunca mediante un binario fabricado de ASP-B. Las pruebas utilizarán entradas, herramientas simuladas y directorios temporales.

Se verificarán el flujo de fabricación, identidad de pareja, metadatos, hashes, estados, registro, archivo y reentrega. La CI no tendrá acceso a claves de producción, licencias reales, registros privados de fabricación ni al archivo de copias de producción.

### 4.6 Pruebas de ASP-X y ASP-R

Cuando se incorpore la implementación, se probarán por separado:

- ASP-X: selección, clasificación, autorización, aplazamiento, reintentos, integridad y ejecución controlada.
- ASP-R: detección automática, verificación criptográfica, recuperación y preservación de datos no compatibles.

Las pruebas destructivas o de transformación se limitarán a árboles temporales, volúmenes virtuales desechables o imágenes de disco de prueba. Nunca se ejecutarán contra el sistema operativo del runner ni contra datos reales.

## 5. Política de seguridad de CI

- Los workflows no deben operar sobre discos físicos ni particiones del runner.
- No se ejecutarán pruebas de aseguramiento sobre directorios del sistema, perfiles reales ni rutas fuera del sandbox temporal.
- Las pruebas de clasificación del sistema utilizarán fixtures y entornos controlados.
- Las pruebas de volúmenes usarán VHD/VHDX, imágenes loopback u otros dispositivos virtuales desechables solo cuando el runner permita su uso seguro.
- No se requieren privilegios elevados para la suite ordinaria. Una prueba que los requiera debe aislarse y justificarse.
- No se almacenarán claves criptográficas, licencias de producción, secretos ni credenciales privadas en logs o artefactos de CI.
- Los permisos de `GITHUB_TOKEN` se limitarán al mínimo necesario; las pruebas ordinarias serán de solo lectura.
- No se ejecutará código no confiable de pull requests con secretos disponibles.
- Los artefactos de prueba no contendrán datos personales ni material de producción.

## 6. Resultados y criterios de aceptación

Cada ejecución debe dejar visible:

- Commit probado.
- Workflow y job.
- Runner y sistema operativo.
- Versión de Python.
- Proveedor y versión de contrato.
- Perfil y capacidades ejercitadas.
- Pruebas ejecutadas, omitidas y fallidas.
- Motivo de cualquier omisión.

Un proveedor no se considera conforme si no supera las pruebas obligatorias de su perfil. Una prueba omitida no equivale a una prueba aprobada.

Los fallos de pruebas obligatorias deben impedir que el cambio se considere validado. Las excepciones temporales deben documentarse, tener alcance y responsable explícitos y no convertirse en una aprobación implícita.

## 7. Organización de workflows

La implementación podrá separar workflows por responsabilidad, evitando duplicar matrices innecesariamente:

- `asp-quality.yml`: validación estática y documental.
- `asp-core-tests.yml`: pruebas unitarias del núcleo agnóstico.
- `asp-provider-contracts.yml`: suite de conformidad en runners Windows y GNU/Linux.
- `asp-platform-integration.yml`: integración nativa por plataforma.
- `asp-builder-tests.yml`: pruebas de ASP-B desde código fuente.
- `asp-application-tests.yml`: pruebas funcionales de ASP-X y ASP-R.

Los nombres son una propuesta organizativa. La implementación podrá consolidar workflows si conserva separación, trazabilidad y cobertura.

## 8. Desarrollo incremental del CI

No se crearán workflows funcionales que aparenten probar componentes todavía inexistentes. A medida que se implementen contratos y MVP, se incorporarán las suites y workflows correspondientes.

La primera etapa de CI del MVP debe validar:

1. Núcleo de modelos y clasificación.
2. Adaptador psutil.
3. Contrato StorageProvider.
4. Proveedores nativos Windows y GNU/Linux.
5. Reportes de inventario y evidencias.
6. Pruebas de seguridad que garanticen que el MVP no modifica archivos ni cruza límites no autorizados.

La segunda etapa ampliará la matriz a SystemDependencyProvider, FilesystemProvider y ActivityProvider. Las pruebas de ASP-B se incorporarán cuando exista su primer módulo ejecutable desde código fuente.

La CI se considerará parte permanente del ciclo de desarrollo, no una validación final previa a la distribución.

## 9. Workflow inicial implementado

El workflow `.github/workflows/asp-core.yml` ejecuta la suite del núcleo en `ubuntu-latest` y `windows-latest`, con Python 3.11, 3.12, 3.13 y 3.14. Comprueba los modelos, validación, serialización, clasificador, proveedor local de solo lectura y arranque de la CLI.

Esta primera matriz no constituye todavía conformidad de proveedores nativos de almacenamiento ni valida el descubrimiento completo de volúmenes. Los workflows de contrato e integración nativa se incorporarán cuando existan esas implementaciones.

## 10. Validación de distribuciones GNU/Linux

La matriz inicial de CI usa `ubuntu-latest` como runner nativo de integración. Ese runner permite validar el código en la imagen concreta proporcionada por GitHub, pero no representa una prueba de compatibilidad universal con GNU/Linux.

La selección de distribuciones, versiones, arquitecturas, perfiles versionados y estados de soporte se define en [gnu-linux-distribution-matrix.md](gnu-linux-distribution-matrix.md).

Cuando se aprueben las primeras combinaciones de producto, CI deberá separar:
- pruebas unitarias y de contrato basadas en fixtures;
- pruebas nativas del runner, registrando la distribución real;
- pruebas de userspace en contenedores para los casos que puedan validarse así;
- pruebas en máquinas virtuales para firmware, arranque, particiones y topología;
- pruebas en hardware físico cuando el nivel de soporte lo requiera.

Las imágenes de CI deben fijarse a versiones concretas o digests reproducibles. Los contenedores no sustituyen la validación de firmware, NVRAM, cadena de arranque ni identidad del host. Los resultados se asocian siempre al perfil, commit, versión de ASP y combinación exacta probada.

## 9. Conformidad y ciclo de vida de perfiles

La CI debe probar perfiles versionados e inmutables, selección contra plataforma observada, canonicalización del baseline, desviaciones compatibles y bloqueantes, invalidación de caché, revalidación durante el recorrido, actualización sin cambios en caliente y rollback. Los fixtures deben cubrir cambios de topología y dependencias, además de perfiles no aprobados. Los criterios normativos se detallan en [Ciclo de vida de perfiles y control de desviaciones](profile-lifecycle-and-drift.md).

## 10. Pruebas de compatibilidad entre versiones

La CI debe probar parejas válidas e inválidas, `copy_id` y versiones discordantes, manifiestos alterados, esquemas desconocidos, contratos incompatibles, perfiles no aprobados, dependencia criptográfica incorrecta, recuperación histórica y recuperación sin licencia vigente. Los resultados de conformidad deben vincularse a la versión ASP y matriz exactas. Véase [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).


## 11. Manifiestos y fabricación verificable

La CI debe validar canonicalización, firmas, hashes, coincidencia de identidad de pareja, metadatos autenticados, estados de fabricación, publicación atómica y recuperación independiente del registro privado. La matriz completa de pruebas se define en [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md).

## Metadatos y registro de fabricación

La CI incluye pruebas de rechazo por incompatibilidad exacta de metadatos, parámetros sensibles o malformados, duplicación de identificadores de fabricación, transiciones inválidas, historial truncado, persistencia/reapertura y rutas simbólicas del registro. También debe cubrirse la validación contra la matriz de compatibilidad y la exigencia de fabricación nativa.

La CI estructural no reemplaza pruebas criptográficas de autenticación de metadatos, firma de manifiestos ni seguridad operacional del registro; estas se añadirán cuando se implementen esos mecanismos.


## 12. Archivo y publicación de parejas

Las pruebas del ciclo de fabricación deben verificar que `BUILT` exige ambos artefactos, `VERIFIED` exige los manifiestos y digests correspondientes, y `READY` exige además el digest SHA-256 del manifiesto de archivo. Deben probarse digests ausentes o malformados, cambios de identidad tras la verificación, archivo incompleto, colisiones de destino, publicación no atómica, caída entre publicación y registro, y reconciliación posterior.

La CI pública valida contratos y modelos con fixtures. Las pruebas que requieren claves privadas de firma, entornos nativos de producción o archivo maestro se ejecutan en el entorno privado del propietario y nunca exponen secretos ni artefactos de producción.



## 13. Verificación criptográfica de manifiestos

La implementación debe probar firmas válidas e inválidas, alteración de manifiestos, claves desconocidas, claves revocadas, política de confianza incorrecta, versiones de política no aprobadas, algoritmos no permitidos, canonicalización ambigua, firma de otro artefacto y replay de recibos. También debe comprobar que los tres recibos se corresponden exactamente con ASP-X, ASP-R y pareja, y que no pueden cambiar después de `VERIFIED`.

Las pruebas de modelos solo demuestran consistencia estructural de los recibos. La aceptación requiere pruebas del verificador criptográfico real y de la gestión de claves en el entorno privado.
