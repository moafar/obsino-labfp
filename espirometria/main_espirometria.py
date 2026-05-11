#!/usr/bin/env python3
from __future__ import annotations

# ------------------------------------------------------------
# Imports estándar
# ------------------------------------------------------------
import argparse
from pathlib import Path
from dataclasses import dataclass
from typing import Dict

# ------------------------------------------------------------
# Imports de terceros
# ------------------------------------------------------------
import numpy as np
import pandas as pd

# ------------------------------------------------------------
# Imports internos del proyecto
# ------------------------------------------------------------
from commons.utils import (
    read_xls,
    drop_empty_rows,
    create_base_df,
    normalize_types,
    row_hash,
    migration_timestamp,
    zscore,
    print_banner,
    read_config,
    SchemaValidationError,
)


# ------------------------------------------------------------
# Validación de entrada
# ------------------------------------------------------------
def validacion_in(df: pd.DataFrame, schema_in: dict) -> pd.DataFrame:
    """
    Valida que el archivo de entrada tenga exactamente las columnas
    esperadas en SCHEMA_IN, incluyendo el mismo orden.
    """

    if list(df.columns) != list(schema_in.keys()):
        raise SchemaValidationError(
            "Columnas de entrada no coinciden con SCHEMA_IN (incluyendo orden)"
        )

    return df.copy()


# ------------------------------------------------------------
# Validación de salida
# ------------------------------------------------------------
def validacion_out(df: pd.DataFrame, schema_out: dict) -> pd.DataFrame:
    """
    Valida que el DataFrame final tenga exactamente las columnas
    esperadas en SCHEMA_OUT, incluyendo el mismo orden.
    """

    if list(df.columns) != list(schema_out.keys()):
        raise SchemaValidationError(
            "Columnas de salida no coinciden con SCHEMA_OUT (incluyendo orden)"
        )

    return df.copy()


# ------------------------------------------------------------
# Escritura del archivo final
# ------------------------------------------------------------
def write_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    """
    Escribe el DataFrame final en formato XLSX.
    """

    df.to_excel(out_path, index=False, engine="openpyxl")


# ------------------------------------------------------------
# Configuración de esquemas
# ------------------------------------------------------------
@dataclass(frozen=True)
class Schemas:
    schema_in: Dict[str, str]
    schema_out: Dict[str, str]


