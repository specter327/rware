# ASP — matriz de distribuciones y compatibilidad GNU/Linux

## 1. Estado del documento

Este documento establece el procedimiento para declarar compatibilidad de ASP con una distribución GNU/Linux concreta.

**Estado actual: matriz de soporte no aprobada.** Ninguna distribución, versión, arquitectura o combinación de arranque queda declarada oficialmente compatible por la existencia de este documento, por ejecutar pruebas en `ubuntu-latest` ni por superar pruebas unitarias en un runner genérico.

La selección de las primeras distribuciones objetivo es una decisión de producto pendiente. No se asignan versiones por inferencia ni se convierte una distribución utilizada durante el desarrollo en plataforma soportada automáticamente.

## 2. Unidad de compatibilidad

La unidad mínima de declaración de soporte es una combinación explícita de:

- Distribución y edición.
- Versión y ciclo de mantenimiento.
- Arquitectura de hardware.
- Arquitectura de userspace.
- Versión o intervalo acotado de kernel validado.
- libc y componentes base relevantes.
- Sistema de inicialización.
- Modo y cargador de arranque.
- Sistemas de archivos y topología de almacenamiento admitidos.
- Entorno de ejecución: instalación física, máquina virtual o entorno aislado, según el alcance declarado.

No se debe publicar una afirmación genérica como «compatible con Linux» si solo se ha validado una combinación concreta.

Una actualización de kernel, libc, init, cargador, formato de configuración o componente del que dependa la detección puede requerir ampliar la matriz o repetir pruebas de conformidad.

## 3. Identificación de la plataforma

El proveedor debe construir un descriptor de plataforma reproducible. Debe recopilar, cuando estén disponibles:

1. `/etc/os-release`: `ID`, `ID_LIKE`, `VERSION_ID`, `PRETTY_NAME` y campos relacionados.
2. Arquitectura de hardware y userspace, sin asumir que son iguales.
3. Identidad y versión del kernel en ejecución.
4. libc y versión.
5. Sistema de inicialización efectivo.
6. Mecanismo de servicios.
7. Firmware y modo de arranque observables.
8. Cargador y versión cuando puedan identificarse.
9. Sistemas de archivos y capas de almacenamiento presentes.
10. Entorno virtualizado, contenedor, chroot o namespace aislado.
11. Fuentes de evidencia disponibles y capacidades denegadas.

`ID_LIKE` sirve para seleccionar heurísticas o perfiles candidatos, no para heredar compatibilidad. Una distribución derivada no se considera soportada solo porque declare relación con otra distribución.

La información del descriptor debe ser de solo lectura y no contener secretos. Si una fuente no está disponible, se registra como no evaluada, no se inventa un valor.

## 4. Estados de soporte

Cada combinación de plataforma tendrá exactamente uno de estos estados:

| Estado | Significado |
|---|---|
| `UNSELECTED` | No se ha decidido como objetivo de producto. |
| `RESEARCH` | Se está estudiando; no existe validación suficiente. |
| `IMPLEMENTING` | Hay trabajo específico de proveedor o perfil en curso. |
| `CI_VALIDATED` | Supera la matriz automatizada declarada, pero no necesariamente pruebas representativas de instalación completa. |
| `ENVIRONMENT_VALIDATED` | Supera CI y pruebas de integración en VM o entorno representativo documentado. |
| `HARDWARE_VALIDATED` | También se ha probado en hardware físico de la combinación declarada. |
| `SUPPORTED` | El propietario ha aprobado formalmente la combinación y sus límites. |
| `SUSPENDED` | Se suspende temporalmente por regresión, vulnerabilidad, cambio incompatible o falta de mantenimiento. |
| `RETIRED` | Ya no se admite en nuevas ejecuciones o entregas según la política de versiones. |

Los estados describen niveles de evidencia, no una puntuación. La promoción debe ser explícita y trazable.

`CI_VALIDATED`, `ENVIRONMENT_VALIDATED` y `HARDWARE_VALIDATED` no equivalen automáticamente a `SUPPORTED`. La aprobación de producto debe considerar también seguridad, mantenimiento, limitaciones conocidas y capacidad real de recuperación.

## 5. Perfiles versionados

Cada perfil debe tener identidad estable y versión propia. Como mínimo debe registrar:

