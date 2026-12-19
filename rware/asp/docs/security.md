# ASP — Seguridad operacional y distribución

## 1. Principios de seguridad

ASP debe limitar sus operaciones a archivos de usuario autorizados y delegar el procesamiento criptográfico en fscryptography. La selección de una unidad no constituye autorización para modificar el volumen completo.

Antes de iniciar una operación, ASP debe resolver y validar los parámetros, delimitar los archivos objetivo y comunicar el alcance efectivo de la ejecución.

## 2. Autorización y alcance

- No operar sobre dispositivos de bloques, sectores, particiones ni sistemas de archivos en bruto.
- Excluir por defecto ubicaciones críticas del sistema operativo, arranque y componentes necesarios para iniciar el equipo.
- No interpretar --all-units como autorización para procesar indiscriminadamente todos los archivos presentes en el equipo.
- Aplicar una vista previa del alcance y confirmación explícita cuando la operación pueda afectar a un conjunto amplio de archivos.
- Evitar seguir enlaces simbólicos o atravesar límites de recorrido de forma que se amplíe inadvertidamente el alcance autorizado.

Los criterios concretos de exclusión, permisos y autorización deberán detallarse antes de implementar el motor de descubrimiento.

## 3. Recuperación y custodia de claves

La capacidad de recuperar archivos es un requisito independiente del estado de la licencia de uso. ASP-R no debe bloquear la recuperación de archivos previamente asegurados por el mero hecho de que una licencia haya expirado o no pueda validarse.

La clave criptográfica no es la licencia y no debe derivarse de ella. El usuario debe disponer de un mecanismo documentado para conservar y respaldar la clave necesaria para la recuperación.

ASP no debe afirmar que puede recuperar datos si la clave requerida se ha perdido. La estrategia de custodia, exportación, respaldo y validación de claves se especificará antes de la distribución de v1.

## 4. Licenciamiento

Se prevé validación offline de licencia con una vigencia de un año y protección del software distribuible mediante PyArmor.

El diseño de licencias debe separar autorización de uso y recuperación de datos. Los mecanismos de validación offline, tolerancia a cambios de reloj, renovación y tratamiento de instalaciones deberán especificarse antes de fabricar binarios de producción.

## 5. Protección del producto

El código fuente de ASP es privativo y no forma parte de los entregables al usuario. La distribución se limita a los binarios o paquetes utilizables previstos para cada plataforma.

El acceso a repositorios de aplicaciones, versiones, herramientas y procedimientos de fabricación queda reservado al propietario. Los artefactos de distribución deben incorporar metadatos de versión e identificación única de copia.

## 6. Integridad de operación

Las operaciones deben aprovechar las garantías de fscryptography, incluidas las comprobaciones de integridad y la publicación segura de resultados que exponga su API pública.

ASP debe reportar de forma diferenciada archivos procesados, omitidos y fallidos. Un error en un archivo no debe presentarse como éxito global ni ocultar el estado real de los demás archivos.

Los registros no deben contener claves, secretos ni contenido sensible de los archivos. Deben permitir correlacionar la ejecución con la versión y la identificación de copia sin revelar material criptográfico.

## 7. Validación y pruebas

Las pruebas iniciales deben realizarse en entornos controlados y desechables:

- Windows: discos virtuales VHD/VHDX o árboles de archivos de prueba aislados.
- GNU/Linux: imágenes de disco loopback o árboles de archivos de prueba aislados.

No utilizar discos físicos ni datos reales como primer entorno de validación.

La matriz de pruebas debe cubrir, como mínimo:

- Recuperación exacta del contenido y de los nombres esperados.
- Interrupción antes, durante y después de una operación.
- Archivos corruptos, truncados o incompatibles.
- Colisiones de nombres y creación concurrente de destinos.
- Permisos insuficientes y archivos inaccesibles.
- Espacio libre insuficiente.
- Enlaces simbólicos, archivos especiales y cambios concurrentes.
- Fallos parciales y consistencia de los informes.
- Correspondencia estricta entre versiones ASP-X y ASP-R.
- Ejecución con licencia válida, expirada y no disponible, verificando que la recuperación no queda bloqueada por el licenciamiento.

## 8. Criterio de liberación

No se debe considerar una versión apta para distribución hasta que la pareja ASP-X/ASP-R de esa versión haya superado las pruebas de compatibilidad, seguridad operacional y recuperación en cada plataforma declarada como soportada.

Los detalles de formato de metadatos, licencia, custodia de claves, política de exclusión, esquema de parámetros y empaquetado permanecen como decisiones técnicas pendientes.