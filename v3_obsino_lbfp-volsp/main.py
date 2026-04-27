#!/usr/bin/env python3
"""
Process a Plethysmography / Pulmonary Volumes .XLS file using schemas defined in
config.yaml (project root), validate input schema (strict order), rename columns
positionally to SCHEMA_OUT base, apply transformations (including derived cols),
validate output schema (strict order), and write an .XLSX file.
"""

from __future__ import annotations

import argparse
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Tuple, List

import numpy as np
import pandas as pd
import yaml


# -----------------------------
# Config
# -----------------------------
@dataclass(frozen=True)
class Schemas:
    schema_in: Dict[str, str]
    schema_out: Dict[str, str]


def read_config(config_path: Path) -> Schemas:
    if not config_path.exists():
        raise FileNotFoundError(f"No existe config.yaml en: {config_path}")

    with config_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    if "SCHEMA_IN" not in cfg or "SCHEMA_OUT" not in cfg:
        raise KeyError("config.yaml debe contener las claves SCHEMA_IN y SCHEMA_OUT")

    if not isinstance(cfg["SCHEMA_IN"], dict) or not isinstance(cfg["SCHEMA_OUT"], dict):
        raise TypeError("SCHEMA_IN y SCHEMA_OUT deben ser diccionarios (columna: tipo)")

    return Schemas(
        schema_in=dict(cfg["SCHEMA_IN"]),
        schema_out=dict(cfg["SCHEMA_OUT"]),
    )


# -----------------------------
# Type handling
# -----------------------------
_ALLOWED_TYPES = {"str", "int", "float", "bool", "date", "datetime"}


def _normalize_type(t: str) -> str:
    t = (t or "").strip().lower()
    if t not in _ALLOWED_TYPES:
        raise ValueError(f"Tipo no soportado '{t}'. Permitidos: {sorted(_ALLOWED_TYPES)}")
    return t


def _prep_numeric_series(s: pd.Series) -> pd.Series:
    if s.dtype == "object" or str(s.dtype).startswith("string"):
        return s.astype(str).str.replace(",", ".", regex=False)
    return s


def _coerce_series(s: pd.Series, target_type: str) -> Tuple[pd.Series, List[str]]:
    target_type = _normalize_type(target_type)
    errors: List[str] = []

    if target_type == "str":
        return s.astype("string"), errors

    if target_type == "int":
        vals = _prep_numeric_series(s)
        coerced = pd.to_numeric(vals, errors="coerce")
        bad = coerced.isna() & s.notna()
        if bad.any():
            sample = s[bad].head(5).tolist()
            errors.append(f"int: valores no convertibles (muestra): {sample}")
        return coerced.round(0).astype("Int64"), errors

    if target_type == "float":
        vals = _prep_numeric_series(s)
        coerced = pd.to_numeric(vals, errors="coerce")
        bad = coerced.isna() & s.notna()
        if bad.any():
            sample = s[bad].head(5).tolist()
            errors.append(f"float: valores no convertibles (muestra): {sample}")
        return coerced.astype("Float64"), errors

    if target_type == "bool":
        def to_bool(v: Any) -> Any:
            if pd.isna(v):
                return pd.NA
            if isinstance(v, bool):
                return v
            if isinstance(v, (int, float)) and v in (0, 1):
                return bool(int(v))
            if isinstance(v, str):
                x = v.strip().lower()
                if x in {"true", "t", "1", "yes", "y", "si", "sí", "verdadero"}:
                    return True
                if x in {"false", "f", "0", "no", "n", "falso"}:
                    return False
            return "__BAD__"

        mapped = s.map(to_bool)
        bad = mapped.eq("__BAD__")
        if bad.any():
            sample = s[bad].head(5).tolist()
            errors.append(f"bool: valores no convertibles (muestra): {sample}")
        mapped = mapped.mask(bad, pd.NA).astype("boolean")
        return mapped, errors

    if target_type in {"date", "datetime"}:
        dt = pd.to_datetime(s, errors="coerce", dayfirst=True)
        bad = dt.isna() & s.notna()
        if bad.any():
            sample = s[bad].head(5).tolist()
            errors.append(f"{target_type}: valores no convertibles (muestra): {sample}")
        if target_type == "date":
            dt = dt.dt.date
            return pd.Series(dt, index=s.index, dtype="object"), errors
        return dt, errors

    raise AssertionError("Tipo no contemplado (bug)")


# -----------------------------
# Validation
# -----------------------------
class SchemaValidationError(Exception):
    pass


def validate_schema(
    df: pd.DataFrame,
    schema: Dict[str, str],
    stage: str,
    *,
    enforce_order: bool = False,
) -> pd.DataFrame:
    expected_cols = list(schema.keys())

    if enforce_order:
        if list(df.columns) != expected_cols:
            raise SchemaValidationError(
                f"[{stage}] Orden/nombres de columnas no coincide.\n"
                f"Esperado: {expected_cols}\n"
                f"Recibido: {list(df.columns)}"
            )
        out = df.copy()
    else:
        missing = [c for c in expected_cols if c not in df.columns]
        if missing:
            raise SchemaValidationError(f"[{stage}] Faltan columnas: {missing}")
        out = df.loc[:, expected_cols].copy()

    all_errors: List[str] = []
    for col, t in schema.items():
        coerced, errs = _coerce_series(out[col], t)
        out[col] = coerced
        if errs:
            all_errors.extend([f"[{stage}] Columna '{col}': {e}" for e in errs])

    if all_errors:
        raise SchemaValidationError("\n".join(all_errors))

    return out


