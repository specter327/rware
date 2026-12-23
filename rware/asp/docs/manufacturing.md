# ASP — Flujo de fabricación y entrega de copias

## 1. Actor y alcance

La fabricación de copias distribuibles es una operación reservada al propietario. El usuario final no accede a ASP-B, al repositorio de aplicaciones, a las herramientas internas ni al código fuente.

ASP-B (ASP Builder) es la aplicación privada que coordina el proceso. Se ejecuta directamente desde código fuente, no se compila ni se empaqueta como artefacto distribuible. Su contrato y responsabilidades se detallan en [builder.md](builder.md).

La fabricación de ASP-X y ASP-R se realizará mediante compilación nativa: para cada plataforma y arquitectura objetivo, el propietario deberá utilizar el sistema operativo y el hardware correspondientes.

## 2. Experiencia del propietario

El flujo previsto es:

1. El propietario ejecuta ASP-B desde su código fuente.
2. Selecciona la versión de ASP que desea producir.
3. Selecciona la plataforma y arquitectura objetivo.
4. ASP-B valida la disponibilidad de fuentes, recursos y entorno nativo.
5. ASP-B coordina la fabricación de ASP-X y ASP-R de la misma versión.
6. Se asigna una identificación única a la pareja y se incorporan los metadatos obligatorios.
7. ASP-B verifica la correspondencia e integridad de ambos artefactos.
8. ASP-B conserva los artefactos exactos en el archivo privado de copias.
9. ASP-B registra la fabricación y solo entonces marca la pareja como disponible para entrega.
10. El propietario obtiene la pareja distribuible y puede entregarla al usuario.

La unidad de entrega es la pareja completa: ASP-X y ASP-R de la misma versión e identificación de copia. No se debe producir ni entregar una pareja con versiones incompatibles.

## 3. Selección de versión y objetivo

La versión se selecciona explícitamente antes de fabricar. ASP-B debe comprobar que la versión seleccionada dispone de los componentes y recursos de fabricación requeridos.

La selección no debe modificar ni reemplazar las copias históricas ya fabricadas. Cada versión y cada copia producida deben poder identificarse de manera independiente.

La fabricación debe ser nativa para el objetivo seleccionado. El propietario debe disponer y utilizar el sistema operativo correspondiente y hardware compatible con la plataforma y arquitectura objetivo. La fabricación de artefactos para objetivos diferentes deberá realizarse en sus respectivos entornos nativos; no se sustituirá este requisito por ejecutar la fabricación desde un sistema operativo o una arquitectura distintos.

Si ASP-B coordina un entorno de fabricación remoto, la fabricación efectiva deberá realizarse en el entorno nativo autorizado y ASP-B deberá verificar y registrar su identidad. La coordinación remota no convierte una compilación cruzada en fabricación nativa.

## 4. Identificación de copia y metadatos

Cada ejecución de fabricación que produzca una pareja distribuible debe generar una identificación de copia única. Esa identificación debe quedar asociada tanto al artefacto ASP-X como al artefacto ASP-R de la pareja.

Como mínimo, los metadatos deben permitir determinar:

- La versión exacta de ASP.
- La identificación única de la copia fabricada.
- La correspondencia entre ASP-X y ASP-R que forman la pareja.

ASP-B debe mantener un manifiesto interno que relacione la identidad de la copia con los artefactos, la plataforma, la arquitectura, el entorno de fabricación y los datos de integridad.

El formato, ubicación y mecanismo de protección de los metadatos y manifiestos se definirán en la especificación técnica. La identificación de copia no debe reutilizarse para otra fabricación.

## 5. Registro de fabricación

La creación de cada pareja debe registrarse en un registro interno de fabricación. El registro es para control del propietario y no forma parte de los artefactos que se entregan al usuario.

La implementación vigente utiliza un diario JSON Lines (JSONL), esquema 3, con eventos append-only y validación de transiciones al reconstruir el historial. ASP-B debe utilizar `ProcessSafeJsonlBuildRegistry`, que combina exclusión mutua del sistema operativo con recarga del diario bajo bloqueo antes de cada lectura o escritura. La implementación no es una base de datos distribuida ni proporciona resistencia criptográfica contra manipulación del almacenamiento.

El registro deberá permitir consultar, como mínimo:

- Versión seleccionada.
- Identificación única de copia.
- Fecha y hora de fabricación.
- Plataforma, arquitectura y entorno nativo utilizado.
- Identidad de la pareja producida y relación entre sus dos artefactos.
- Identificadores de integridad de cada artefacto.
- Estado y resultado de la fabricación, archivo y disponibilidad.

El registro no debe almacenar claves criptográficas de usuario, secretos de licencia ni otros datos sensibles que no sean necesarios para el control de fabricación.

## 6. Entrega

Una vez fabricada, verificada, archivada y registrada correctamente, la pareja ASP-X/ASP-R queda disponible para que el propietario la distribuya al usuario.

La entrega debe conservar la correspondencia de versión y copia entre ambos artefactos. El usuario recibe únicamente el software distribuible utilizable; no recibe código fuente, ASP-B, herramientas internas, manifiestos privados ni acceso al registro de fabricación.