# ------------------------------------------------------------
# Transformaciones principales
# ------------------------------------------------------------
def transformations(df: pd.DataFrame, schema_out: dict) -> pd.DataFrame:
    """
    Aplica las transformaciones principales del pipeline:

    1. Elimina filas completamente vacías.
    2. Crea el DataFrame base según SCHEMA_OUT.
    3. Normaliza tipos.
    4. Elimina filas sin datos espirométricos útiles.
    5. Genera UUID por fila.
    6. Agrega timestamp de migración.
    7. Calcula z-scores.
    8. Aplica reglas de limpieza de valores extremos.
    9. Devuelve las columnas en el orden exacto de SCHEMA_OUT.
    """

    # --------------------------------------------------------
    # 1) Eliminar filas completamente vacías del archivo fuente
    # --------------------------------------------------------
    df = drop_empty_rows(df)

    # --------------------------------------------------------
    # 2) Definir columnas derivadas
    #    Estas columnas no vienen del archivo fuente;
    #    se calculan dentro del proceso.
    # --------------------------------------------------------
    DERIVED_COLS = [
        "examen_uuid",
        "examen_migrado",
        "vef1_zscore",
        "fvc_zscore",
        "vef1_fvc_zscore",
    ]

    # --------------------------------------------------------
    # 3) Separar columnas finales y columnas base
    #    out_cols: todas las columnas esperadas en la salida.
    #    base_cols: columnas que vienen directamente del insumo.
    # --------------------------------------------------------
    out_cols = list(schema_out.keys())
    base_cols = [c for c in out_cols if c not in DERIVED_COLS]

    # --------------------------------------------------------
    # 4) Crear DataFrame base con las columnas esperadas
    # --------------------------------------------------------
    df_out = create_base_df(df, base_cols)

    # --------------------------------------------------------
    # 5) Normalizar tipos según SCHEMA_OUT
    #    Esto debe hacerse antes de evaluar ceros y nulos,
    #    para evitar problemas con valores numéricos como texto.
    # --------------------------------------------------------
    normalize_types(df_out, schema_out)

    # --------------------------------------------------------
    # 6) Eliminar filas sin datos espirométricos útiles
    #
    #    Regla:
    #    Se elimina una fila solamente si TODAS estas variables
    #    están nulas, vacías o en cero:
    #
    #      - fvc_pre
    #      - vef1_pre
    #      - vef1_fvc_pre
    #      - fvc_post
    #      - vef1_post
    #      - vef1_fvc_post
    #
    #    Si una sola de ellas tiene un valor válido,
    #    la fila se conserva.
    # --------------------------------------------------------
    spirometry_cols = [
        "fvc_pre",
        "vef1_pre",
        "vef1_fvc_pre",
        "fvc_post",
        "vef1_post",
        "vef1_fvc_post",
    ]

    # --------------------------------------------------------
    # 6.1) Validar que existan todas las columnas requeridas
    #      Si falta alguna, el proceso debe fallar.
    # --------------------------------------------------------
    missing_spirometry_cols = [
        c for c in spirometry_cols if c not in df_out.columns
    ]

    if missing_spirometry_cols:
        raise SchemaValidationError(
            "Faltan columnas espirométricas requeridas para filtrar filas vacías: "
            f"{missing_spirometry_cols}"
        )

    # --------------------------------------------------------
    # 6.2) Convertir strings vacíos o con espacios en NaN
    # --------------------------------------------------------
    df_out = df_out.replace(r"^\s*$", np.nan, regex=True)

    # --------------------------------------------------------
    # 6.3) Identificar filas donde todas las variables
    #      espirométricas relevantes están vacías, nulas o en cero.
    # --------------------------------------------------------
    all_empty_or_zero = (
        df_out[spirometry_cols]
        .fillna(0)
        .eq(0)
        .all(axis=1)
    )

    # --------------------------------------------------------
    # 6.4) Conservar únicamente las filas que sí tienen al menos
    #      un dato espirométrico útil.
    # --------------------------------------------------------
    df_out = df_out.loc[~all_empty_or_zero].copy()

    # --------------------------------------------------------
    # 7) Generar UUID del examen
    #    Se calcula después del filtro, de modo que solo las filas
    #    conservadas reciben identificador.
    # --------------------------------------------------------
    df_out["examen_uuid"] = df_out.apply(
        lambda row: row_hash(row, base_cols),
        axis=1,
    )

    # --------------------------------------------------------
    # 8) Agregar timestamp de migración
    # --------------------------------------------------------
    df_out["examen_migrado"] = migration_timestamp()

    # --------------------------------------------------------
    # 9) Calcular z-score de VEF1
    # --------------------------------------------------------
    if all(c in df_out.columns for c in ["vef1_pre", "vef1_pred", "vef1_sd"]):
        df_out["vef1_zscore"] = zscore(
            df_out["vef1_pre"],
            df_out["vef1_pred"],
            df_out["vef1_sd"],
        )
    else:
        df_out["vef1_zscore"] = np.nan

    # --------------------------------------------------------
    # 10) Calcular z-score de FVC
    # --------------------------------------------------------
    if all(c in df_out.columns for c in ["fvc_pre", "fvc_pred", "fvc_sd"]):
        df_out["fvc_zscore"] = zscore(
            df_out["fvc_pre"],
            df_out["fvc_pred"],
            df_out["fvc_sd"],
        )
    else:
        df_out["fvc_zscore"] = np.nan

    # --------------------------------------------------------
    # 11) Calcular z-score de relación VEF1/FVC
    # --------------------------------------------------------
    if all(
        c in df_out.columns
        for c in ["vef1_fvc_pre", "vef1_fvc_pred", "vef1_fvc_sd"]
    ):
        df_out["vef1_fvc_zscore"] = zscore(
            df_out["vef1_fvc_pre"],
            df_out["vef1_fvc_pred"],
            df_out["vef1_fvc_sd"],
        )
    else:
        df_out["vef1_fvc_zscore"] = np.nan

    # --------------------------------------------------------
    # 12) Limpieza de valores extremos:
    #     paquetes de tabaco por día
    # --------------------------------------------------------
    if "tabaco_paquetes_dia" in df_out.columns:
        df_out.loc[
            df_out["tabaco_paquetes_dia"] > 10,
            "tabaco_paquetes_dia",
        ] = np.nan

    # --------------------------------------------------------
    # 13) Limpieza de valores extremos:
    #     años-paquete
    # --------------------------------------------------------
    if "tabaco_anios_paquete" in df_out.columns:
        df_out.loc[
            df_out["tabaco_anios_paquete"] > 300,
            "tabaco_anios_paquete",
        ] = np.nan

    # --------------------------------------------------------
    # 14) Limpieza de valores extremos:
    #     índice de masa corporal
    # --------------------------------------------------------
    if "pte_imc" in df_out.columns:
        df_out.loc[df_out["pte_imc"] < 5, "pte_imc"] = np.nan
        df_out.loc[df_out["pte_imc"] > 80, "pte_imc"] = np.nan

    # --------------------------------------------------------
    # 15) Limpieza de valores extremos:
    #     envergadura
    # --------------------------------------------------------
    if "pte_envergadura" in df_out.columns:
        df_out.loc[
            df_out["pte_envergadura"] > 225,
            "pte_envergadura",
        ] = np.nan

    # --------------------------------------------------------
    # 16) Limpieza de valores extremos:
    #     años desde abandono del tabaco
    # --------------------------------------------------------
    if "tabaco_anios_dejado" in df_out.columns:
        df_out.loc[
            df_out["tabaco_anios_dejado"] > 90,
            "tabaco_anios_dejado",
        ] = np.nan

    # --------------------------------------------------------
    # 17) Devolver columnas en el orden exacto de SCHEMA_OUT
    # --------------------------------------------------------
    return df_out[out_cols].copy()


