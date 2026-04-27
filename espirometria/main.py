#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd
from dataclasses import dataclass
from typing import Dict
import numpy as np

from commons.utils import (
    read_xls, drop_empty_rows, create_base_df, normalize_types, row_hash, migration_timestamp, zscore,
    print_banner, read_config, SchemaValidationError
)

# Funciones de validación y escritura (pueden estar en commons, pero se importan aquí)
def validacion_in(df: pd.DataFrame, schema_in: dict) -> pd.DataFrame:
    # Validación estricta de columnas y orden
    if list(df.columns) != list(schema_in.keys()):
        raise SchemaValidationError("Columnas de entrada no coinciden con SCHEMA_IN (incluyendo orden)")
    return df.copy()

def validacion_out(df: pd.DataFrame, schema_out: dict) -> pd.DataFrame:
    # Validación estricta de columnas y orden
    if list(df.columns) != list(schema_out.keys()):
        raise SchemaValidationError("Columnas de salida no coinciden con SCHEMA_OUT (incluyendo orden)")
    return df.copy()

def write_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    df.to_excel(out_path, index=False, engine="openpyxl")

from commons.utils import read_xls

# -----------------------------
# Config
# -----------------------------
@dataclass(frozen=True)
class Schemas:
    schema_in: Dict[str, str]
    schema_out: Dict[str, str]





# -----------------------------
# Transformations
# -----------------------------
from commons.utils import drop_empty_rows, create_base_df, normalize_types, row_hash, migration_timestamp, zscore
import numpy as np
def transformations(df: pd.DataFrame, schema_out: dict) -> pd.DataFrame:
    df = drop_empty_rows(df)
    DERIVED_COLS = [
        "examen_uuid",
        "examen_migrado",
        "vef1_zscore",
        "fvc_zscore",
        "vef1_fvc_zscore",
    ]
    out_cols = list(schema_out.keys())
    base_cols = [c for c in out_cols if c not in DERIVED_COLS]
    df_out = create_base_df(df, base_cols)
    normalize_types(df_out, schema_out)
    df_out["examen_uuid"] = df_out.apply(lambda row: row_hash(row, base_cols), axis=1)
    df_out["examen_migrado"] = migration_timestamp()
    if all(c in df_out.columns for c in ["vef1_pre", "vef1_pred", "vef1_sd"]):
        df_out["vef1_zscore"] = zscore(df_out["vef1_pre"], df_out["vef1_pred"], df_out["vef1_sd"])
    else:
        df_out["vef1_zscore"] = np.nan
    if all(c in df_out.columns for c in ["fvc_pre", "fvc_pred", "fvc_sd"]):
        df_out["fvc_zscore"] = zscore(df_out["fvc_pre"], df_out["fvc_pred"], df_out["fvc_sd"])
    else:
        df_out["fvc_zscore"] = np.nan
    if all(c in df_out.columns for c in ["vef1_fvc_pre", "vef1_fvc_pred", "vef1_fvc_sd"]):
        df_out["vef1_fvc_zscore"] = zscore(df_out["vef1_fvc_pre"], df_out["vef1_fvc_pred"], df_out["vef1_fvc_sd"])
    else:
        df_out["vef1_fvc_zscore"] = np.nan
    if "tabaco_paquetes_dia" in df_out.columns:
        df_out.loc[df_out["tabaco_paquetes_dia"] > 10, "tabaco_paquetes_dia"] = np.nan
    if "tabaco_anios_paquete" in df_out.columns:
        df_out.loc[df_out["tabaco_anios_paquete"] > 300, "tabaco_anios_paquete"] = np.nan
    if "pte_imc" in df_out.columns:
        df_out.loc[df_out["pte_imc"] < 5, "pte_imc"] = np.nan
        df_out.loc[df_out["pte_imc"] > 80, "pte_imc"] = np.nan
    if "pte_envergadura" in df_out.columns:
        df_out.loc[df_out["pte_envergadura"] > 225, "pte_envergadura"] = np.nan
    if "tabaco_anios_dejado" in df_out.columns:
        df_out.loc[df_out["tabaco_anios_dejado"] > 90, "tabaco_anios_dejado"] = np.nan
    return df_out[out_cols].copy()
def main() -> int:
    print_banner("espirometria")
    parser = argparse.ArgumentParser()
    parser.add_argument("xls_path", help="Ruta del archivo .XLS a procesar")
    parser.add_argument("--config", default=None, help="Ruta a config.yaml (default: junto al script)")
    parser.add_argument("--out", default=None, help="Ruta de salida .XLSX (default: *_out.xlsx)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    config_path = Path(args.config).resolve() if args.config else (script_dir / "config.yaml")
    schema_in, schema_out = read_config(config_path)

    xls_path = Path(args.xls_path).resolve()
    df_in = read_xls(xls_path)

    # 1) Validación estricta IN (incluye orden)
    df_valid_in = validacion_in(df_in, schema_in)

    # 2) Renombrado posicional a nombres canónicos (SCHEMA_OUT)
    DERIVED_COLS = ["examen_uuid", "examen_migrado", "vef1_zscore", "fvc_zscore", "vef1_fvc_zscore"]
    out_cols = list(schema_out.keys())
    base_out_cols = [c for c in out_cols if c not in DERIVED_COLS]

    if df_valid_in.shape[1] != len(base_out_cols):
        raise SchemaValidationError(
            f"[RENAME] Nº columnas IN ({df_valid_in.shape[1]}) != SCHEMA_OUT_BASE ({len(base_out_cols)})"
        )

    df_valid_in = df_valid_in.copy()
    df_valid_in.columns = base_out_cols

    # 3) Transformaciones
    df_transformed = transformations(df_valid_in, schema_out)

    # 4) Validación estricta OUT (incluye orden)
    df_valid_out = validacion_out(df_transformed, schema_out)

    # 5) Escritura XLSX
    out_path = Path(args.out).resolve() if args.out else xls_path.with_name(f"{xls_path.stem}_out.xlsx")
    write_xlsx(df_valid_out, out_path)

    print(f"OK: generado {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())