- `profile_id` y `profile_version`.
- Distribución, edición, versión y arquitectura exactas.
- Kernel y componentes base probados.
- Init y gestor de servicios.
- Mecanismos de arranque probados.
- Sistemas de archivos y capas de almacenamiento admitidos.
- Fuentes de evidencia obligatorias y opcionales.
- Adaptadores nativos y capacidades requeridas.
- Casos de prueba y fixtures asociados.
- Limitaciones conocidas y condiciones que producen `UNKNOWN`.
- Commit del código y versión de ASP que superaron la validación.
- Fecha de validación y responsable de aprobación.

Un perfil no puede degradar silenciosamente una comprobación obligatoria a opcional para permitir que una combinación pase. Los cambios de requisitos requieren revisión y nueva versión del perfil.

## 6. Matriz de selección inicial

Las filas siguientes son campos de decisión, no una declaración de soporte ni una recomendación de versiones ya aprobada.

| Familia | Distribución/edición | Versión | Arquitectura | Estado | Observaciones |
|---|---|---|---|---|---|
| Debian | Pendiente de selección | Pendiente | Pendiente | `UNSELECTED` | Definir versión estable objetivo y ciclo de mantenimiento. |
| Ubuntu | Pendiente de selección | Pendiente | Pendiente | `UNSELECTED` | Definir edición LTS/no LTS y arquitectura. |
| Fedora | Pendiente de selección | Pendiente | Pendiente | `UNSELECTED` | Evaluar ciclo de vida y frecuencia de cambios. |
| RHEL compatible | Pendiente de selección | Pendiente | Pendiente | `UNSELECTED` | Cada distribución derivada requiere validación propia. |
| SUSE | Pendiente de selección | Pendiente | Pendiente | `UNSELECTED` | Definir edición y versión mantenida. |
| Arch y derivadas | Pendiente de selección | Rolling release | Pendiente | `UNSELECTED` | Requiere política de snapshots de paquetes/kernel y ventana de validación. |
| Otras | Por determinar | Por determinar | Por determinar | `UNSELECTED` | Añadir solo con objetivo y capacidad de mantenimiento definidos. |

No se exige soportar todas estas familias. La matriz sirve para registrar decisiones y evitar que el alcance crezca accidentalmente.

## 7. Requisitos por familia de distribución

La implementación debe evitar asumir que todas las distribuciones utilizan el mismo layout, init o cargador.

### 7.1 Debian y derivadas

El perfil específico debe validar, sin heredar automáticamente resultados entre derivadas:

- Identidad de distribución y versión.
- Paquetes y rutas reales de kernel, initramfs y cargador.
- GRUB, systemd-boot u otro mecanismo presente.
- systemd, SysV init u otro init efectivo.
- Configuración de servicios y dependencias.
- NSS/PAM y proveedores de identidad.
- `/etc/fstab`, `crypttab`, swap y capas de almacenamiento.
- Separación de `/boot`, ESP, `/home`, `/var` y otros volúmenes.

Ubuntu, Linux Mint y otras derivadas pueden compartir componentes, pero requieren una matriz de pruebas y aprobación independientes cuando ASP declare soporte para ellas.

### 7.2 Fedora y derivadas

El perfil debe contemplar la evolución de kernel y userspace, systemd, configuración de arranque y políticas de seguridad de la distribución. Las derivadas empresariales o comunitarias no heredan automáticamente conformidad de Fedora.

### 7.3 RHEL y compatibles

Cada producto y versión mayor debe validarse por separado. La compatibilidad entre distribuciones compatibles a nivel de paquetes no garantiza identidad de configuración, ciclo de mantenimiento, kernel, políticas de seguridad ni herramientas nativas.

### 7.4 SUSE

Debe distinguirse la edición y versión exactas. El perfil debe validar el init, herramientas de administración, arranque, almacenamiento y políticas específicas de esa edición.

### 7.5 Rolling release

Una distribución rolling no puede validarse con una única versión fija. El propietario debe definir:

- Fecha y snapshot exactos del repositorio de paquetes.
- Kernel, libc, init y cargador probados.
- Frecuencia de revalidación.
- Ventana máxima entre actualización de componentes críticos y nueva validación.
- Comportamiento cuando la plataforma se encuentra fuera de la ventana validada.

