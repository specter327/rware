# ASP — Flujo de fabricación y entrega de copias

## 1. Actor y alcance

La fabricación de copias distribuibles es una operación reservada al propietario. El usuario final no accede al software de fabricación, al repositorio de aplicaciones ni al código fuente.

El flujo describe la producción de una copia de la pareja ASP-X/ASP-R que posteriormente podrá entregarse al usuario. La fabricación se realizará mediante compilación nativa: el propietario deberá utilizar el sistema operativo y el hardware correspondientes a la plataforma y arquitectura objetivo para la que se produzcan los artefactos.

## 2. Experiencia del propietario

El flujo previsto es:

1. El propietario accede al software interno de fabricación.
2. Selecciona la versión de ASP que desea producir.
3. El propietario ejecuta la fabricación nativa desde el sistema operativo y hardware correspondientes a la plataforma y arquitectura objetivo.
4. El sistema fabrica una copia de ASP-X y ASP-R correspondiente a esa misma versión.
5. Durante la fabricación se asigna a la copia una identificación única y se incorporan los metadatos obligatorios de versión e identificación de copia.
6. El sistema registra la creación de la copia en el registro de fabricación.
7. El propietario recibe la pareja de artefactos producidos y puede distribuirla al usuario.

La unidad de entrega es la pareja completa: ASP-X y ASP-R de la misma versión e identificación de fabricación. No se debe producir ni entregar una pareja con versiones incompatibles.

## 3. Selección de versión

La versión se selecciona explícitamente antes de fabricar. El sistema debe comprobar que la versión seleccionada dispone de los componentes y recursos de fabricación requeridos.

La selección no debe modificar ni reemplazar las copias históricas ya fabricadas. Cada versión y cada copia producida deben poder identificarse de manera independiente.

La compilación/fabricación debe ser nativa para el objetivo seleccionado. El propietario debe disponer y utilizar el sistema operativo correspondiente y hardware compatible con la plataforma y arquitectura objetivo. La fabricación de artefactos para objetivos diferentes deberá realizarse en sus respectivos entornos nativos; no se sustituirá este requisito por ejecutar la fabricación desde un sistema operativo o una arquitectura distintos.

Las reglas de disponibilidad de versiones, validación de artefactos de entrada y autorización de fabricación se concretarán en el diseño técnico.

## 4. Identificación de copia y metadatos

Cada ejecución de fabricación que produzca una pareja distribuible debe generar una identificación de copia única. Esa identificación debe quedar asociada tanto al artefacto ASP-X como al artefacto ASP-R de la pareja.

Como mínimo, los metadatos deben permitir determinar:

- La versión exacta de ASP.
- La identificación única de la copia fabricada.
- La correspondencia entre ASP-X y ASP-R que forman la pareja.

El formato, ubicación y mecanismo de protección de los metadatos se definirán en la especificación técnica. La identificación de copia no debe reutilizarse para otra fabricación.

## 5. Registro de fabricación

La creación de cada pareja debe registrarse en un registro interno de fabricación. El registro es para control del propietario y no forma parte de los artefactos que se entregan al usuario.

El registro podrá implementarse como archivo o como base de datos NoSQL. La tecnología y el formato concretos quedan pendientes de decisión.

El registro deberá permitir consultar, como mínimo:

- Versión seleccionada.
- Identificación única de copia.
- Fecha y hora de fabricación.
- Identidad de la pareja producida y relación entre sus dos artefactos.
- Resultado de la fabricación.

Se evaluará incorporar identificadores criptográficos o hashes de los artefactos para detectar sustituciones o alteraciones. Su obligatoriedad y el algoritmo aplicable se definirán en el diseño técnico.

El registro no debe almacenar claves criptográficas de usuario, secretos de licencia ni otros datos sensibles que no sean necesarios para el control de fabricación.

## 6. Entrega

Una vez fabricada y registrada correctamente, la pareja ASP-X/ASP-R queda disponible para que el propietario la distribuya al usuario.

La entrega debe conservar la correspondencia de versión y copia entre ambos artefactos. El usuario recibe únicamente el software distribuible utilizable; no recibe código fuente, herramientas internas ni acceso al registro privado de fabricación.

## 7. Fallos y consistencia

Una fabricación incompleta o fallida no debe registrarse como una pareja lista para distribución.

El proceso debe distinguir entre:

- Fabricación iniciada.
- Fabricación completada.
- Fabricación fallida o incompleta.
- Pareja registrada y disponible para entrega.

El diseño técnico deberá definir cómo se evita que una caída del proceso deje una pareja parcialmente producida marcada como válida, y cómo se reconcilia el estado de los artefactos con el registro.

## 8. Decisiones pendientes

Quedan por especificar:

- Tecnología y esquema del registro: archivo o base de datos NoSQL.
- Generación y formato de la identificación única de copia.
- Formato, ubicación y validación de metadatos.
- Integridad y verificación de los artefactos fabricados.
- Política de conservación, respaldo y recuperación del registro.
- Tratamiento de reintentos y fabricaciones fallidas.
- Procedimiento de entrega y confirmación de recepción.


## 9. Archivo interno de copias fabricadas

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

El medio de almacenamiento, la política de respaldo, la retención, la protección contra alteraciones y el esquema definitivo de manifiestos quedan sujetos a especificación técnica.


## 10. Archivo interno de copias fabricadas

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

La estructura podrá contener manifiestos y metadatos auxiliares para identificar versión, plataforma, arquitectura, hashes y correspondencia de la pareja. Estos elementos no sustituyen los artefactos originales.

Reglas obligatorias:

- Cada `copy_id` identifica una única fabricación y no se reutiliza.
- Se conserva la pareja exacta ASP-X/ASP-R que fue fabricada y distribuida.
- No se reconstruirá una copia perdida fabricando nuevamente la misma versión: se recuperarán los artefactos originales archivados.
- El archivo interno es privado y accesible únicamente al propietario y a los procesos internos autorizados.
- El usuario no recibe acceso al archivo de copias ni al registro de fabricación.
- La conservación debe permitir localizar y volver a entregar la copia correcta sin depender de que la versión siga disponible en el entorno de fabricación.
- Una copia no se considera archivada ni disponible para reentrega hasta verificar que ambos artefactos y sus metadatos se conservaron íntegramente.

El medio de almacenamiento, la política de respaldo, la retención, la protección contra alteraciones y el esquema definitivo de manifiestos quedan sujetos a especificación técnica.
