# Evidencia de backing OverlayFS en GNU/Linux

## Alcance

`LinuxOverlayStorageDependencyProvider` interpreta exclusivamente las opciones de montaje OverlayFS ya capturadas en `MountObservation.super_options`. No abre archivos de capas, no recorre el contenido de lower/upper/work/data y no modifica el namespace de montajes.

Para cada montaje OverlayFS resuelve:

- `lowerdir` y las variantes `lowerdir+`, conservando el orden de las capas.
- `upperdir` y `workdir`, que deben estar presentes conjuntamente y resolverse al mismo volumen observado.
- `datadir` y `datadir+`, cuando el kernel expone directorios de datos.

Las opciones se tokenizan respetando escapes de coma, dos puntos y barra inversa. Cada ruta debe ser absoluta y normalizada. La correlación usa el punto de montaje más largo que sea prefijo de ruta por componentes; no utiliza coincidencias textuales parciales como `/data` para `/database`.

## Evidencia

Por cada montaje overlay resuelto se emite `VOLUME_OVERLAY_BACKING_RELATIONS_ASSESSED`, con el identificador del montaje, la ruta visible, las rutas de cada opción, los mount IDs seleccionados y los IDs de los volúmenes de backing.

La correlación es léxica dentro del namespace de montajes observado; mountinfo no aporta para cada ruta de backing una identidad de inode independiente. La evidencia describe relaciones de almacenamiento observadas. No altera `VolumeTopology` ni crea relaciones padre-hijo que no estén representadas por el modelo de volúmenes. En particular, las capas pueden ser subdirectorios de filesystems ya montados, no volúmenes independientes.

La evidencia de ejecución `LINUX_OVERLAY_STORAGE_SCAN_COMPLETE` significa únicamente que se resolvieron las relaciones de todos los montajes overlay observados dentro del snapshot. Una ejecución sin montajes overlay también puede completarse como no-op.

## Condiciones inconclusas

El proveedor registra incidencias y no genera recibo de finalización si:

- Una opción obligatoria falta o está mal formada.
- Una ruta no es absoluta, no está normalizada o no cae bajo un montaje observado.
- El longest-prefix produce volúmenes ambiguos o un montaje no asociado.
- La identidad de volumen y mount ID es contradictoria.
- `upperdir` y `workdir` se resuelven a volúmenes diferentes.
- El snapshot cambia durante la revalidación opcional configurada.

El coordinador nativo vuelve a leer `/proc/self/mountinfo` al terminar la evaluación y compara las identidades, opciones y relaciones del snapshot. Si cambia la topología, el resultado queda inconcluso. El proveedor no declara que la topología de montaje sea globalmente exhaustiva si el snapshot de entrada no es completo.

## Límites de seguridad y clasificación

Esta capacidad no emite evidencia `VOLUME_PRIMARY_DEPENDENCY_ASSESSED`, `VOLUME_DATA_ONLY_ASSESSED` ni `data_only=true`. No asigna roles PRIMARY/SECONDARY y no autoriza el aseguramiento de ningún volumen.

La resolución completa de OverlayFS no demuestra por sí sola la ausencia de dependencias funcionales, ni cubre capas no montadas, almacenamiento remoto no representado, subvolúmenes internos, dependencias del host fuera del namespace observado o cambios posteriores al snapshot. El coordinador entrega esta evidencia al proveedor de topología de bloques. Este solo delega OverlayFS cuando encuentra un recibo global completo y una evidencia confirmada por cada montaje; en ese caso registra `VOLUME_BLOCK_TOPOLOGY_DELEGATED_ASSESSED`. Sin esa correspondencia, OverlayFS permanece inconcluso. La delegación no declara que el backing local no aplique: los volúmenes de backing se evalúan independientemente.

## Integración

El proveedor se ejecuta dentro de `native_dependency_coordinator()` en GNU/Linux y es obligatorio para el recibo global de esa capacidad. Su resultado se agrega sin alterar los resultados de los proveedores de arranque, identidad, servicios, almacenamiento remoto o topología de bloques.
