# Evidencia de topología Btrfs en GNU/Linux

## Alcance

\`LinuxBtrfsDependencyProvider\` inspecciona en modo de solo lectura los montajes Btrfs presentes en el snapshot de \`/proc/self/mountinfo\`. Para cada montaje utiliza:

- \`BTRFS_IOC_FS_INFO\` para obtener FSID, número de dispositivos y parámetros básicos del filesystem.
- \`BTRFS_IOC_GET_SUBVOL_INFO\` para identificar el subvolumen expuesto por el montaje.
- \`/sys/fs/btrfs/<FSID>/devices\` para enumerar los dispositivos miembros y correlacionar sus identidades major:minor.
- \`/sys/fs/btrfs/<FSID>/devinfo\` para comprobar que los dispositivos registrados no estén marcados como ausentes y sigan presentes en los metadatos del filesystem.

Los ioctls consultados son operaciones de información. El proveedor no ejecuta comandos externos, no lee sectores, no recorre archivos del filesystem, no monta dispositivos y no modifica subvolúmenes ni metadatos.

## Topología de dispositivos

Cada dispositivo miembro se registra por su nombre de dispositivo, major:minor, tamaño en sectores de 512 bytes y ruta sysfs resuelta. Se comprueba que la cantidad de dispositivos observados coincida con \`num_devices\` informado por Btrfs y con los registros de \`devinfo\`.

Las rutas de los enlaces de \`devices\` deben resolver dentro de \`/sys/devices\`. Las identidades deben ser únicas y válidas. Dispositivos ausentes, seed devices, reemplazos en curso, inventarios parciales, discrepancias de cantidad, atributos no disponibles o cambios durante la evaluación producen incidencias y resultado inconcluso. La confirmación por FSID requiere el atributo sysfs introducido en Linux 5.17; en kernels anteriores, la capacidad permanece inconclusa en lugar de asumir que no existen dispositivos seed.

La pertenencia al mismo FSID significa que los dispositivos forman parte del mismo filesystem Btrfs. No describe la distribución exacta de chunks DATA, METADATA o SYSTEM, ni los perfiles RAID utilizados por cada clase de chunks.

## Subvolúmenes y relaciones

Para cada montaje se conserva:

- \`treeid\`, UUID, nombre y generación observada del subvolumen.
- \`parent_id\`, que identifica el subvolumen contenedor informado por el kernel.
- \`parent_uuid\`, que identifica el origen de snapshot cuando existe.
- \`mount_id\`, punto de montaje y campo \`root\` de mountinfo.

Se generan relaciones \`CONTAINED_IN_SUBVOLUME\` únicamente cuando el subvolumen contenedor también aparece entre los subvolúmenes montados observados. Se genera \`SNAPSHOT_OF\` únicamente cuando el UUID de origen coincide con otro subvolumen observado. Las referencias a subvolúmenes no montados se conservan como metadatos, pero no se inventa un nodo ni una relación observada.

El inventario de subvolúmenes es deliberadamente parcial: representa solo los subvolúmenes expuestos por los montajes visibles en el namespace actual. No enumera todos los subvolúmenes existentes en el filesystem, snapshots no montados, qgroups ni relaciones de reflink.

Los identificadores de subvolumen no son dispositivos ni volúmenes de bloque. Una relación entre subvolúmenes no se convierte en una relación padre-hijo de dispositivos físicos.

## Revalidación y evidencia

El proveedor vuelve a consultar FSID, número de dispositivos, identidad de subvolúmenes y el inventario de dispositivos para detectar cambios estructurales durante la evaluación. Los avances normales de generación de transacciones no invalidan por sí solos la topología, porque pueden producirse por actividad ordinaria de escritura.

Por volumen se emite \`VOLUME_BTRFS_TOPOLOGY_ASSESSED\`. El recibo global \`LINUX_BTRFS_TOPOLOGY_SCAN_COMPLETE\` solo confirma que se evaluaron todos los montajes Btrfs observados y que la pertenencia de dispositivos y las identidades de los subvolúmenes montados pudieron revalidarse.

Un snapshot sin montajes Btrfs se considera un no-op completo para esta capacidad.

## Integración con topología de bloques

El proveedor de topología de bloques solo delega Btrfs cuando recibe simultáneamente:

1. El recibo global completo y confirmado del proveedor Btrfs.
2. Una evidencia completa por cada volumen Btrfs observado.
3. Una lista coherente de dispositivos miembros.
4. Un grafo sysfs resoluble para cada dispositivo miembro.

En ese caso emite \`VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED\` y conserva los grafos de los dispositivos miembros. Si falta cualquiera de esas condiciones, el volumen Btrfs permanece inconcluso.

La delegación no demuestra que los datos y metadatos del filesystem estén distribuidos de una forma concreta entre los miembros. Tampoco reemplaza la evaluación de dependencias de sistema, servicios, arranque, identidad, actividad o almacenamiento remoto.

## Límites de clasificación

Esta capacidad no emite evidencia negativa de dependencia primaria, \`VOLUME_DATA_ONLY_ASSESSED\` ni \`data_only=true\`. No asigna PRIMARY/SECONDARY y no autoriza volúmenes para aseguramiento.

Los dispositivos miembros identificados no se convierten automáticamente en volúmenes montados del snapshot. La clasificación y autorización continúan dependiendo de la evidencia funcional y operacional de todos los proveedores obligatorios.

## Referencias técnicas

La interfaz de ioctl y el significado de \`BTRFS_IOC_FS_INFO\` y \`BTRFS_IOC_GET_SUBVOL_INFO\` están documentados por el proyecto Btrfs. La estructura UAPI define por separado el FSID del filesystem y los identificadores/UUID de subvolúmenes; la documentación sysfs define \`UUID/devices\` y \`UUID/devinfo/DEVID\` como inventarios de dispositivos miembros y su estado.

