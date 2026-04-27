# v0.1.0 - Versión inicial
Fecha: 09/04/2025

## Objective
Esta versión fue construida a partir de la versión desarrollada para Cloud Run.  El objetivo es desacoplar del proveedor el procesamiento de transformaciones de LabFP.  

## Added
El campo `examen_uuid` ahora se genera como un hash SHA-256 del contenido de cada fila (usando los valores de las columnas base), en vez de un UUID aleatorio. Esto garantiza que el mismo contenido siempre produzca el mismo identificador único.
