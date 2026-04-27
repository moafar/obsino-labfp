# === main.py ===
# -*- coding: utf-8 -*-
import io
import logging
import sys
import uuid
from datetime import datetime, timezone
from typing import List

import numpy as np
import pandas as pd
from cloudevents.http import CloudEvent
from functions_framework import cloud_event
from google.api_core import retry
from google.cloud import bigquery, storage

# -----------------------
# Logging (uniforme para Cloud Run gen2)
# -----------------------
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)
logger = logging.getLogger(__name__)
logger.info("******* Inicio de ejecución *******")

# -----------------------
# Configuración
# -----------------------
PROJECT_ID = "observatorio-ino-1"
BQ_DATASET = "laboratorio_pulmonar"
BQ_TABLE   = "tbl_espirometria2"

# Nombres actuales de los buckets
LANDING_BUCKET    = "obsino-labfp-espirometria-landing"
ARCHIVE_BUCKET    = "obsino-labfp-espirometria-archive"
DEADLETTER_BUCKET = "obsino-labfp-espirometria-deadletter"

# -----------------------
# BigQuery: esquema fijo
# -----------------------
SCHEMA_BQ: List[bigquery.SchemaField] = [
    bigquery.SchemaField('examen_fecha', 'TIMESTAMP'),
    bigquery.SchemaField('pte_documento', 'STRING'),
    bigquery.SchemaField('pte_apellido', 'STRING'),
    bigquery.SchemaField('pte_nombre2', 'STRING'),
    bigquery.SchemaField('pte_nombre1', 'STRING'),
    bigquery.SchemaField('pte_fecha_nacimiento', 'TIMESTAMP'),
    bigquery.SchemaField('pte_edad', 'FLOAT'),
    bigquery.SchemaField('pte_sexo', 'STRING'),
    bigquery.SchemaField('pte_peso', 'FLOAT'),
    bigquery.SchemaField('pte_talla', 'FLOAT'),
    bigquery.SchemaField('pte_etnia', 'STRING'),
    bigquery.SchemaField('pte_imc', 'FLOAT'),
    bigquery.SchemaField('pte_asc', 'FLOAT'),
    bigquery.SchemaField('pte_dx', 'STRING'),
    bigquery.SchemaField('antec_disnea', 'STRING'),
    bigquery.SchemaField('antec_tos', 'STRING'),
    bigquery.SchemaField('antec_sibilancias', 'STRING'),
    bigquery.SchemaField('tabaco_producto', 'STRING'),
    bigquery.SchemaField('tabaco_anios_fumando', 'FLOAT'),
    bigquery.SchemaField('tabaco_paquetes_dia', 'FLOAT'),
    bigquery.SchemaField('tabaco_anios_dejado', 'FLOAT'),
    bigquery.SchemaField('tabaco_anios_paquete', 'FLOAT'),
    bigquery.SchemaField('examen_comentarios', 'STRING'),
    bigquery.SchemaField('fvc_pre', 'FLOAT'),
    bigquery.SchemaField('vef1_pre', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_pre', 'FLOAT'),
    bigquery.SchemaField('fvc_post', 'FLOAT'),
    bigquery.SchemaField('vef1_post', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_post', 'FLOAT'),
    bigquery.SchemaField('fvc_pred', 'FLOAT'),
    bigquery.SchemaField('vef1_pred', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_pred', 'FLOAT'),
    bigquery.SchemaField('fvc_lln', 'FLOAT'),
    bigquery.SchemaField('vef1_lln', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_lln', 'FLOAT'),
    bigquery.SchemaField('fvc_uln', 'FLOAT'),
    bigquery.SchemaField('vef1_uln', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_uln', 'FLOAT'),
    bigquery.SchemaField('fvc_sd', 'FLOAT'),
    bigquery.SchemaField('vef1_sd', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_sd', 'FLOAT'),
    bigquery.SchemaField('examen_protocolo', 'STRING'),
    bigquery.SchemaField('calidad_pre', 'STRING'),
    bigquery.SchemaField('calidad_post', 'STRING'),
    bigquery.SchemaField('md_nombre_completo', 'STRING'),
    bigquery.SchemaField('md_apellidos', 'STRING'),
    bigquery.SchemaField('md_nombres', 'STRING'),
    bigquery.SchemaField('tec_nombre_completo', 'STRING'),
    bigquery.SchemaField('tec_apellidos', 'STRING'),
    bigquery.SchemaField('tec_nombres', 'STRING'),
    bigquery.SchemaField('firma_nombre_completo', 'STRING'),
    bigquery.SchemaField('firma_apellidos', 'STRING'),
    bigquery.SchemaField('firma_nombres', 'STRING'),
    bigquery.SchemaField('firma_boolean', 'BOOLEAN'),
    bigquery.SchemaField('firma_fecha', 'TIMESTAMP'),
    bigquery.SchemaField('examen_interpretacion', 'STRING'),
    bigquery.SchemaField('sala_nombre', 'STRING'),
    bigquery.SchemaField('sala_humedad', 'FLOAT'),
    bigquery.SchemaField('sala_temperatura', 'FLOAT'),
    bigquery.SchemaField('sala_presion', 'FLOAT'),
    bigquery.SchemaField('examen_uuid', 'STRING'),
    bigquery.SchemaField('examen_migrado', 'STRING'),
    bigquery.SchemaField('vef1_zscore', 'FLOAT'),
    bigquery.SchemaField('fvc_zscore', 'FLOAT'),
    bigquery.SchemaField('vef1_fvc_zscore', 'FLOAT')
]

# Columnas a parsear (espirometría)
TS_COLS = [
    'examen_fecha',
    'pte_fecha_nacimiento',
    'firma_fecha',
]  # dd/mm/yyyy → TIMESTAMP

BOOL_COLS = [
    'firma_boolean',
]

FLOAT_COLS = [
    # Demografía/antropometría
    'pte_edad','pte_peso','pte_talla','pte_imc','pte_asc',
    # Tabaquismo
    'tabaco_anios_fumando','tabaco_paquetes_dia','tabaco_anios_dejado','tabaco_anios_paquete',
    # Variables espiro (pre/post/pred/lln/uln/sd)
    'fvc_pre','vef1_pre','vef1_fvc_pre',
    'fvc_post','vef1_post','vef1_fvc_post',
    'fvc_pred','vef1_pred','vef1_fvc_pred',
    'fvc_lln','vef1_lln','vef1_fvc_lln',
    'fvc_uln','vef1_uln','vef1_fvc_uln',
    'fvc_sd','vef1_sd','vef1_fvc_sd',
    # Ambiente
    'sala_humedad','sala_temperatura','sala_presion',
    # Z-scores
    'vef1_zscore','fvc_zscore','vef1_fvc_zscore',
]

# Límite tamaño (5 MB)
MAX_BYTES = 5 * 1024 * 1024

# Retries
RETRY_3 = retry.Retry(
    predicate=retry.if_exception_type(Exception),
    deadline=60.0,
    initial=1.0,
    maximum=8.0,
    multiplier=2.0
)

# -----------------------
# Clientes
# -----------------------
storage_client = storage.Client(project=PROJECT_ID)
bq_client = bigquery.Client(project=PROJECT_ID)

# -----------------------
# Utilidades
# -----------------------
def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

def _is_xls(name: str) -> bool:
    return name.lower().endswith(".xls")

def _archive_key(original_name: str) -> str:
    now = datetime.now(timezone.utc)
    y, m, d = now.strftime("%Y"), now.strftime("%m"), now.strftime("%d")
    return f"{y}/{m}/{d}/{original_name}__{_utc_stamp()}"

@RETRY_3
def _move_blob(src_bucket: str, src_name: str, dst_bucket: str, dst_name: str) -> None:
    sb = storage_client.bucket(src_bucket)
    db = storage_client.bucket(dst_bucket)
    blob = sb.blob(src_name)
    sb.copy_blob(blob, db, dst_name)
    blob.delete()

@RETRY_3
def _download_bytes(bucket: str, name: str) -> bytes:
    return storage_client.bucket(bucket).blob(name).download_as_bytes()

def _blob_exists(bucket: str, name: str) -> bool:
    try:
        return storage_client.bucket(bucket).blob(name).exists()
    except Exception:
        return True  # Si no podemos verificar, asumimos que podría existir.

# --- Sniffer para diferenciar XLS vs XLSX (aunque la extensión sea .xls)
def _sniff_excel_format(content: bytes) -> str:
    """Devuelve 'xls', 'xlsx' o 'unknown' según cabecera binaria."""
    hdr = content[:8]
    if hdr.startswith(b'PK\x03\x04'):
        return 'xlsx'   # ZIP → XLSX
    if hdr.startswith(b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1'):
        return 'xls'    # OLE2/CFBF → XLS
    return 'unknown'

def _load_single_sheet_xls(content: bytes) -> pd.DataFrame:
    fmt = _sniff_excel_format(content)
    if fmt == 'unknown':
        raise ValueError("Formato de Excel desconocido o archivo dañado")

    engine = 'xlrd' if fmt == 'xls' else 'openpyxl'

    if fmt == 'xlsx':
        logger.warning("Contenido XLSX detectado (ZIP) leído con openpyxl aunque la extensión sea .xls")

    xls = pd.ExcelFile(io.BytesIO(content), engine=engine)
    sheets = xls.sheet_names
    if len(sheets) != 1:
        raise ValueError(f"XLS inválido: se esperaban 1 hoja, se encontraron {len(sheets)}: {sheets}")

    return pd.read_excel(xls, sheet_name=sheets[0], header=0, engine=engine, dtype=str)

# === Aplicar nombres del esquema ignorando los encabezados reales ===
def _apply_bq_schema_names(df: pd.DataFrame) -> pd.DataFrame:
    """
    Asigna los nombres de columnas definidos en SCHEMA_BQ ignorando los encabezados del XLS.
    Requiere que el archivo tenga el MISMO NÚMERO y ORDEN de columnas que SCHEMA_BQ.
    Si el archivo trae columnas extra al final, se recortan.
    """
    expected = [f.name for f in SCHEMA_BQ[:-5]]  # excluye las 5 columnas que se crearán en transform
    n_expected = len(expected)
    n_found = df.shape[1]

    if n_found < n_expected:
        raise ValueError(f"El archivo tiene menos columnas ({n_found}) que las esperadas ({n_expected}).")
    if n_found > n_expected:
        df = df.iloc[:, :n_expected]
        logger.warning(f"El archivo tiene más columnas ({n_found}) que las esperadas ({n_expected}). Se recortaron las extras.")

    df = df.copy()
    df.columns = expected
    return df

def calcular_zscores(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calcula zscores para VEF1, FVC y VEF1/FVC con base en los valores predichos y la SD.
    Si SD es 0, asigna zscore = 0 y lo reporta en el log.
    """
    if df.empty:
        return df

    required_columns = ['vef1_pre', 'fvc_pre', 'vef1_fvc_pre',
                        'vef1_pred', 'fvc_pred', 'vef1_fvc_pred',
                        'vef1_sd', 'fvc_sd', 'vef1_fvc_sd']

    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"El DataFrame no contiene las columnas necesarias: {', '.join(missing)}")

    df['vef1_zscore'] = np.where(df['vef1_sd'] != 0,
                                 (df['vef1_pre'] - df['vef1_pred']) / df['vef1_sd'], 0.0)
    df['fvc_zscore'] = np.where(df['fvc_sd'] != 0,
                                (df['fvc_pre'] - df['fvc_pred']) / df['fvc_sd'], 0.0)
    df['vef1_fvc_zscore'] = np.where(df['vef1_fvc_sd'] != 0,
                                     (df['vef1_fvc_pre'] - df['vef1_fvc_pred']) / df['vef1_fvc_sd'], 0.0)

    # Reportar SD=0
    for col in ['vef1_sd', 'fvc_sd', 'vef1_fvc_sd']:
        n_zeros = (df[col] == 0).sum()
        if n_zeros > 0:
            logger.warning(f"Se encontraron {n_zeros} valores con {col} = 0. Se asignó zscore = 0 en esos casos.")

    return df

def transform(df: pd.DataFrame) -> pd.DataFrame:
    base_cols = [f.name for f in SCHEMA_BQ[:-5]]
    df = df[base_cols].copy()

    # Timestamps dd/mm/yyyy
    for c in TS_COLS:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], format="%d/%m/%Y", errors="coerce", dayfirst=True)

    # Floats
    for c in FLOAT_COLS:
        if c in df.columns:
            df[c] = (
                df[c].astype(str).str.replace(",", ".", regex=False)
                .pipe(pd.to_numeric, errors="coerce")
            )

    # Booleans
    truthy = {"1","true","t","yes","y","si","sí","verdadero"}
    falsy  = {"0","false","f","no","n","falso"}
    for c in BOOL_COLS:
        if c in df.columns:
            df[c] = (
                df[c].astype(str).str.strip().str.lower()
                .map(lambda x: True if x in truthy else False if x in falsy else None)
            )

    # === UUID y timestamp de migración (alineados con SCHEMA_BQ) ===
    df["examen_uuid"] = [str(uuid.uuid4()) for _ in range(len(df))]
    # SCHEMA define STRING → guardar ISO-8601 UTC
    df["examen_migrado"] = datetime.now(timezone.utc).isoformat()

    # === Z-scores (VEF1, FVC, VEF1/FVC) ===
    try:
        df = calcular_zscores(df)
    except ValueError as e:
        logger.warning(f"No se calcularon z-scores por columnas faltantes: {e}")
        for col in ["vef1_zscore", "fvc_zscore", "vef1_fvc_zscore"]:
            if col not in df.columns:
                df[col] = np.nan

    return df

@RETRY_3
def _append_to_bigquery(df: pd.DataFrame) -> int:
    table_id = f"{PROJECT_ID}.{BQ_DATASET}.{BQ_TABLE}"
    job_config = bigquery.LoadJobConfig(
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        schema=SCHEMA_BQ,
        autodetect=False
    )
    job = bq_client.load_table_from_dataframe(df, table_id, job_config=job_config)
    result = job.result()
    return result.output_rows or 0

def _reject_and_move(reason: str, bucket: str, name: str) -> None:
    logger.warning(f"Descartando objeto. Motivo='{reason}' bucket='{bucket}' name='{name}'")
    try:
        _move_blob(bucket, name, DEADLETTER_BUCKET, _archive_key(name))
    except Exception as e:
        logger.error(f"No se pudo mover a deadletter: {e}", exc_info=True)

def _succeed_and_archive(bucket: str, name: str) -> None:
    try:
        _move_blob(bucket, name, ARCHIVE_BUCKET, _archive_key(name))
    except Exception as e:
        logger.error(f"No se pudo archivar: {e}", exc_info=True)
        try:
            storage_client.bucket(bucket).blob(name).delete()
        except Exception as e2:
            logger.error(f"No se pudo eliminar de landing: {e2}", exc_info=True)

# -----------------------
# Entry point (usar este nombre en --entry-point)
# -----------------------
@cloud_event
def obsino_labfp_espirometria_etl(event: CloudEvent):
    """
    Trigger: storage.objects.finalize
    Política: SOLO .xls (por nombre), pero detecta XLSX por contenido.
    Requiere 1 hoja y <=5MB. No deja nada en landing.
    Ignora encabezados reales y aplica SCHEMA_BQ.
    """
    data = event.data or {}
    bucket = data.get("bucket")
    name   = data.get("name")
    size_s = data.get("size")

    success = False
    moved   = False

    try:
        logger.info(f"Evento recibido: bucket='{bucket}' name='{name}' size='{size_s}'")

        if not bucket or not name:
            logger.error("Evento inválido: faltan 'bucket' o 'name'.")
            return

        if bucket != LANDING_BUCKET:
            logger.warning(f"Bucket no esperado: '{bucket}'. Esperado: '{LANDING_BUCKET}'. Se descarta el evento.")
            return

        # Extensión
        if not _is_xls(name):
            _reject_and_move("Extensión no permitida (solo .xls)", bucket, name)
            moved = True
            return

        # Tamaño
        try:
            size = int(size_s) if size_s is not None else None
        except ValueError:
            size = None
        if size is None or size > MAX_BYTES:
            _reject_and_move(f"Tamaño inválido o excede 5MB (size={size})", bucket, name)
            moved = True
            return

        # Descargar y leer
        content = _download_bytes(bucket, name)
        try:
            df_raw = _load_single_sheet_xls(content)
            df_raw = _apply_bq_schema_names(df_raw)
        except Exception as e:
            _reject_and_move(f"XLS inválido: {e}", bucket, name)
            moved = True
            return

        logger.info(f"DataFrame cargado y renombrado. Filas={len(df_raw)}")

        # Transformación (si aquí falla, el except moverá a deadletter)
        df_tx = transform(df_raw)

        # Eliminar filas completamente vacías (todas las columnas NaN)
        df_tx = df_tx.dropna(how="all")

        # --- Carga a BigQuery ---
        rows = _append_to_bigquery(df_tx)
        logger.info(f"Carga a BQ → {PROJECT_ID}.{BQ_DATASET}.{BQ_TABLE}. Filas insertadas={rows}")

        # Éxito → ARCHIVO A ARCHIVE
        _succeed_and_archive(bucket, name)
        moved = True
        success = True
        logger.info("Archivo archivado correctamente.")

    except Exception as e:
        logger.error(f"Fallo no controlado: {e}", exc_info=True)
        if bucket and name:
            _reject_and_move("Error no controlado en pipeline", bucket, name)
            moved = True
    finally:
        # Último salvavidas
        try:
            if not success and not moved and bucket and name and _blob_exists(bucket, name):
                logger.warning("Post-finally: moviendo a deadletter por estado inconsistente.")
                _reject_and_move("Finalización forzada a deadletter", bucket, name)
        except Exception as fe:
            logger.error(f"Fallo en salvavidas a deadletter: {fe}", exc_info=True)
        logger.info("======= Ejecución finalizada =======")