## 7. Fallos y consistencia

Una fabricación incompleta o fallida no debe registrarse como una pareja lista para distribución.

El proceso debe distinguir entre los estados de solicitud, validación, fabricación, verificación, archivo, registro, disponibilidad, fallo e interrupción. Las transiciones y la reconciliación se definen en [builder.md](builder.md).

No se permite que un artefacto aislado o una pareja incompleta alcance el estado disponible. Una caída del proceso debe reconciliar el estado real de los artefactos, el archivo y el registro antes de reanudar o descartar la fabricación.

## 8. Archivo interno de copias fabricadas

Cada copia fabricada por el propietario debe conservarse íntegramente en el almacenamiento privado de fabricación, organizada en carpetas por identificación única de copia. El archivo interno debe preservar exactamente el software producido y distribuido, de modo que el propietario pueda volver a entregar la misma copia si el usuario pierde sus artefactos.

La estructura conceptual será:

```text
/copy/
└── <copy_id>/
    └── apps/
        ├── aspx/
        │   └── <platform>/<architecture>/<artifacts>
        └── aspr/
            └── <platform>/<architecture>/<artifacts>
```

La estructura podrá contener manifiestos y metadatos auxiliares necesarios para identificar versión, plataforma, arquitectura, hashes y correspondencia de la pareja. Estos elementos no sustituyen los artefactos originales.

Reglas obligatorias:

- Cada `copy_id` identifica una única fabricación y no se reutiliza.
- Se conserva la pareja exacta ASP-X/ASP-R que fue fabricada y distribuida.
- No se reconstruirá una copia perdida fabricando nuevamente la misma versión: se recuperarán los artefactos originales archivados.
- El archivo interno es privado y accesible únicamente al propietario y a los procesos internos autorizados.
- El usuario no recibe acceso al archivo de copias ni al registro de fabricación.
- La conservación debe permitir localizar y volver a entregar la copia correcta sin depender de que la versión siga disponible en el entorno de fabricación.
- Una copia no se considera archivada ni disponible para reentrega hasta verificar que ambos artefactos y sus metadatos se conservaron íntegramente.

ASP-B es responsable de coordinar el archivo y verificar la integridad antes de una reentrega. El medio de almacenamiento, la política de respaldo, la retención, la protección contra alteraciones y el esquema definitivo de manifiestos quedan sujetos a especificación técnica.

## 9. Decisiones pendientes

Quedan por especificar:

- Evolución futura del registro si el volumen de fabricación exige una base de datos transaccional; JSONL esquema 3 es la implementación vigente.
- Generación y formato de la identificación única de copia.
- Formato, ubicación y validación de metadatos.
- Algoritmo de hash y protección del manifiesto.
- Política de conservación, respaldo y recuperación del registro y del archivo.
- Tratamiento de reintentos y fabricaciones fallidas.
- Mecanismo de delegación a entornos nativos.
- Procedimiento de entrega y confirmación de recepción.

## 11. Validación de compatibilidad de la pareja

Antes de marcar una pareja como disponible, ASP-B debe verificar la identidad exacta de ASP-X y ASP-R, versión ASP, `copy_id`, formato, esquemas, proveedores, perfiles, dependencia criptográfica, hashes finales y pruebas de recuperación. Una pareja incoherente o incompleta no puede archivarse como distribuible. La matriz normativa se define en [Contrato de compatibilidad entre versiones y componentes](version-compatibility.md).


## 12. Manifiestos, metadatos y registro de fabricación

Cada artefacto y pareja debe disponer de manifiestos verificables; los archivos asegurados deben incorporar metadatos autenticados y el propietario debe mantener un registro privado independiente. Solo parejas `READY` pueden distribuirse. El contrato completo se define en [Manifiestos y metadatos de fabricación](manifests-and-build-metadata.md).


## 13. Publicación y evidencia del archivo

La pareja se prepara y verifica en staging privado. ASP-B debe generar un manifiesto de archivo determinista que enumere todos los artefactos y manifiestos mediante rutas relativas, rol, tamaño y digest. Debe rechazar enlaces simbólicos, rutas fuera del staging, duplicados y archivos no declarados.

La pareja se publica como un único directorio mediante una operación atómica no-overwrite dentro del mismo volumen. Si no puede garantizarse la publicación atómica, no se declara disponible. El registro de fabricación conserva el digest del manifiesto de archivo; la transición a `READY` requiere ese digest y una verificación posterior a la publicación.

El registro JSONL utiliza esquema 3 para conservar la evidencia de archivo y los recibos de verificación de firmas. `ProcessSafeJsonlBuildRegistry` coordina escritores concurrentes mediante un archivo de bloqueo adyacente y recarga el diario dentro de la sección crítica, evitando que instancias con cachés obsoletas pierdan eventos o reutilicen identidades. El bloqueo se limita a procesos que comparten un sistema de archivos local con semántica de bloqueo compatible; no es un lock distribuido. La modificación de esquema no autoriza a elevar registros anteriores a `READY` ni a asumir que archivos históricos están verificados.


