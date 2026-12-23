# ASP — Seguridad operacional y distribución

## 1. Principios de seguridad

ASP opera exclusivamente a nivel de archivos y delega el procesamiento criptográfico en fscryptography. ASP-X debe clasificar cada unidad seleccionada como principal o secundaria. La principal contiene el sistema operativo y el entorno de usuarios y requiere protección estricta de sus dependencias. Las secundarias contienen exclusivamente datos y admiten una política de aseguramiento más amplia. ASP-X debe escanear ampliamente las unidades seleccionadas y asegurar todos los archivos elegibles, incluidos los datos internos de aplicaciones. Las bases de datos, credenciales, secretos y configuraciones de aplicaciones no son categorías de exclusión. La clasificación solo debe proteger los archivos cuya transformación pueda comprometer el arranque, la estabilidad o las funciones esenciales del sistema operativo. Una condición de uso activo que impida obtener una vista consistente puede aplazar temporalmente el archivo, pero no excluirlo permanentemente. ASP-R debe escanear las unidades seleccionadas y detectar automáticamente los archivos asegurados, sin selección individual.

La selección de una unidad no constituye autorización para modificar sectores, particiones ni el volumen como dispositivo de bloques. Antes de iniciar una operación, ASP debe resolver y validar los parámetros, delimitar el ámbito efectivo y comunicarlo al usuario.

## 2. Autorización y alcance

- No operar sobre dispositivos de bloques, sectores, particiones ni sistemas de archivos en bruto.
- ASP-X debe escanear ampliamente las unidades admitidas y aplicar a cada archivo la política de clasificación y protección establecida en [classification-policy.md](classification-policy.md).
- No interpretar --all-units como autorización para operar sobre sectores, particiones o dispositivos de bloques; sí implica escanear ampliamente los archivos de las unidades admitidas y aplicar a cada archivo la política de clasificación.
- Aplicar una vista previa del alcance y confirmación explícita cuando la operación pueda afectar a un conjunto amplio de archivos.
- Evitar seguir enlaces simbólicos o atravesar límites de recorrido de forma que se amplíe inadvertidamente el alcance autorizado.

La política de clasificación establece las categorías, el tratamiento obligatorio de datos de aplicaciones y las pruebas mínimas. Windows y GNU/Linux disponen de perfiles separados en [profiles/windows.md](profiles/windows.md) y [profiles/gnu-linux.md). Ninguna plataforma debe declararse compatible hasta validar su propio perfil.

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

## 9. Integridad de manifiestos y separación de confianza

La firma del fabricante autentica manifiestos y hashes de artefactos, pero no sustituye la autenticación AEAD de los archivos asegurados. Los metadatos de archivo solo son confiables después de verificarse criptográficamente. El registro privado de fabricación no debe contener claves ni convertirse en dependencia de recuperación. Los requisitos se detallan en [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md).

## Registro privado y metadatos de recuperación

El registro JSONL inicial aplica permisos restrictivos en POSIX y evita rutas de archivo que sean enlaces simbólicos. Su alcance es de un único proceso escritor y no ofrece protección criptográfica contra manipulación deliberada. Debe almacenarse en un directorio privado, respaldarse y no exponerse al usuario.

Los metadatos tipados no son confiables hasta que el formato de fscryptography los autentique junto con el contenido. La coincidencia estructural de `copy_id`, versión, formato y backend es necesaria, pero no suficiente para autorizar recuperación. La firma de manifiestos, la autenticación AEAD y la protección del registro son controles independientes.


## Seguridad del proceso de fabricación privado

El código fuente ASP-B, claves de firma, credenciales, configuración de entornos nativos y archivo maestro de copias no deben residir en el repositorio público ni en los paquetes de usuario. ASP-B consume contratos públicos versionados e identificados de forma exacta.

La publicación de una pareja debe ser atómica y no-overwrite. Un fallo entre la publicación del archivo y la persistencia del estado debe bloquear la entrega y requerir reconciliación; nunca se resuelve suponiendo que el último paso se completó. La verificación de archivo debe cubrir ambos binarios y todos los manifiestos mediante un inventario determinista.


## Política de selección de unidades del MVP

La política operativa vigente de ASP-X es deliberadamente más flexible que la clasificación conservadora descrita en documentos anteriores:

- La unidad principal se incluye por defecto.
- `--skip-principal` la excluye.
- `--all-units` añade todas las demás unidades/sistemas de archivos montados que el sistema permita descubrir.
- Si no se indica `--all-units`, no se incluyen unidades secundarias.
- Los resultados de clasificación, dependencias y descubrimiento son orientativos para el alcance de MVP; la falta de evidencia completa no bloquea automáticamente el procesamiento.
- La exploración y el cifrado son best-effort: pueden quedar archivos o unidades sin procesar por permisos, errores, tipos de archivo, límites de montaje o falta de disponibilidad.

Ejemplos:

```bash
# Unidad principal (comportamiento predeterminado)
aspx --assure-units --key-file ./recovery.key

# Todas las unidades montadas
aspx --assure-units --all-units --key-file ./recovery.key

# Solo unidades secundarias
aspx --assure-units --skip-principal --all-units --key-file ./recovery.key

# Excluir la principal sin añadir secundarias no produce un ámbito válido
aspx --assure-units --skip-principal --key-file ./recovery.key
```

La ejecución mantiene previsualización por defecto; `--yes` aplica los cambios después de revisar el informe. Incluir la unidad principal conlleva un riesgo sustancial de pérdida temporal o permanente de operatividad del sistema si se cifran archivos críticos o activos. ASP no garantiza que el sistema siga arrancando ni que todos los archivos sean detectados. La recuperación requiere conservar la clave correcta y disponer de ASP-R.
