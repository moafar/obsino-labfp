# CHANGELOG

## v3.2.1 (2026-05-14)

### Repositorio
- Se configuró Git para ignorar el contenido generado dentro de `staging/`.
- Se agregó `staging/.gitkeep` para conservar la carpeta `staging/` en el repositorio incluso cuando esté vacía.

### Dispatcher
- Se ajustó el dispatcher principal para ejecutar los ETL como módulos Python mediante `python -m`, en lugar de invocar directamente las rutas de los scripts.

## v3.2.0 (2026-05-11)

### Espirometría
- Nueva regla de transformación: Eliminar filas con variables de medición nulas o vacías (fvc_pre", "vef1_pre", "vef1_fvc_pre", "fvc_post" "vef1_post", "vef1_fvc_post")

### DLCOVA
- Nueva regla de transformación: Eliminar filas con variables de medición nulas o vacías en `dlcocor_pre` y `va_pre`.

### Volúmenes pulmonares
- Nueva regla de transformación: Eliminar filas con variables de medición nulas o vacías en `tlc_pre`, `rv_pre` y `rv_tlc_pre`.

## v3.1.0 (2026-04-27)

### Commons
- El campo `examen_uuid` ahora se genera como un hash SHA-256 del contenido de cada fila (usando los valores de las columnas base), en vez de un UUID aleatorio. Esto garantiza que el mismo contenido siempre produzca el mismo identificador único.

## v3.0.0 (2026-04-27)

A partir de la version 3 (v3.0.0) se unifica la plataforme de ELT para todas las pruebas de LabFP.  En el momento de la integración están desarrollados: Espirometría (espirometria), Capacidad de Difusión y Volúmenes Alveolares (dlcova) y Volúmenes Pulmonares (volsp).  Para esa integración se realizaron estas tareas:

- Unificación de funciones comunes en `commons/utils.py` (especialmente `read_xls`).
- Refactorización de los pipelines de espirometría, volúmenes pulmonares y DLCOVA para usar utilidades centralizadas.
- Corrección de orden de imports y estructura de scripts para mayor robustez y mantenibilidad.
- Validación de funcionamiento correcto con archivos reales de cada módulo.