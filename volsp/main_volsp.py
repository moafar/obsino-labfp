#!/usr/bin/env python3
from __future__ import annotations

# ------------------------------------------------------------
# Imports estándar
# ------------------------------------------------------------
import argparse
import hashlib
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Tuple, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ------------------------------------------------------------
# Imports de terceros
# ------------------------------------------------------------
import numpy as np
import pandas as pd
import yaml

# ------------------------------------------------------------
# Imports internos del proyecto
# ------------------------------------------------------------
from commons.utils import print_banner, read_config, _normalize_type, _prep_numeric_series, _coerce_series, validate_schema, SchemaValidationError, validacion_in, validacion_out, read_xls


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
def transformations(df: pd.DataFrame, schema_out: Dict[str, str]) -> pd.DataFrame:
    """
    Aplica las transformaciones principales del pipeline:

    1. Elimina filas completamente vacías.
    2. Define columnas derivadas.
    3. Separa columnas finales y columnas base.
    4. Crea el DataFrame base según SCHEMA_OUT.
    5. Normaliza tipos.
    6. Elimina filas sin datos útiles de volúmenes pulmonares.
    7. Genera UUID por fila.
    8. Agrega timestamp de migración.
    9. Calcula z-score de TLC.
    10. Calcula z-score de RV.
    11. Calcula z-score de RV/TLC.
    12. Aplica reglas de saneamiento sobre valores extremos.
    13. Devuelve las columnas en el orden exacto de SCHEMA_OUT.
    """

    # --------------------------------------------------------
    # 1) Eliminar filas completamente vacías del archivo fuente
    # --------------------------------------------------------
    df = df.dropna(how="all").copy()

    # --------------------------------------------------------
    # 2) Definir columnas derivadas
    #    Estas columnas no vienen del archivo fuente;
    #    se calculan dentro del proceso.
    # --------------------------------------------------------
    DERIVED_COLS = [
        "examen_uuid",
        "examen_migrado",
        "tlc_zscore",
        "rv_zscore",
        "rv_tlc_zscore",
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
    df_out = pd.DataFrame(index=df.index)
    for c in base_cols:
        df_out[c] = df[c] if c in df.columns else pd.NA

    # --------------------------------------------------------
    # 5) Normalizar tipos según SCHEMA_OUT
    #    Esto debe hacerse antes del filtrado por nulos,
    #    para evaluar correctamente las variables de medición.
    # --------------------------------------------------------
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

    # --------------------------------------------------------
    # 6) Eliminar filas sin datos útiles de volúmenes pulmonares
    #
    #    Regla:
    #    Se elimina una fila solamente si las tres variables base
    #    del examen están nulas o vacías:
    #
    #      - tlc_pre
    #      - rv_pre
    #      - rv_tlc_pre
    # --------------------------------------------------------
    if all(c in df_out.columns for c in ["tlc_pre", "rv_pre", "rv_tlc_pre"]):
        df_out = df_out.loc[
            ~(df_out["tlc_pre"].isna() & df_out["rv_pre"].isna() & df_out["rv_tlc_pre"].isna())
        ].copy()

    # --------------------------------------------------------
    # 7) Generar UUID del examen
    #    Se calcula después del filtro, de modo que solo las filas
    #    conservadas reciben identificador.
    # --------------------------------------------------------
    def row_hash(row: pd.Series) -> str:
        row_str = "|".join(str(row[c]) for c in base_cols)
        return hashlib.sha256(row_str.encode("utf-8")).hexdigest()

    df_out["examen_uuid"] = df_out.apply(row_hash, axis=1)

    # --------------------------------------------------------
    # 8) Agregar timestamp de migración
    # --------------------------------------------------------
    df_out["examen_migrado"] = datetime.now(timezone.utc).isoformat()

    def zscore(x: pd.Series, pred: pd.Series, sd: pd.Series) -> pd.Series:
        x = pd.to_numeric(x, errors="coerce")
        pred = pd.to_numeric(pred, errors="coerce")
        sd = pd.to_numeric(sd, errors="coerce").replace(0, np.nan)
        return (x - pred) / sd

    # --------------------------------------------------------
    # 9) Calcular z-score de TLC
    # --------------------------------------------------------
    if all(c in df_out.columns for c in ["tlc_pre", "tlc_pred", "tlc_sd"]):
        df_out["tlc_zscore"] = zscore(
            df_out["tlc_pre"], df_out["tlc_pred"], df_out["tlc_sd"]
        ).astype("Float64")
    else:
        df_out["tlc_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    # --------------------------------------------------------
    # 10) Calcular z-score de RV
    # --------------------------------------------------------
    if all(c in df_out.columns for c in ["rv_pre", "rv_pred", "rv_sd"]):
        df_out["rv_zscore"] = zscore(
            df_out["rv_pre"], df_out["rv_pred"], df_out["rv_sd"]
        ).astype("Float64")
    else:
        df_out["rv_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    # --------------------------------------------------------
    # 11) Calcular z-score de RV/TLC
    # --------------------------------------------------------
    if all(c in df_out.columns for c in ["rv_tlc_pre", "rv_tlc_pred", "rv_tlc_sd"]):
        df_out["rv_tlc_zscore"] = zscore(
            df_out["rv_tlc_pre"], df_out["rv_tlc_pred"], df_out["rv_tlc_sd"]
        ).astype("Float64")
    else:
        df_out["rv_tlc_zscore"] = pd.Series(pd.NA, index=df_out.index, dtype="Float64")

    # --------------------------------------------------------
    # 12) Aplicar reglas de saneamiento sobre valores extremos
    # --------------------------------------------------------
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

    # --------------------------------------------------------
    # 13) Devolver columnas en el orden exacto de SCHEMA_OUT
    # --------------------------------------------------------
    return df_out[out_cols].copy()


# ------------------------------------------------------------
# Escritura del archivo final
# ------------------------------------------------------------


def write_xlsx(df: pd.DataFrame, out_path: Path) -> None:
    """
    Escribe el DataFrame final en formato XLSX.
    """

    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(out_path, index=False, engine="openpyxl")


# ------------------------------------------------------------
# Ejecución principal
# ------------------------------------------------------------
def main() -> int:
    print_banner("volsp")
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

    # --------------------------------------------------------
    # 1) Validación estricta de entrada
    #    Incluye orden y nombres reales de entrada.
    # --------------------------------------------------------
    df_valid_in = validacion_in(df_in, schema_in)

    # --------------------------------------------------------
    # 2) Renombrado posicional a nombres canónicos base
    #    SCHEMA_OUT sin columnas derivadas.
    # --------------------------------------------------------
    DERIVED_COLS = ["examen_uuid", "examen_migrado", "tlc_zscore", "rv_zscore", "rv_tlc_zscore"]
    out_cols = list(schema_out.keys())
    base_out_cols = [c for c in out_cols if c not in DERIVED_COLS]

    if df_valid_in.shape[1] != len(base_out_cols):
        raise SchemaValidationError(
            f"[RENAME] Nº columnas IN ({df_valid_in.shape[1]}) != SCHEMA_OUT_BASE ({len(base_out_cols)})"
        )

    df_valid_in = df_valid_in.copy()
    df_valid_in.columns = base_out_cols

    # --------------------------------------------------------
    # 3) Transformaciones principales
    # --------------------------------------------------------
    df_transformed = transformations(df_valid_in, schema_out)

    # --------------------------------------------------------
    # 4) Validación estricta de salida
    #    Incluye orden exacto de SCHEMA_OUT.
    # --------------------------------------------------------
    df_valid_out = validacion_out(df_transformed, schema_out)

    # --------------------------------------------------------
    # 5) Escritura del archivo final
    # --------------------------------------------------------
    out_path = Path(args.out).resolve() if args.out else xls_path.with_name(f"{xls_path.stem}_out.xlsx")
    write_xlsx(df_valid_out, out_path)

    print(f"OK: generado {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())