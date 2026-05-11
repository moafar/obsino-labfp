# Proyecto de Procesamiento de Esquemas de DLCOVA

Este proyecto permite procesar archivos Excel de capacidad de difusión y volúmenes alveolares (DLCOVA), validando y transformando los datos según esquemas configurables para generar archivos de salida listos para migración o análisis.

## Uso

Desde la raíz del proyecto:

```bash
python main.py dlcova "ruta/del/origen.xls"
```

Ejecución directa del módulo:

```bash
python dlcova/main_dlcova.py "ruta/del/origen.xls" [--config ruta/al/config.yaml] [--out ruta/de/salida.xlsx]
```

### Argumentos
- `xls_path`: ruta del archivo de entrada `.xls` o `.xlsx`.
- `--config`: ruta opcional a un archivo `config.yaml`. Si no se indica, el módulo usa `dlcova/config.yaml`.
- `--out`: ruta opcional del archivo de salida `.xlsx`. Si no se indica, se genera un archivo con el mismo nombre de origen y sufijo `_out.xlsx`.

## Resumen del procedimiento

1. **Configuración de esquemas**
   - El archivo `config.yaml` define dos esquemas: `SCHEMA_IN` (entrada) y `SCHEMA_OUT` (salida), que especifican los nombres y tipos de columnas esperados.

2. **Lectura de archivo de entrada**
   - El script recibe como argumento un archivo Excel de entrada.
   - Detecta si el archivo es `.xls` o `.xlsx` y lo lee usando la utilidad común del proyecto.

3. **Validación de entrada**
   - Valida que las columnas y el orden del archivo de entrada coincidan exactamente con `SCHEMA_IN`.
   - Convierte los tipos de datos según lo especificado en el esquema.

4. **Renombrado posicional**
   - Renombra las columnas del archivo de entrada para que coincidan posicionalmente con los nombres base de `SCHEMA_OUT`, excluyendo columnas derivadas.

5. **Transformaciones**
   - Elimina filas completamente vacías.
   - Elimina filas con variables de medición nulas o vacías en ambas columnas base del examen: `dlcocor_pre` y `va_pre`.
   - Normaliza los tipos de datos de acuerdo a `SCHEMA_OUT`.
   - Calcula columnas derivadas como `examen_uuid`, `examen_migrado`, `dlcocor_zscore` y `va_zscore`, cuando hay datos suficientes.

6. **Validación de salida**
   - Valida que el DataFrame transformado cumpla exactamente con el esquema de salida (`SCHEMA_OUT`), tanto en nombres como en orden y tipos.

7. **Escritura de archivo de salida**
   - Escribe el resultado en un archivo `.xlsx` con el nombre original más el sufijo `_out.xlsx`, salvo que se indique una ruta explícita con `--out`.

## En resumen

El proyecto toma un archivo Excel con un formato específico, valida y transforma sus datos según reglas estrictas y un esquema de salida definido, genera columnas adicionales y produce un nuevo archivo Excel listo para su uso o migración. Todo el proceso es configurable y reproducible a través de los esquemas definidos en `config.yaml`.
