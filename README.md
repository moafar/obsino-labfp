# LabFP ETL Integrado

Este proyecto integra los flujos ETL de las pruebas de función pulmonar del Laboratorio de Función Pulmonar (LabFP):

- **Espirometría**
- **Capacidad de Difusión y Volúmenes Alveolares (DLCOVA)**
- **Volúmenes Pulmonares (VOLSP)**

A partir de la versión 3.0.0, todos los módulos comparten utilidades y una estructura común, facilitando la ejecución y el mantenimiento.

## Estructura de módulos
- `espirometria/`: Procesamiento de datos de espirometría.
- `dlcova/`: Procesamiento de datos de capacidad de difusión y volúmenes alveolares.
- `volsp/`: Procesamiento de datos de volúmenes pulmonares.
- `commons/`: Funciones y utilidades compartidas (por ejemplo, lectura de archivos, generación de identificadores únicos, etc).

## Ejecución integrada

El archivo `main.py` en la raíz actúa como **dispatcher** para lanzar cualquier flujo ETL desde la raíz del proyecto. La sintaxis general es:

```bash
python main.py <modulo> [args]
```

Donde `<modulo>` puede ser:
- `espirometria`
- `dlcova`
- `volsp`

Ejemplo para ejecutar el flujo de espirometría:

```bash
python main.py espirometria "ruta/del/origen.xls"
```

Cada módulo acepta sus propios argumentos, que pueden consultarse en su README específico:
- `espirometria/README_espirometria.md`
- `dlcova/README_dlcova.md`
- `volsp/README_volsp.md`

## Flujo general de procesamiento

Todos los módulos integrados siguen el mismo patrón de ejecución y transformación de datos:

1. **Carga de configuración**
   - El módulo carga su archivo `config.yaml` local.
   - La configuración define al menos dos esquemas: `SCHEMA_IN` para la estructura esperada del archivo fuente y `SCHEMA_OUT` para la estructura final del dataset transformado.

2. **Lectura del archivo de entrada**
   - El flujo recibe como argumento un archivo fuente, normalmente en formato Excel.
   - El proceso detecta el tipo de archivo soportado y lo carga con la utilidad común correspondiente.

3. **Validación del esquema de entrada**
   - Se verifica que las columnas del archivo de origen coincidan con el esquema esperado en nombre, orden y tipo de dato.
   - Cuando corresponde, se normalizan o convierten tipos de datos antes de continuar.

4. **Mapeo al esquema de salida**
   - Las columnas se renombran o reordenan para ajustarse al esquema técnico definido en `SCHEMA_OUT`.
   - En esta etapa también se preparan las columnas derivadas que no existen en el archivo de origen.

5. **Transformaciones del ETL**
   - Se eliminan filas completamente vacías.
   - Se aplican las transformaciones propias de cada módulo, según se describe en su README específico.
   - Se normalizan tipos de datos y formatos según el esquema de salida.
   - Se calculan campos derivados comunes, como identificadores, timestamps de migración u otras métricas calculadas cuando la información disponible lo permite.

6. **Validación del esquema de salida**
   - El resultado transformado se valida contra `SCHEMA_OUT` para asegurar consistencia estructural antes de exportar.

7. **Escritura del archivo de salida**
   - El módulo genera un archivo de salida con los datos transformados, listo para integración, migración o análisis posterior.

## Cambios relevantes recientes
- **v3.2.0**: Nueva regla en espirometría para eliminar filas con variables de medición nulas o vacías.
- **v3.1.0**: El identificador `examen_uuid` ahora es un hash SHA-256 del contenido de cada fila, garantizando unicidad basada en datos.
- **v3.0.0**: Unificación de la plataforma ETL y centralización de utilidades.

Para más detalles sobre cambios y reglas específicas, consultar el archivo `CHANGELOG.md`.

## Arquitectura de los módulos y configuración

Cada módulo (`espirometria`, `dlcova`, `volsp`) sigue una arquitectura similar y requiere un archivo de configuración `config.yaml` en su respectiva carpeta. Este archivo define el esquema de entrada esperado para los datos y otros parámetros relevantes para el procesamiento.

### Estructura típica de `config.yaml`
Debe tener dos bloques principales:
- `SCHEMA_IN`, que especifica los nombres de las columnas de ENTRADA y su correspondiente tipo de dato requeridas para cada tipo de prueba.
- `SCHEMA_OUT`, que define los nombres técnicos que adoptarán las columnas en el dataset de salida, incluyendo aquellas que se generen dentro del mismo ETL.

**Notas:**
- Es fundamental que el archivo `config.yaml` de cada módulo esté correctamente definido y actualizado según el formato y variables requeridas para el procesamiento de datos.
- Para detalles adicionales sobre parámetros opcionales, argumentos de ejecución o reglas específicas de transformación, consultar el README de cada módulo.