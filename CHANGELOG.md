# CHANGELOG Unificado

## DLCOVA
# v0.1.0 - Versión inicial
Fecha: 21/04/2026


## ESPIROMETRIA
# v0.1.0 - Versión inicial
Fecha: 09/04/2025

### Objective
Esta versión fue construida a partir de la versión desarrollada para Cloud Run. El objetivo es desacoplar del proveedor el procesamiento de transformaciones de LabFP.

### Added
El campo `examen_uuid` ahora se genera como un hash SHA-256 del contenido de cada fila (usando los valores de las columnas base), en vez de un UUID aleatorio. Esto garantiza que el mismo contenido siempre produzca el mismo identificador único.


## VOLSP
(No se encontró CHANGELOG.md en volsp)

# CHANGELOG

## v3.0.0 (2026-04-27)
- Unificación de funciones comunes en `commons/utils.py` (especialmente `read_xls`).
- Refactorización de los pipelines de espirometría, volúmenes pulmonares y DLCOVA para usar utilidades centralizadas.
- Corrección de orden de imports y estructura de scripts para mayor robustez y mantenibilidad.
- Validación de funcionamiento correcto con archivos reales de cada módulo.

---

**Nota:** La versión anterior tenía funciones de lectura y transformación duplicadas en cada módulo.
