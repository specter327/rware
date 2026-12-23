# ASP — Normalización y clasificación funcional de volúmenes

## Objetivo

Esta fase conecta las observaciones nativas de StorageDiscoveryProvider con los modelos agnósticos del núcleo. No agrega todavía fuentes nativas de dependencias del sistema operativo; establece el contrato verificable para consumirlas posteriormente.

## Normalización

rware/asp/core/storage.py expone:

- normalize_storage_snapshot(snapshot, run_id, profile_id, observed_at=None).
- StorageNormalizationResult, con VolumeRecord, EvidenceRecord, incidencias y estado de completitud de la fuente.
- classify_volume(volume, evidences).

La normalización conserva identidad nativa, estabilidad, puntos de acceso, filesystem y relaciones entre montajes que puedan correlacionarse. Cada observación produce evidencias trazables, asociadas al volumen y a la ejecución. Las limitaciones del proveedor se conservan como motivos.

Los identificadores de dispositivo GNU/Linux se representan como identidad limitada a la sesión/namespace actual. Los GUID de volumen de Windows se representan como identidad estable dentro del contexto de esa instalación. No se equiparan rutas de acceso con identidad.

La topología normalizada permanece relations_complete=False: los datos actuales no bastan para resolver todas las relaciones de bind mounts, overlays, subvolúmenes, alias, namespaces y dependencias funcionales. La enumeración completa de montajes no equivale a una inspección funcional completa.

## Clasificación funcional

El clasificador común no interpreta letras, rutas, nombres de filesystem ni etiquetas como función. Requiere evidencias de perfil explícitas, confirmadas y de confianza alta:

- VOLUME_PRIMARY_DEPENDENCY_ASSESSED, con primary_dependency=true, demuestra una dependencia del ámbito principal y permite clasificar PRIMARY.
- VOLUME_DATA_ONLY_ASSESSED, con data_only=true, junto con primary_dependency=false, es requisito positivo para SECONDARY.

SECONDARY requiere además identidad nativa estable, inspección completa y topología completa. La falta de cualquier precondición, una evidencia de baja confianza, ausencia o contradicción produce UNKNOWN. No se sintetizan evidencias de dependencia a partir de la mera enumeración.

El resultado es un VolumeRecord nuevo e inmutable que referencia las evidencias usadas. Los registros originales y sus evidencias permanecen disponibles para auditoría.

## Alcance y seguridad

Esta fase no recorre directorios, no inspecciona contenido, no monta volúmenes, no altera configuración del sistema y no llama a fscryptography. No habilita aseguramiento ni recuperación. La clasificación PRIMARY/SECONDARY real requiere los proveedores de perfil que obtengan evidencia de instalación, arranque, usuarios y servicios.

## Pruebas

tests/test_asp_storage_normalization.py verifica normalización, referencias de evidencia, relaciones entre montajes, requisito de evidencia positiva para secundaria, protección de dependencias principales y comportamiento fail-safe ante evidencia parcial o contradictoria.
