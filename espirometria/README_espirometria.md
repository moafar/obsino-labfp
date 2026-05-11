# Proyecto de Procesamiento de Esquemas de Espirometría

Este proyecto permite procesar archivos Excel (.XLS) de espirometría, validando y transformando los datos según esquemas configurables, para generar archivos de salida listos para migración o análisis.

## Resumen del procedimiento

1. **Configuración de esquemas**
   - El archivo `config.yaml` define dos esquemas: `SCHEMA_IN` (entrada) y `SCHEMA_OUT` (salida), que especifican los nombres y tipos de columnas esperados.

2. **Lectura de archivo de entrada**
   - El script recibe como argumento un archivo `.XLS` (Excel) de entrada.
   - Detecta si el archivo es `.xls` o `.xlsx` y lo lee usando la librería adecuada.

3. **Validación de entrada**
   - Valida que las columnas y el orden del archivo de entrada coincidan exactamente con `SCHEMA_IN`.
   - Convierte los tipos de datos según lo especificado en el esquema.

4. **Renombrado posicional**
   - Renombra las columnas del archivo de entrada para que coincidan posicionalmente con los nombres de `SCHEMA_OUT` (excepto columnas derivadas).

5. **Transformaciones**
   - Elimina filas completamente vacías.
   - Elimina filas con variables de medición nulas o vacías (fvc_pre", "vef1_pre", "vef1_fvc_pre", "fvc_post" "vef1_post", "vef1_fvc_post")
   - Normaliza los tipos de datos de acuerdo a `SCHEMA_OUT`.
   - Calcula columnas derivadas como UUID, timestamp de migración y z-scores (si hay datos suficientes).

6. **Validación de salida**
   - Valida que el DataFrame transformado cumpla exactamente con el esquema de salida (`SCHEMA_OUT`), tanto en nombres como en orden y tipos.

7. **Escritura de archivo de salida**
   - Escribe el resultado en un archivo `.XLSX` (Excel) con el nombre original más el sufijo `_out.xlsx`.

## En resumen

El proyecto toma un archivo Excel con un formato específico, valida y transforma sus datos según reglas estrictas y un esquema de salida definido, genera columnas adicionales, y produce un nuevo archivo Excel listo para su uso o migración. Todo el proceso es configurable y reproducible a través de los esquemas definidos en `config.yaml`.
