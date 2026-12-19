# ASP — Evidencia inicial de dependencias Windows

## Alcance

`WindowsSystemDependencyProvider` es la primera fuente de evidencia positiva para la instalación activa de Windows. Correlaciona las rutas obtenidas de APIs del sistema con los puntos de acceso de los volúmenes enumerados por `WindowsStorageProvider`.

En ejecución nativa consulta:

- `GetWindowsDirectoryW`;
- `GetSystemWindowsDirectoryW`;
- `GetSystemDirectoryW`;
- `GetProfilesDirectoryW` (Userenv).

La enumeración de rutas es dinámica y no presupone que Windows esté instalado en `C:\\`. Para cada ruta, el proveedor selecciona el punto de acceso coincidente más específico, evitando que una ruta bajo un volumen montado dentro de otro se asigne al volumen padre.

## Evidencia positiva

Cuando una ruta se resuelve inequívocamente a un volumen observado, emite `VOLUME_PRIMARY_DEPENDENCY_ASSESSED` con:

- `primary_dependency=true`;
- confianza HIGH;
- procedencia del proveedor y mecanismo de correlación;
- categorías de ruta observadas.

La evidencia positiva permite identificar volúmenes que forman parte del ámbito funcional principal. No se emite `primary_dependency=false` para volúmenes que no coinciden con las rutas consultadas.

La ausencia de una ruta conocida no demuestra que un volumen contenga exclusivamente datos.

## Cobertura incompleta

El proveedor siempre devuelve `complete=false` en esta fase. Todavía no inspecciona:

- BCD, Windows Boot Manager, EFI System Partition ni relaciones BIOS/MBR;
- servicios, controladores y sus rutas de imagen/dependencias;
- almacenes de autenticación, seguridad y credenciales del sistema;
- perfiles móviles, redirigidos, temporales o gestionados externamente;
- pagefile, hibernación, recuperación, BitLocker y otras dependencias del sistema;
- dependencias instaladas fuera de las rutas consultadas;
- evidencia positiva de que un volumen contiene exclusivamente datos.

Por tanto, los volúmenes sin evidencia positiva siguen UNKNOWN. Esta fase no puede clasificar SECONDARY.

## Seguridad y limitaciones

El proveedor consulta rutas del sistema y metadatos de puntos de acceso. No lee contenido de archivos, no ejecuta comandos externos, no modifica el Registro, no monta volúmenes y no altera archivos.

La API permite inyectar un proveedor de rutas en pruebas, de modo que la correlación puede validarse en runners Windows y Ubuntu sin simular la totalidad del sistema operativo. La prueba en runner Windows valida el contrato y la semántica de rutas, pero no sustituye pruebas nativas de integración con diferentes ediciones y configuraciones de Windows.

Un fallo de API, una ruta no resuelta o una ambigüedad se registra como incidencia. Ninguno se convierte en evidencia negativa.

## Próximas capacidades

1. Resolver la cadena de arranque y correlacionar BCD/EFI/BIOS con identidades de volumen sin montar particiones ocultas.
2. Enumerar servicios y controladores mediante SCM y correlacionar dependencias de archivos.
3. Inspeccionar perfiles locales, móviles y redirigidos mediante APIs de perfil y Registro, sin asumir que todos están bajo un único directorio.
4. Identificar dependencias de pagefile, hibernación, recuperación, BitLocker y autenticación.
5. Incorporar pruebas de integración en máquinas Windows desechables y VHD/VHDX.
6. Solo después, definir los requisitos de evidencia negativa y evaluación de volúmenes exclusivamente de datos.