## Integración de ASP-B en rware

La decisión vigente integra ASP-B dentro del repositorio `rware`, bajo `rware/asp/builder/`. Esta decisión reemplaza las frases anteriores que describían ASP-B como código que necesariamente reside en un repositorio privado separado. ASP-B sigue siendo una herramienta de fabricación del propietario y no forma parte de la pareja distribuible ASP-X/ASP-R, pero su ubicación de código fuente es el proyecto rware. La visibilidad efectiva del código depende de la visibilidad del repositorio; no debe suponerse confidencialidad si el repositorio es público.

La primera implementación aporta primitivas de ejecución nativa, validación de objetivo, hash estable de artefactos, inventario físico del archivo y publicación atómica no-overwrite en Linux y Windows. El coordinador, el adaptador PyInstaller, la firma/verificación Ed25519, el registro de estados, la validación del archivo, la reconciliación y la reentrega ya tienen una implementación inicial integrada. Aún faltan las aplicaciones ejecutables ASP-X/ASP-R y sus especificaciones `.spec`, la configuración real de la matriz aprobada y la validación integral en entornos nativos desechables de Windows y GNU/Linux. Hasta completar esas condiciones, no debe habilitarse la distribución de producción.


## 14. Política de confianza Ed25519

La verificación de manifiestos debe utilizar un almacén explícito de claves públicas del fabricante. La implementación `Ed25519TrustStoreVerifier` carga un documento JSON de esquema 1 que declara una identidad y versión de política, y registros de claves con identificador, clave pública Ed25519 en Base64, estado, ventana de validez y fecha de revocación.

El archivo solo se acepta si:
- Es un archivo regular y no un enlace simbólico.
- En POSIX no permite escritura a grupo ni a otros usuarios.
- Su SHA-256 coincide con un pin de 64 caracteres hexadecimales proporcionado por un canal independiente y controlado por el propietario.
- El JSON, esquema, política, identificadores, claves y timestamps superan validación estricta.
- La clave está activa, dentro de su ventana de validez y corresponde a la política y versión exactas del manifiesto.

Una clave revocada nunca valida firmas, incluso si la firma se creó antes de la revocación. Las claves desconocidas, expiradas, aún no válidas, las políticas distintas y los algoritmos distintos de Ed25519 se rechazan. La evaluación de validez temporal depende del reloj del host; el entorno de verificación debe disponer de una hora confiable.

El pin del almacén debe distribuirse/configurarse fuera del propio archivo y no puede derivarse del archivo que se está validando. El documento de confianza no se autentica a sí mismo. Su actualización exige un procedimiento controlado del propietario: generar nueva versión de política, añadir la nueva clave antes de cambiar firmantes, verificar la distribución del nuevo pin y revocar la clave anterior en una nueva versión. La clave privada nunca forma parte del almacén ni del paquete distribuido.

La implementación proporciona verificación y aplicación de revocación; no implementa todavía ceremonia de generación/rotación, backup offline, HSM, doble control, distribución de pins ni una autoridad de tiempo confiable. Esos controles siguen siendo requisitos de producción.


## 15. CLI de fabricación del propietario

La primera interfaz ejecutable del fabricante es el comando `asp-build`, instalado con el extra opcional `rware[builder]`. El comando expone únicamente la operación `build` y delega el trabajo en `BuildCoordinator`; ASP-B continúa siendo una herramienta interna y no se empaqueta dentro de la pareja distribuible.

El propietario debe proporcionar explícitamente:
- Versión ASP, plataforma y arquitectura.
- Raíz del proyecto y rutas de archivo y registro privados.
- Contrato JSON de compatibilidad aprobado.
- Archivo PEM de clave privada Ed25519 y su identificador.
- Almacén de confianza y pin SHA-256 independiente.

La CLI valida que la versión y el objetivo seleccionados coincidan con el contrato de compatibilidad. Utiliza las especificaciones PyInstaller del proyecto por defecto y permite indicar otras rutas que permanezcan dentro de la raíz del proyecto. La fabricación nativa sigue siendo obligatoria.

Ejemplo:

```text
asp-build build --asp-version 3 --platform windows --architecture x86_64 \
  --project-root C:\\workspace\\rware \
  --archive-root D:\\asp-private\\archive \
  --registry D:\\asp-private\\registry\\builds.jsonl \
  --compatibility-file D:\\asp-private\\compatibility.json \
  --signing-key D:\\asp-private\\manufacturer-ed25519.pem \
  --signing-key-id manufacturer-key-1 \
  --trust-store D:\\asp-private\\trust-store.json \
  --trust-store-sha256 <pin-independiente>
```

La clave privada no se recibe como texto, no se registra y no se incorpora a la salida. La CLI solo comunica una copia como resultado cuando el coordinador ha persistido el estado `READY`. Un error devuelve código 2 y no debe interpretarse como una pareja disponible. No se implementa aún una interfaz para modificar contratos de compatibilidad, administrar claves o alterar registros.
