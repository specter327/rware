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

## 3. Parámetros de ámbito de almacenamiento

- --all-units: selecciona todas las unidades de almacenamiento admitidas por la política de ASP.
- --only-principal-unit: limita la selección a la unidad principal.

La selección de unidades determina dónde descubrir archivos. No habilita operaciones sobre sectores, particiones ni dispositivos de bloques. Las unidades del sistema, arranque y otros ámbitos sensibles deben excluirse salvo que exista una política explícita que autorice archivos concretos.

Los parámetros mutuamente excluyentes deben validarse antes de comenzar el recorrido.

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