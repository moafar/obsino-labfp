#!/usr/bin/env python3
"""
Process a DLCOVA .XLS file using schemas defined in config.yaml (project root),
validate input schema (strict order), rename columns positionally to SCHEMA_OUT base,
apply transformations (including derived cols), validate output schema (strict order),
and write an .XLSX file.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from typing import Any, Dict, Tuple, List

import numpy as np
import pandas as pd
import yaml
from commons.utils import print_banner, read_config, _normalize_type, _prep_numeric_series, _coerce_series, validate_schema, SchemaValidationError, validacion_in, validacion_out, read_xls


# -----------------------------
# Config
# -----------------------------


# -----------------------------
# Transformations
# -----------------------------
def transformations(df: pd.DataFrame, schema_out: Dict[str, str]) -> pd.DataFrame:
    """
    DF ya renombrado a nombres canónicos base.

    Sigue la lógica del script guía:
    - elimina filas completamente vacías
    - crea un DF base desde schema_out excluyendo derivadas
    - normaliza por tipos inferidos desde schema_out
    - agrega únicamente la lógica específica de DLCOVA:
        examen_uuid
        examen_migrado
        dlcocor_zscore
        va_zscore
    - devuelve columnas exactamente en el orden de SCHEMA_OUT
    """
    DERIVED_COLS = [
        "examen_uuid",
        "examen_migrado",
        "dlcocor_zscore",
        "va_zscore",
    ]

    out_cols = list(schema_out.keys())
    base_cols = [c for c in out_cols if c not in DERIVED_COLS]

    df = df.dropna(how="all").copy()

    # --- 1. Crear base ---
    df_out = pd.DataFrame(index=df.index)
    for c in base_cols:
        df_out[c] = df[c] if c in df.columns else pd.NA

    # --- 2. Normalización por tipo desde schema_out ---
    ts_cols = [c for c, t in schema_out.items() if t in ("date", "datetime") and c in df_out.columns]
    float_cols = [c for c, t in schema_out.items() if t == "float" and c in df_out.columns]
    bool_cols = [c for c, t in schema_out.items() if t == "bool" and c in df_out.columns]

    for c in ts_cols:
        df_out[c] = pd.to_datetime(
            df_out[c],
            format="%d/%m/%Y",
            errors="coerce",
            dayfirst=True,
        )

    for c in float_cols:
        df_out[c] = (
            df_out[c]
            .astype(str)
            .str.replace(",", ".", regex=False)
            .pipe(pd.to_numeric, errors="coerce")
            .astype("Float64")
        )

    truthy = {"1", "true", "t", "yes", "y", "si", "sí", "verdadero"}
    falsy = {"0", "false", "f", "no", "n", "falso"}

    for c in bool_cols:
        s = df_out[c].astype(str).str.strip().str.lower()
        df_out[c] = (
            s.map(lambda x: True if x in truthy else False if x in falsy else pd.NA)
            .astype("boolean")
        )

    # --- 3. Derivadas específicas DLCOVA ---
    def row_hash(row: pd.Series) -> str:
        row_str = "|".join(str(row[c]) for c in base_cols)
        return hashlib.sha256(row_str.encode("utf-8")).hexdigest()

    df_out["examen_uuid"] = df_out.apply(row_hash, axis=1)
    df_out["examen_migrado"] = datetime.now(timezone.utc).isoformat()

    def zscore(x: pd.Series, pred: pd.Series, sd: pd.Series) -> pd.Series:
        x = pd.to_numeric(x, errors="coerce")
        pred = pd.to_numeric(pred, errors="coerce")
        sd = pd.to_numeric(sd, errors="coerce").replace(0, np.nan)
        return (x - pred) / sd

    if all(c in df_out.columns for c in ["dlcocor_pre", "dlcocor_predicted", "dlcocor_sd"]):
        df_out["dlcocor_zscore"] = zscore(
            df_out["dlcocor_pre"],
            df_out["dlcocor_predicted"],
            df_out["dlcocor_sd"],
        ).astype("Float64")
    else:
        df_out["dlcocor_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    if all(c in df_out.columns for c in ["va_pre", "va_predicted", "va_sd"]):
        df_out["va_zscore"] = zscore(
            df_out["va_pre"],
            df_out["va_predicted"],
            df_out["va_sd"],
        ).astype("Float64")
    else:
        df_out["va_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    # --- 4. Orden final exacto ---
    return df_out[out_cols].copy()


# -----------------------------
# IO
# -----------------------------


def write_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(out_path, index=False, engine="openpyxl")


# -----------------------------
# Main
# -----------------------------
def main() -> int:
    print_banner("dlcova")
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

    # 1) Validación estricta IN (incluye orden y nombres reales de entrada)
    df_valid_in = validacion_in(df_in, schema_in)

    # 2) Renombrado posicional a nombres canónicos base (SCHEMA_OUT sin derivadas)
    DERIVED_COLS = ["examen_uuid", "examen_migrado", "dlcocor_zscore", "va_zscore"]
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