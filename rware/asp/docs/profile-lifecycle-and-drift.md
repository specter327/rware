# ASP — ciclo de vida de perfiles y control de desviaciones

## 1. Propósito

Este documento define cómo ASP identifica, selecciona, valida, versiona y mantiene los perfiles de plataforma utilizados para descubrir almacenamiento y evaluar dependencias del sistema operativo y del entorno de usuarios.

Un perfil es una especificación técnica versionada de una combinación de plataforma y entorno. No es una simple colección de heurísticas ni una etiqueta inferida por el nombre de una distribución, una letra de unidad o un punto de montaje.

El perfil determina qué fuentes de evidencia son obligatorias, qué capacidades deben estar disponibles, qué condiciones permiten clasificar volúmenes y entradas, y qué desviaciones obligan a limitar o detener una ejecución.

## 2. Identidad y versionado inmutable

Cada perfil aprobado debe tener:

- `profile_id`: identificador estable y único.
- `profile_version`: versión entera incremental e inmutable.
- `profile_revision_id`: identificador único de la definición concreta.
- Plataforma, distribución/edición, versión, arquitectura de hardware y userspace.
- Kernel, libc, init, gestor de servicios y mecanismo de arranque relevantes.
- Sistemas de archivos, capas de almacenamiento y topologías admitidas.
- Fuentes de evidencia obligatorias y opcionales.
- Capacidades requeridas y sus versiones de contrato.
- Reglas de clasificación, límites, excepciones y condiciones UNKNOWN.
- Suite de conformidad y resultados de validación.
- Versión de ASP y commit de implementación validados.
- Fecha, responsable y estado de aprobación.

Una versión publicada de perfil no se modifica en el sitio. Todo cambio semántico, incluida la modificación de una fuente obligatoria, regla, umbral, capacidad, topología admitida o condición de clasificación, genera una nueva versión.

Las correcciones puramente editoriales pueden conservar la versión solo si no alteran la interpretación normativa. Deben quedar registradas y no pueden cambiar el contenido semántico de una definición ya referenciada por una ejecución.

ASP debe registrar la identidad exacta del perfil aplicado en cada ejecución y en cada informe. Una actualización de perfil no puede reinterpretar retrospectivamente una ejecución anterior.

## 3. Separación entre plataforma observada y perfil validado

El descubrimiento debe producir un descriptor de plataforma observada a partir de fuentes reales del entorno. El descriptor debe conservar valores detectados, procedencia, estado de consulta, confianza y contradicciones.

La selección del perfil se realiza comparando el descriptor observado con perfiles conocidos. No se debe elegir un perfil solo por semejanza de nombre o por pertenecer a la misma familia.

La coincidencia debe considerar, al menos:

1. Identidad y versión de plataforma.
2. Arquitectura de hardware y userspace.
3. Kernel y componentes base relevantes.
4. Init, gestor de servicios y mecanismo de arranque.
5. Sistemas de archivos y capas de almacenamiento.
6. Topología de volúmenes, montajes y namespaces.
7. Capacidades de evidencia disponibles.
8. Configuraciones especiales conocidas y limitaciones declaradas.

Los valores no detectados no se completan mediante suposiciones. Si no puede demostrarse una coincidencia suficiente, el perfil queda sin resolver y la ejecución no puede utilizar una política de clasificación más permisiva.

Un perfil candidato no equivale a perfil validado. La validación debe estar aprobada para la combinación concreta y el alcance declarado en la matriz de plataforma correspondiente.

## 4. Baseline técnico y fingerprint

Cada ejecución debe construir un baseline técnico reproducible. El baseline es un conjunto normalizado de atributos relevantes para el perfil, no un hash indiscriminado de todo el sistema.

Debe incluir, cuando sean aplicables:

- Identidad de plataforma, versión y arquitectura.
- Kernel y componentes base.
- Firmware, modo y cargador de arranque.
- Init, gestores de servicios y configuración efectiva relevante.
- Identidad de la instalación activa y del entorno de usuarios.
- Identidades nativas de volúmenes, discos lógicos y sistemas de archivos.
- Topología de montajes, relaciones padre/hijo, bind mounts, overlays y límites.
- Sistemas de archivos, opciones y características que afecten al recorrido o preservación.
- Capacidades y resultados de las fuentes de evidencia obligatorias.
- Versiones de proveedores, contratos y adaptadores.
- Estado de virtualización, contenedor, chroot o namespace, si existe.

El fingerprint debe calcularse sobre una serialización canónica, estable y versionada del baseline. Debe ser reproducible y no incluir secretos, contenido de archivos ni datos personales innecesarios.

No se debe usar el fingerprint como sustituto de la validación semántica. Dos entornos pueden tener fingerprints distintos y ser compatibles, o compartir atributos parciales y diferir en una dependencia crítica.

Los campos volátiles o no relevantes deben excluirse del fingerprint o representarse por categorías normalizadas. La política de canonicalización forma parte de la versión del perfil.

## 5. Clasificación de desviaciones

Toda diferencia entre el baseline observado y las condiciones del perfil debe registrarse como desviación identificable, con campo afectado, valor esperado, valor observado, fuente, impacto y decisión.

Se definen los siguientes resultados:

| Resultado | Condición | Efecto |
|---|---|---|
| `COMPATIBLE` | Diferencias dentro de variaciones expresamente admitidas por el perfil. | La ejecución puede continuar tras revalidar las evidencias afectadas. |
| `REVALIDATION_REQUIRED` | Cambio relevante que puede alterar la evidencia, pero puede evaluarse mediante comprobaciones definidas. | Se bloquean transformaciones del ámbito afectado hasta completar la revalidación. |
| `UNSUPPORTED` | Plataforma, componente, topología o capacidad fuera del alcance validado. | No se aplica política de transformación para el ámbito afectado. |
| `CONTRADICTORY` | Fuentes confiables se contradicen o una dependencia invalida el rol previamente asignado. | Se aplica protección conservadora y se bloquea el ámbito afectado. |
| `INCOMPLETE` | No se pudo consultar una fuente obligatoria o el inventario/evidencia no está completo. | No se autoriza clasificación amplia ni transformación en el ámbito afectado. |

No existe una regla general de «compatibilidad aproximada». Toda variación aceptada debe estar definida y probada en el perfil.

## 6. Revalidación y detección de drift

La validación no se limita al inicio de la ejecución. ASP debe comparar el entorno con el perfil en los siguientes puntos:

1. **Preflight:** antes de aceptar la ejecución, comprobar identidad, capacidades, perfil, versión y estado de soporte.
2. **Después del descubrimiento:** verificar que la topología y las dependencias observadas siguen correspondiendo al baseline.
3. **Durante el recorrido:** detectar cambios de identidad, montajes, namespaces, dependencias y estado de actividad.
4. **Antes de cada transformación:** revalidar identidad del volumen, identidad del archivo, límites, elegibilidad y evidencia necesaria.
5. **Antes de publicar el resultado:** comprobar que el origen no cambió y que la publicación corresponde al archivo y ámbito validados.
6. **Al finalizar:** producir un resumen de desviaciones, reintentos, ámbitos detenidos y estado final.

Los eventos del sistema pueden ayudar a detectar cambios, pero no sustituyen las comprobaciones previas a una transformación. La ausencia de una notificación no demuestra estabilidad.

Si se detecta drift durante una ejecución, ASP debe detener nuevas transformaciones del ámbito afectado, conservar los resultados ya completados y volver a descubrir/revalidar. No debe continuar usando evidencia obsoleta.

La revalidación debe ser acotada al ámbito afectado cuando pueda demostrarse que otros ámbitos permanecen independientes y estables. Si no puede delimitarse el impacto, se detiene la ejecución de forma global.

## 7. Política de ASP-X y ASP-R ante cambios