Si la combinación instalada queda fuera del rango probado, ASP debe aplicar el estado de compatibilidad definido por política; no debe fingir que el último resultado CI sigue siendo válido indefinidamente.

## 8. Matriz de capacidades por perfil

Cada combinación seleccionada debe evaluar, al menos, las siguientes familias:

| Área | Capacidad obligatoria para clasificación completa | Resultado si no está disponible |
|---|---|---|
| Identidad de plataforma | Distribución, versión, arquitectura y kernel identificados | `UNKNOWN` |
| Topología | Inventario y namespace completos para el ámbito declarado | `UNKNOWN` |
| Raíz | Raíz activa y sus capas resueltas | `UNKNOWN` |
| Arranque | Firmware/modo y cadena aplicable evaluados | `UNKNOWN` |
| Init y servicios | Init efectivo y dependencias esenciales evaluados | `UNKNOWN` |
| Usuarios | NSS, homes, sesiones y perfiles aplicables evaluados | `UNKNOWN` |
| Autenticación | PAM/proveedores de identidad y dependencias evaluados | `UNKNOWN` |
| Almacenamiento | Capas y dependencias de montaje/cifrado aplicables evaluadas | `UNKNOWN` |
| Revalidación | Identidad y topología estables antes de operar | Operación aplazada o abortada |

Las capacidades opcionales pueden enriquecer el diagnóstico, pero no sustituir una capacidad obligatoria para la conclusión `SECONDARY`.

La tabla define el resultado conservador; no obliga a que toda limitación bloquee cualquier operación sobre archivos. Un volumen puede seguir protegido como PRIMARY por evidencia positiva incluso cuando otras fases estén incompletas.

## 9. Matriz de pruebas por combinación

Cada perfil debe enlazar una matriz ejecutable y resultados reproducibles. Como mínimo:

### 9.1 Pruebas de identificación

- Lectura de `os-release` ausente, malformado y derivado.
- Arquitectura de kernel distinta de userspace.
- Kernel fuera del rango validado.
- libc y versión no reconocidas.
- Init distinto del esperado.
- Contenedor, chroot y namespace parcial.

### 9.2 Pruebas de arranque

- UEFI y variables EFI accesibles.
- UEFI con variables inaccesibles o incompletas.
- BIOS/legacy cuando esté dentro del alcance del perfil.
- GRUB, systemd-boot y cargadores que el perfil declare soportados.
- `/boot` y ESP separados.
- Kernel/initramfs en volúmenes distintos.
- Configuración instalada que no coincide con el arranque activo.

### 9.3 Pruebas de servicios y usuarios

- Servicios activos, habilitados, estáticos y bajo demanda.
- Dependencias transitivas y rutas no convencionales.
- NSS local, remoto disponible y remoto inaccesible.
- Homes separados, remotos, automontados y redirigidos.
- PAM y proveedores de identidad.
- Servicios esenciales con estado persistente en volúmenes distintos.

### 9.4 Pruebas de almacenamiento

- ext4 y cada filesystem que se declare soportado.
- Bind mounts, overlay y montajes anidados.
- LUKS/dm-crypt, LVM y RAID cuando estén en alcance.
- Btrfs subvolumes y ZFS solo si el perfil los declara soportados.
- Swap/resume.
- Pseudo-filesystems.
- Topología modificada durante el inventario.

### 9.5 Pruebas de política

- Dependencia positiva correctamente protegida.
- Evidencia negativa únicamente con cobertura completa.
- Candidato SECONDARY con todas las fases satisfechas.
- Candidato SECONDARY con una sola fase obligatoria incompleta.
- Fuentes contradictorias.
- Permisos insuficientes.
- Revalidación fallida.
- Ningún resultado desconocido se convierte en autorización implícita.

## 10. CI frente a validación de distribución

GitHub Actions con `ubuntu-latest` es un runner de CI, no una matriz de distribuciones. Una suite ejecutada allí valida el código en la imagen de runner utilizada, no todas las distribuciones GNU/Linux.

La estrategia de CI debe separar:

1. **Pruebas unitarias:** fixtures y modelos independientes de distribución.
2. **Pruebas nativas del runner:** integración con el sistema del runner, identificando su distribución y versión real.
3. **Matriz de contenedores:** pruebas de userspace para distribuciones seleccionadas, cuando el caso sea compatible con contenedores.
4. **Máquinas virtuales:** pruebas de arranque, firmware, particiones, montajes y servicios que no pueden validarse de forma fiable en un contenedor.
5. **Hardware físico:** validación adicional para combinaciones que lo requieran antes de declarar soporte completo.

Los contenedores no validan firmware, NVRAM, cadena de arranque real, particiones no montadas ni la identidad del host. No se debe presentar una prueba de contenedor como validación de esos componentes.

Los nombres de imágenes y tags usados en CI deben fijarse a versiones concretas o digests reproducibles. Una etiqueta móvil como `latest` no es suficiente para una validación histórica reproducible.

## 11. Política ante cambios y fin de soporte

La revalidación será obligatoria cuando cambie alguno de estos elementos dentro de una combinación declarada:

- Versión mayor de distribución.
- Arquitectura.
- Kernel fuera del rango probado.
- libc o ABI relevante.
- Init, gestor de servicios o formato de configuración.
- Cargador o mecanismo de arranque.
- Sistema de archivos o capa de almacenamiento.
- Contrato de proveedor o política de clasificación.
- Dependencia crítica de ASP o fscryptography.

La actualización menor puede quedar cubierta por un rango validado solo si el perfil define expresamente ese rango y la matriz automatizada lo prueba.

Una distribución fuera de mantenimiento debe pasar a revisión. El propietario puede suspenderla o retirarla de nuevas entregas, pero debe conservar la documentación de las versiones ASP y los perfiles históricos necesarios para interpretar y recuperar archivos creados por esas versiones.

La retirada de soporte de una distribución no puede convertir en irrecuperables datos previamente asegurados. ASP-R debe conservar el mecanismo de recuperación correspondiente a la versión exacta de ASP y al formato criptográfico utilizado.

## 12. Criterios para declarar una combinación soportada

Una combinación solo puede pasar a `SUPPORTED` si se cumplen todos estos puntos:

1. El propietario ha seleccionado explícitamente la distribución, versión y arquitectura.
2. Existe un perfil versionado con límites y capacidades.
3. Las fuentes de evidencia obligatorias están implementadas.
4. Las pruebas unitarias, de contrato y de integración aplicables están aprobadas.
5. Se han completado las pruebas representativas de arranque, servicios, usuarios y almacenamiento que correspondan.
6. Se han probado los fallos y estados parciales con comportamiento conservador.
7. La identidad de plataforma y el resultado de conformidad son reproducibles.
8. No hay defectos críticos abiertos que puedan permitir asegurar archivos esenciales o clasificar incorrectamente una unidad secundaria.
9. Existe una política de revalidación y mantenimiento.
10. La aprobación queda registrada con commit, perfil, versión ASP, fecha y responsable.

La compatibilidad debe comunicarse con el nivel de detalle de la matriz. No se deben extrapolar resultados a versiones, derivadas, arquitecturas o configuraciones no probadas.

## 13. Decisiones pendientes del propietario

Antes de fijar la matriz inicial deben resolverse expresamente:

- Primera distribución GNU/Linux objetivo.
- Versión exacta y ciclo de mantenimiento.
- Arquitecturas iniciales.
- Si se soportará una o varias ediciones de la distribución.
- Sistemas de archivos obligatorios de v1.
- Init y cargadores de arranque incluidos en el primer perfil.
- Alcance de validación física frente a máquinas virtuales.
- Política para versiones fuera de mantenimiento y rolling release.
- Frecuencia de revalidación y responsable de aprobación.

Hasta que estas decisiones se aprueben, el perfil GNU/Linux permanece en elaboración y las unidades que no puedan clasificarse con evidencia completa permanecen `UNKNOWN`.

## 9. Ciclo de vida y desviaciones

Cada combinación aprobada de distribución, versión y arquitectura debe vincularse a una versión inmutable del perfil y a los resultados de su baseline y conformidad. Los cambios de kernel, libc, init, arranque, filesystem o topología deben activar la política de drift y revalidación definida en [Ciclo de vida de perfiles y control de desviaciones](profile-lifecycle-and-drift.md). La matriz no debe promover automáticamente una distribución derivada ni una versión nueva.