def validacion_in(df_in: pd.DataFrame, schema_in: Dict[str, str]) -> pd.DataFrame:
    return validate_schema(df_in, schema_in, stage="IN", enforce_order=True)


def validacion_out(df_out: pd.DataFrame, schema_out: Dict[str, str]) -> pd.DataFrame:
    return validate_schema(df_out, schema_out, stage="OUT", enforce_order=True)


# -----------------------------
# Transformations
# -----------------------------
def transformations(df: pd.DataFrame, schema_out: Dict[str, str]) -> pd.DataFrame:
    DERIVED_COLS = [
        "examen_uuid",
        "examen_migrado",
        "tlc_zscore",
        "rv_zscore",
        "rv_tlc_zscore",
    ]

    out_cols = list(schema_out.keys())
    base_cols = [c for c in out_cols if c not in DERIVED_COLS]

    df = df.dropna(how="all").copy()

    df_out = pd.DataFrame(index=df.index)
    for c in base_cols:
        df_out[c] = df[c] if c in df.columns else pd.NA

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

    if all(c in df_out.columns for c in ["tlc_pre", "tlc_pred", "tlc_sd"]):
        df_out["tlc_zscore"] = zscore(
            df_out["tlc_pre"], df_out["tlc_pred"], df_out["tlc_sd"]
        ).astype("Float64")
    else:
        df_out["tlc_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    if all(c in df_out.columns for c in ["rv_pre", "rv_pred", "rv_sd"]):
        df_out["rv_zscore"] = zscore(
            df_out["rv_pre"], df_out["rv_pred"], df_out["rv_sd"]
        ).astype("Float64")
    else:
        df_out["rv_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    if all(c in df_out.columns for c in ["rv_tlc_pre", "rv_tlc_pred", "rv_tlc_sd"]):
        df_out["rv_tlc_zscore"] = zscore(
            df_out["rv_tlc_pre"], df_out["rv_tlc_pred"], df_out["rv_tlc_sd"]
        ).astype("Float64")
    else:
        df_out["rv_tlc_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    if "tabaco_paquetes_dia" in df_out.columns:
        df_out.loc[df_out["tabaco_paquetes_dia"] > 10, "tabaco_paquetes_dia"] = np.nan

    if "tabaco_anios_paquete" in df_out.columns:
        df_out.loc[df_out["tabaco_anios_paquete"] > 300, "tabaco_anios_paquete"] = np.nan

    if "pte_imc" in df_out.columns:
        df_out.loc[df_out["pte_imc"] < 5, "pte_imc"] = np.nan
        df_out.loc[df_out["pte_imc"] > 80, "pte_imc"] = np.nan

    if "pte_envergadura" in df_out.columns:
        df_out.loc[df_out["pte_envergadura"] > 80, "pte_envergadura"] = np.nan

    if "tabaco_anios_dejado" in df_out.columns:
        df_out.loc[df_out["tabaco_anios_dejado"] > 90, "tabaco_anios_dejado"] = np.nan

    return df_out[out_cols].copy()


# -----------------------------
# IO
# -----------------------------
def read_xls(xls_path: Path) -> pd.DataFrame:
    if xls_path.suffix.lower() != ".xls":
        raise ValueError("El archivo de entrada debe llamarse .XLS (aunque internamente pueda ser xlsx).")

    if not xls_path.exists():
        raise FileNotFoundError(f"No existe el archivo: {xls_path}")

    with xls_path.open("rb") as f:
        sig = f.read(8)

    if sig[:2] == b"PK":
        return pd.read_excel(xls_path, engine="openpyxl")

    if sig == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
        return pd.read_excel(xls_path, engine="xlrd")

    raise ValueError("Formato Excel no reconocido por firma (no es OLE2 .xls ni ZIP .xlsx).")


def write_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(out_path, index=False, engine="openpyxl")


# -----------------------------
# Main
# -----------------------------
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("xls_path", help="Ruta del archivo .XLS a procesar")
    parser.add_argument("--config", default=None, help="Ruta a config.yaml (default: junto al script)")
    parser.add_argument("--out", default=None, help="Ruta de salida .XLSX (default: *_out.xlsx)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    config_path = Path(args.config).resolve() if args.config else (script_dir / "config.yaml")
    schemas = read_config(config_path)

    xls_path = Path(args.xls_path).resolve()
    df_in = read_xls(xls_path)

    df_valid_in = validacion_in(df_in, schemas.schema_in)

    DERIVED_COLS = ["examen_uuid", "examen_migrado", "tlc_zscore", "rv_zscore", "rv_tlc_zscore"]
    out_cols = list(schemas.schema_out.keys())
    base_out_cols = [c for c in out_cols if c not in DERIVED_COLS]

    if df_valid_in.shape[1] != len(base_out_cols):
        raise SchemaValidationError(
            f"[RENAME] Nº columnas IN ({df_valid_in.shape[1]}) != SCHEMA_OUT_BASE ({len(base_out_cols)})"
        )

    df_valid_in = df_valid_in.copy()
    df_valid_in.columns = base_out_cols

    df_transformed = transformations(df_valid_in, schemas.schema_out)
    df_valid_out = validacion_out(df_transformed, schemas.schema_out)

    out_path = Path(args.out).resolve() if args.out else xls_path.with_name(f"{xls_path.stem}_out.xlsx")
    write_xlsx(df_valid_out, out_path)

    print(f"OK: generado {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())