### 7.1 ASP-X

ASP-X solo puede iniciar aseguramiento cuando:

- Existe un perfil aprobado y aplicable.
- La versión de ASP y los proveedores cumplen el contrato validado.
- El baseline está completo para las fuentes obligatorias.
- No existen desviaciones bloqueantes.
- Los volúmenes y archivos elegibles tienen evidencia vigente.
- La licencia está vigente y validada.

Ante desviación `REVALIDATION_REQUIRED`, `UNSUPPORTED`, `CONTRADICTORY` o `INCOMPLETE`, ASP-X pausa o bloquea el ámbito afectado. No rebaja automáticamente la política, no convierte UNKNOWN en ELIGIBLE y no utiliza un perfil alternativo más permisivo como fallback.

Una licencia vigente no convierte una plataforma no soportada en compatible. Del mismo modo, la expiración de licencia no cambia el estado del perfil ni invalida datos previamente asegurados.

### 7.2 ASP-R

ASP-R debe conservar la capacidad de recuperar archivos ya asegurados aunque el perfil de la plataforma actual haya cambiado o la licencia de ASP-X haya expirado.

La recuperación no debe depender de que el entorno actual coincida con el perfil que se utilizó para asegurar. Debe depender de la compatibilidad criptográfica de la pareja ASP-R, la identificación de formato/versión y la verificación criptográfica del archivo.

El perfil actual sigue siendo relevante para delimitar un recorrido seguro, evitar atravesar límites inesperados y proteger el sistema operativo. Una desviación de perfil no autoriza a recorrer indiscriminadamente el sistema ni a transformar archivos cuya identidad o estabilidad no pueda validarse.

Si la recuperación exige una versión histórica de ASP-R, debe utilizarse la pareja inmutable de la versión correspondiente. No se debe asumir compatibilidad entre versiones.

## 8. Caché de evidencias

ASP puede reutilizar resultados de evidencia únicamente cuando el perfil defina explícitamente:

- Tipo de evidencia cacheable.
- Identidad y alcance al que se aplica.
- Tiempo máximo de vigencia o condición de expiración.
- Dependencias que invalidan la evidencia.
- Fuente y versión del proveedor.
- Método de revalidación antes de uso.

La caché debe invalidarse, como mínimo, ante cambios de identidad, topología, montaje, configuración relevante, perfil, proveedor, versión de contrato, permisos o capacidades.

La evidencia sobre actividad, estabilidad, dependencia dinámica o identidad de archivo no debe reutilizarse como autorización permanente. Debe consultarse de nuevo en el punto de decisión correspondiente.

La ausencia de invalidación detectada no demuestra que una evidencia siga siendo válida. Cuando no pueda determinarse su vigencia, debe tratarse como ausente y aplicar la política conservadora.

## 9. Actualización, migración y rollback de perfiles

La instalación de una nueva versión de perfil debe ser explícita, autenticada e íntegra. No se actualizan perfiles en caliente durante una ejecución.

La activación de una versión nueva requiere:

1. Verificar identidad e integridad del paquete de perfil.
2. Comprobar que la versión de ASP y los contratos de proveedores son compatibles.
3. Ejecutar las pruebas de conformidad aplicables.
4. Registrar la versión anterior y la nueva.
5. Activar la nueva versión para futuras ejecuciones.
6. Conservar la versión anterior mientras existan ejecuciones o artefactos que deban referenciarla.

El rollback solo puede seleccionar una versión anterior que continúe aprobada para el entorno y la versión de ASP correspondientes. No debe restaurar silenciosamente un perfil retirado, suspendido o vulnerable.

Los perfiles históricos referenciados por informes, metadatos de ejecución o registros de fabricación deben permanecer identificables e inmutables. Su conservación no implica que sigan autorizados para nuevas operaciones.

## 10. Trazabilidad y reportes

Cada ejecución debe registrar:

- Identidad y versión exacta del perfil.
- Fingerprint y versión del esquema de baseline.
- Descriptor observado y fuentes utilizadas.
- Estado de validación inicial y final.
- Desviaciones detectadas y sus decisiones.
- Revalidaciones realizadas y resultados.
- Evidencias invalidadas o reutilizadas y motivo.
- Ámbitos pausados, omitidos o detenidos.
- Versiones de ASP, proveedores y contratos.
- Identificación de copia de fabricación.
- Resultados de archivos sin almacenar contenido ni claves.

Los reportes deben distinguir entre «perfil coincide», «perfil revalidado», «perfil no soportado» e «inventario incompleto». No deben presentar una ejecución parcial como validación completa del entorno.

## 11. Pruebas obligatorias

La suite de perfiles debe incluir como mínimo:

1. Coincidencia exacta de un entorno validado.
2. Variaciones compatibles expresamente permitidas.
3. Cambio de kernel o componente base que requiera revalidación.
4. Distribución derivada no aprobada aunque comparta `ID_LIKE`.
5. Arquitectura de hardware y userspace diferentes.
6. Cambio de init, gestor de servicios o cargador.
7. Aparición, desaparición o cambio de identidad de volumen.
8. Cambio de punto de montaje, bind mount, overlay o namespace.
9. Dependencia nueva en volumen candidato a SECONDARY.
10. Fuente obligatoria inaccesible o con permisos insuficientes.
11. Contradicción entre fuentes de alta confianza.
12. Drift entre descubrimiento y transformación.
13. Drift durante recorrido y pausa del ámbito afectado.
14. Invalidación de caché por cambio de proveedor o contrato.
15. Evidencia dinámica expirada que no puede reutilizarse.
16. Activación de perfil nuevo sin alterar una ejecución en curso.
17. Rollback a perfil anterior aprobado.
18. Rechazo de perfil retirado o suspendido para nuevas operaciones.
19. Recuperación con ASP-R histórica aunque el perfil actual haya cambiado.
20. Recuperación de datos asegurados sin licencia vigente de ASP-X.
21. Ausencia de secretos y contenido en fingerprint, caché y reportes.

Las pruebas de transformación deben utilizar únicamente datos temporales y entornos virtuales desechables.

## 12. Criterios de aceptación

El ciclo de vida de perfiles se considera implementado cuando:

- Los perfiles tienen identidad y versiones inmutables.
- La plataforma observada se representa separadamente del perfil seleccionado.
- La selección exige coincidencia explícita con el alcance validado.
- El baseline y fingerprint son reproducibles y no contienen secretos.
- Las desviaciones producen estados y efectos normativos definidos.
- ASP-X revalida antes de transformar y pausa ante drift.
- ASP-R conserva la recuperación histórica sin depender de licencia o perfil actual, manteniendo límites de recorrido seguros.
- La caché tiene vigencia e invalidación explícitas.
- Las actualizaciones no afectan ejecuciones en curso.
- Los reportes permiten reconstruir qué perfil y evidencias gobernaron cada decisión.
- Las pruebas obligatorias se ejecutan en CI y en entornos representativos.

## 13. Relación con otros documentos

- [Arquitectura](architecture.md): límites de componentes y perfiles.
- [Especificación funcional](functional-specification.md): requisitos observables de ASP-X y ASP-R.
- [Política de clasificación](classification-policy.md): decisiones ELIGIBLE, PROTECTED, ACTIVE, UNSUPPORTED, UNKNOWN y ERROR.
- [Descubrimiento de almacenamiento](storage-discovery.md): inventario y topología.
- [Contratos de proveedores](provider-contracts.md): capacidades, versiones y revalidación.
- [Matriz GNU/Linux](gnu-linux-distribution-matrix.md): combinaciones de distribución y estados de soporte.
- [Perfil Windows](profiles/windows.md) y [perfil GNU/Linux](profiles/gnu-linux.md): evidencia específica de plataforma.
- [CI y pruebas](ci-testing.md): ejecución de conformidad y validación.