# ------------------------------------------------------------
# Función principal del script
# ------------------------------------------------------------
def main() -> int:
    """
    Ejecuta el pipeline completo:

    1. Lee argumentos de línea de comandos.
    2. Lee configuración y esquemas.
    3. Lee archivo XLS.
    4. Valida columnas de entrada.
    5. Renombra columnas a nombres canónicos.
    6. Aplica transformaciones.
    7. Valida columnas de salida.
    8. Escribe archivo XLSX.
    """

    # --------------------------------------------------------
    # 1) Mostrar banner del proceso
    # --------------------------------------------------------
    print_banner("espirometria")

    # --------------------------------------------------------
    # 2) Definir argumentos CLI
    # --------------------------------------------------------
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "xls_path",
        help="Ruta del archivo .XLS a procesar",
    )

    parser.add_argument(
        "--config",
        default=None,
        help="Ruta a config.yaml (default: junto al script)",
    )

    parser.add_argument(
        "--out",
        default=None,
        help="Ruta de salida .XLSX (default: *_out.xlsx)",
    )

    args = parser.parse_args()

    # --------------------------------------------------------
    # 3) Resolver ruta del script y de config.yaml
    # --------------------------------------------------------
    script_dir = Path(__file__).resolve().parent

    config_path = (
        Path(args.config).resolve()
        if args.config
        else script_dir / "config.yaml"
    )

    # --------------------------------------------------------
    # 4) Leer esquemas desde config.yaml
    # --------------------------------------------------------
    schema_in, schema_out = read_config(config_path)

    # --------------------------------------------------------
    # 5) Resolver ruta del archivo XLS de entrada
    # --------------------------------------------------------
    xls_path = Path(args.xls_path).resolve()

    # --------------------------------------------------------
    # 6) Leer archivo XLS
    # --------------------------------------------------------
    df_in = read_xls(xls_path)

    # --------------------------------------------------------
    # 7) Validación estricta de entrada
    #    Verifica columnas y orden contra SCHEMA_IN.
    # --------------------------------------------------------
    df_valid_in = validacion_in(df_in, schema_in)

    # --------------------------------------------------------
    # 8) Definir columnas derivadas
    #    Estas existen en SCHEMA_OUT, pero no vienen en el XLS.
    # --------------------------------------------------------
    DERIVED_COLS = [
        "examen_uuid",
        "examen_migrado",
        "vef1_zscore",
        "fvc_zscore",
        "vef1_fvc_zscore",
    ]

    # --------------------------------------------------------
    # 9) Obtener columnas esperadas en salida y columnas base
    # --------------------------------------------------------
    out_cols = list(schema_out.keys())
    base_out_cols = [c for c in out_cols if c not in DERIVED_COLS]

    # --------------------------------------------------------
    # 10) Validar compatibilidad entre columnas de entrada
    #     y columnas base esperadas en salida.
    # --------------------------------------------------------
    if df_valid_in.shape[1] != len(base_out_cols):
        raise SchemaValidationError(
            f"[RENAME] Nº columnas IN ({df_valid_in.shape[1]}) "
            f"!= SCHEMA_OUT_BASE ({len(base_out_cols)})"
        )

    # --------------------------------------------------------
    # 11) Renombrar columnas de entrada por posición
    #     a los nombres canónicos definidos en SCHEMA_OUT.
    # --------------------------------------------------------
    df_valid_in = df_valid_in.copy()
    df_valid_in.columns = base_out_cols

    # --------------------------------------------------------
    # 12) Aplicar transformaciones
    # --------------------------------------------------------
    df_transformed = transformations(df_valid_in, schema_out)

    # --------------------------------------------------------
    # 13) Validación estricta de salida
    #     Verifica columnas y orden contra SCHEMA_OUT.
    # --------------------------------------------------------
    df_valid_out = validacion_out(df_transformed, schema_out)

    # --------------------------------------------------------
    # 14) Definir ruta de salida
    # --------------------------------------------------------
    out_path = (
        Path(args.out).resolve()
        if args.out
        else xls_path.with_name(f"{xls_path.stem}_out.xlsx")
    )

    # --------------------------------------------------------
    # 15) Escribir archivo XLSX final
    # --------------------------------------------------------
    write_xlsx(df_valid_out, out_path)

    # --------------------------------------------------------
    # 16) Mensaje final de éxito
    # --------------------------------------------------------
    print(f"OK: generado {out_path}")

    return 0


# ------------------------------------------------------------
# Punto de entrada del script
# ------------------------------------------------------------
if __name__ == "__main__":
    raise SystemExit(main())