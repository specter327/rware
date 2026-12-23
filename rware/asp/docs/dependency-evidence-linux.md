# ASP — Evidencia de dependencias GNU/Linux

## Alcance de esta implementación

`LinuxSystemDependencyProvider` es la primera fuente de evidencia de perfil. Correlaciona rutas funcionales del sistema y directorios home de usuarios con los puntos de montaje de un `StorageSnapshot`.

La implementación puede confirmar dependencias positivas cuando una ruta existente se resuelve a una identidad de volumen observada:

- raíz efectiva `/`;
- directorios del sistema `/etc`, `/usr`, `/bin`, `/sbin`, `/lib` y `/lib64`, cuando existan;
- rutas de arranque `/boot` y `/boot/efi`, cuando existan;
- home de administrador `/root`;
- homes configurados de cuentas de usuario con shell interactivo, o rutas proporcionadas por la prueba/llamada.

Las rutas se correlacionan con el punto de montaje más específico. El proveedor no deduce la función por el nombre del montaje: la ruta debe resolverse a un volumen presente en el snapshot.

## Evidencia y límites

Para cada volumen que aloja una de esas rutas se emite `VOLUME_PRIMARY_DEPENDENCY_ASSESSED` con `primary_dependency=true`, confianza HIGH y el conjunto de tipos de dependencia observados. Esta evidencia permite proteger el volumen como PRIMARY.

El proveedor **no emite** `primary_dependency=false` ni `data_only=true` para los demás volúmenes. La ausencia de una ruta del sistema no prueba que el volumen sea exclusivamente de datos.

La evaluación permanece incompleta porque todavía no inspecciona exhaustivamente:

- configuración activa de arranque y relaciones EFI/GRUB/systemd-boot;
- dependencias de servicios y controladores;
- todos los almacenes de autenticación y seguridad;
- perfiles redirigidos, remotos o gestionados fuera de NSS;
- dependencias instaladas fuera de las rutas estándar.

Por ello, los volúmenes sin dependencia positiva siguen UNKNOWN. No se puede clasificar SECONDARY con esta fase.

## Seguridad

El proveedor consulta metadatos de rutas y la base de cuentas; no lee contenidos de archivos, no ejecuta comandos externos, no monta volúmenes y no modifica el sistema. Un fallo de correlación se registra como incidencia y no se convierte en evidencia negativa.

La implementación se prueba con snapshots sintéticos en Windows y Ubuntu CI; no constituye todavía una validación de compatibilidad integral con distribuciones GNU/Linux.

## Especificación de ampliación operativa

El diseño de las siguientes fases —firmware y arranque, servicios e init, NSS y autenticación, homes y sesiones, almacenamiento cifrado y dependencias transitivas— se define en [dependency-evidence-linux-operational.md](dependency-evidence-linux-operational.md).

Ese documento es una especificación pendiente de implementación. No amplía las capacidades actuales del proveedor ni permite clasificar SECONDARY hasta que las fases obligatorias se implementen y validen.
