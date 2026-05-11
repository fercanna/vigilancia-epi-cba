"""
ingest.py — Ingestión semanal SNVS-SISA
Uso: python ingest.py ruta/al/archivo_sisa.xlsx
Después: git add data/datos.sqlite && git commit -m "Update SE XX/YYYY" && git push
"""

import sqlite3
import pandas as pd
import sys
import argparse
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).parent / "data" / "datos.sqlite"

COL_MAP = {
    "ANIO": "anio", "SEMANA": "semana",
    "NOMBRE_ORIGEN": "nombre_origen", "EVENTO": "evento",
    "ID_SNVS_GRP_EVENTO_AGRP": "id_grupo_evento", "NOMBRE": "nombre_grupo",
    "ID_SNVS_EVENTO_AGRP": "id_evento", "LOCALIDAD": "localidad",
    "DEPARTAMENTO": "departamento", "PROVINCIA": "provincia",
    "USER_REGISTRO": "usuario", "FECHA_REGISTRO1": "fecha_registro1",
    "ESTUDIADAS": "estudiadas", "POSITIVAS": "positivas",
}

CREATE_AGRUPADA = """
CREATE TABLE IF NOT EXISTS notif_agrupada (
    anio INTEGER NOT NULL, semana INTEGER NOT NULL,
    nombre_origen TEXT NOT NULL, evento TEXT NOT NULL,
    id_grupo_evento INTEGER, nombre_grupo TEXT, id_evento INTEGER,
    localidad TEXT, departamento TEXT, provincia TEXT,
    usuario TEXT, fecha_registro1 TEXT,
    estudiadas REAL DEFAULT 0, positivas REAL DEFAULT 0,
    fecha_ingest TEXT,
    PRIMARY KEY (anio, semana, nombre_origen, evento)
)"""

CREATE_LOG = """
CREATE TABLE IF NOT EXISTS ingest_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    archivo TEXT, filas_raw INTEGER,
    filas_nuevas INTEGER, filas_actualizadas INTEGER,
    fecha_ingest TEXT
)"""

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_ag_anio_sem ON notif_agrupada (anio, semana)",
    "CREATE INDEX IF NOT EXISTS idx_ag_evento   ON notif_agrupada (evento)",
    "CREATE INDEX IF NOT EXISTS idx_ag_origen   ON notif_agrupada (nombre_origen)",
]


def init_db(conn):
    conn.execute(CREATE_AGRUPADA)
    conn.execute(CREATE_LOG)
    for idx in INDEXES:
        conn.execute(idx)
    conn.commit()


def ingest(excel_path):
    path = Path(excel_path)
    if not path.exists():
        print(f"ERROR: no se encontro '{excel_path}'")
        sys.exit(1)

    ts = datetime.now()
    print(f"\n[{ts:%H:%M:%S}] Leyendo {path.name} ...")
    print("  (puede tardar 20-40 seg)")

    df_raw = pd.read_excel(path, sheet_name="LAB_P14", engine="openpyxl")
    n_raw = len(df_raw)
    print(f"  {n_raw:,} filas en LAB_P14")

    rename = {k: v for k, v in COL_MAP.items() if k in df_raw.columns}
    df = df_raw.rename(columns=rename).copy()
    df["positivas"] = pd.to_numeric(df["positivas"], errors="coerce").fillna(0)
    df["estudiadas"] = pd.to_numeric(df["estudiadas"], errors="coerce").fillna(0)
    if "fecha_registro1" in df.columns:
        df["fecha_registro1"] = df["fecha_registro1"].astype(str)

    agg = (
        df.groupby(["anio", "semana", "nombre_origen", "evento"], as_index=False)
        .agg(
            id_grupo_evento=("id_grupo_evento", "first"),
            nombre_grupo=("nombre_grupo", "first"),
            id_evento=("id_evento", "first"),
            localidad=("localidad", "first"),
            departamento=("departamento", "first"),
            provincia=("provincia", "first"),
            usuario=("usuario", "last"),
            fecha_registro1=("fecha_registro1", "max"),
            estudiadas=("estudiadas", "sum"),
            positivas=("positivas", "sum"),
        )
    )
    agg["fecha_ingest"] = ts.isoformat()
    print(f"  {len(agg):,} combinaciones anio/semana/origen/evento")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        init_db(conn)

        raw_keys = conn.execute(
            "SELECT anio||'|'||semana||'|'||nombre_origen||'|'||evento "
            "FROM notif_agrupada"
        ).fetchall()
        existing = {r[0] for r in raw_keys}

        agg["_key"] = (
            agg["anio"].astype(str) + "|"
            + agg["semana"].astype(str) + "|"
            + agg["nombre_origen"] + "|"
            + agg["evento"]
        )

        nuevas = agg[~agg["_key"].isin(existing)].drop(columns="_key")
        existentes = agg[agg["_key"].isin(existing)].drop(columns="_key")

        if len(nuevas) > 0:
            nuevas.to_sql("notif_agrupada", conn, if_exists="append", index=False)

        n_act = 0
        for _, row in existentes.iterrows():
            conn.execute(
                """UPDATE notif_agrupada
                   SET estudiadas=?, positivas=?, usuario=?,
                       fecha_registro1=?, fecha_ingest=?
                   WHERE anio=? AND semana=? AND nombre_origen=? AND evento=?""",
                (
                    row.estudiadas, row.positivas, row.usuario,
                    row.fecha_registro1, row.fecha_ingest,
                    row.anio, row.semana, row.nombre_origen, row.evento,
                ),
            )
            n_act += 1

        conn.execute(
            "INSERT INTO ingest_log "
            "(archivo, filas_raw, filas_nuevas, filas_actualizadas, fecha_ingest) "
            "VALUES (?,?,?,?,?)",
            (path.name, n_raw, len(nuevas), n_act, ts.isoformat()),
        )
        conn.commit()

        total = conn.execute("SELECT COUNT(*) FROM notif_agrupada").fetchone()[0]

    mb = DB_PATH.stat().st_size / 1024 / 1024
    print(f"  Nuevas: {len(nuevas):,} | Actualizadas: {n_act:,} | Total DB: {total:,}")
    print(f"  DB: {DB_PATH} ({mb:.1f} MB)")
    print(f"\n[{datetime.now():%H:%M:%S}] Listo.\n")
    print("Proximos pasos:")
    print("  git add data/datos.sqlite")
    print(f'  git commit -m "Update SISA {ts:%Y-SE%U}"')
    print("  git push\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingestion semanal SNVS-SISA > SQLite")
    parser.add_argument("excel", help="Ruta al archivo Excel de SISA")
    args = parser.parse_args()
    ingest(args.excel)
