# ASP — Configuración y parámetros de ejecución

## 1. Principio

Las modalidades CLI, web y archivo de parámetros deben converger en un único contrato de configuración: ExecutionParametersInterface.

La interfaz de ejecución no debe mantener reglas de negocio divergentes entre modalidades. La fuente de parámetros se resuelve, valida y normaliza antes de iniciar cualquier operación sobre archivos.

## 2. Fuente de parámetros

El argumento --parameters-source recibe una ruta de archivo que contiene parámetros de ejecución.

Reglas de resolución:

1. Si la fuente indicada existe y puede leerse, sus parámetros prevalecen sobre los valores recibidos por CLI.
2. Si la fuente indicada no existe, se utiliza la configuración procedente de CLI.
3. Si la fuente existe pero está malformada, no es legible o contiene valores inválidos, la ejecución debe detenerse con un error explícito; no debe ocultarse el problema mediante fallback silencioso.
4. Antes de operar, ASP debe mostrar o confirmar la configuración efectiva, salvo que una modalidad de ejecución previamente autorizada defina otro comportamiento seguro.

El formato del archivo, el esquema versionado y las reglas de tipos y validación se definirán en el diseño técnico.

## 3. Parámetros y clasificación del ámbito de almacenamiento

Cada unidad admitida debe identificarse previamente como **principal** o **secundaria**:

- **Principal:** contiene el sistema operativo y el entorno de usuarios. Ejemplos habituales: `C:\\` en Windows y `/` en GNU/Linux.
- **Secundaria:** contiene exclusivamente datos y no aloja el sistema operativo ni su entorno de usuarios. Ejemplos: `E:\\` en Windows y volúmenes de datos montados bajo `/mnt/media/*` en GNU/Linux.

Los ejemplos son convenciones, no reglas universales. La clasificación debe basarse en la identidad, función y contenido real de la unidad, junto con la configuración explícita y el perfil de plataforma. No basta con que una ruta comience por `/mnt/media/` ni con que una unidad tenga una letra distinta de `C:`.

- `--all-units`: selecciona todas las unidades admitidas, aplicando a cada una la política correspondiente a su tipo.
- `--only-principal-unit`: limita la selección a la unidad principal.

La política de la unidad principal protege las dependencias del sistema operativo y del entorno de usuarios. La política de las secundarias permite asegurar de forma más amplia los archivos de datos, sin aplicar exclusiones propias de componentes del sistema operativo que no residan allí. Aun en una secundaria deben respetarse la estabilidad del archivo, la consistencia de bases de datos, los tipos de entrada soportados, los límites de montaje y cualquier dependencia esencial detectada.

Si una unidad declarada secundaria contiene componentes de arranque, sistema operativo o entorno de usuarios, ASP debe detectar la contradicción y no tratarla silenciosamente como un volumen de datos puro. La resolución debe producir una clasificación explícita y segura.

La selección de unidades determina dónde descubrir archivos. No habilita operaciones sobre sectores, particiones ni dispositivos de bloques. Los parámetros mutuamente excluyentes deben validarse antes de comenzar el recorrido.

## 4. Temporizador

- --time X establece un temporizador expresado en segundos.
- El temporizador debe ser visible durante la espera y permitir cancelación.
- La expiración o cancelación debe impedir que comience una operación no iniciada.
- El comportamiento ante una cancelación durante una operación en curso debe definirse de forma segura y coherente con las garantías de fscryptography; no se debe asumir que una transformación parcial puede abandonarse sin limpieza.

## 5. Preparación de configuración

- --prepare-cli prepara un archivo de configuración para uso con la interfaz CLI.
- --prepare-web prepara un archivo de configuración compatible con la interfaz web.

Ambos modos deben generar configuraciones compatibles con el contrato común ExecutionParametersInterface. Las diferencias de presentación no deben cambiar el significado de los parámetros.

## 6. Modo silencioso

--quiet silencia estadísticas, progreso y monitoreo ordinario en terminal durante la operación.

El modo silencioso nunca debe suprimir:

- Errores y fallos de operación.
- Advertencias críticas de seguridad.
- Solicitudes de autorización o confirmación obligatorias.
- Información imprescindible para evitar una acción destructiva o ambigua.

El silencio de la interfaz no implica desactivar los registros internos requeridos para auditoría y diagnóstico.

## 7. Descubrimiento de unidades

El descubrimiento de unidades utilizará psutil como fuente común de información sobre particiones montadas, puntos de montaje, sistemas de archivos y datos de uso disponibles. El acceso a psutil estará encapsulado detrás de un adaptador y un contrato de proveedor.

La clasificación de una unidad como principal o secundaria no será realizada exclusivamente por psutil. El proveedor específico del sistema operativo deberá completar el inventario con evidencia nativa y funcional para identificar el sistema operativo, el entorno de usuarios, las dependencias distribuidas y los límites de recorrido.

El núcleo de ASP consumirá resultados normalizados y no dependerá directamente de APIs específicas de Windows o GNU/Linux. Los detalles del contrato y del procedimiento se definen en [storage-discovery.md](storage-discovery.md).
