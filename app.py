"""
app.py — Dashboard de Vigilancia Epidemiológica · Córdoba
Fase 1: Banco de Sangre (notificación agrupada)
"""

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ─── Configuración ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Vigilancia Epidemiológica · Córdoba",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = Path(__file__).parent / "data" / "datos.sqlite"

# Grupos de eventos disponibles.
# Para agregar un nuevo grupo en Fase 2, solo agregar una entrada aquí.
GRUPOS = {
    "banco_sangre": {
        "nombre": "Banco de Sangre",
        "icono": "🩸",
        "filtro_sql": "(BS)",      # se busca con LIKE '%filtro_sql%'
        "marcadores_orden": [
            "Brucelosis (BS)",
            "Chagas por 2 técnicas (BS)",
            "Hepatitis B por HBsAg (BS)",
            "Hepatitis B por a-HBcore (BS)",
            "Hepatitis C (BS)",
            "HTLV I + II (BS)",
            "Sífilis por pruebas de tamizaje - Hombres (BS)",
            "Sífilis por pruebas de tamizaje - Mujeres (BS)",
            "VIH - Hombres (BS)",
            "VIH - Mujeres (BS)",
        ],
        "color_primario": "#1F4E79",
        "alertas_umbral_semanas": 3,   # alerta si no notificó en N semanas
    },
    # Fase 2 — descomentar cuando el grupo esté en la DB:
    # "respiratorias": {
    #     "nombre": "Infecciones Respiratorias",
    #     "icono": "🫁",
    #     "filtro_sql": "Influenza",
    #     ...
    # },
}

# Roles y grupos a los que tienen acceso
ROLE_ACCESO = {
    "admin":      list(GRUPOS.keys()),
    "direccion":  list(GRUPOS.keys()),
    "referente":  None,   # se calcula dinámicamente según users.*.grupos
}

# Nombres cortos para labels en gráficos
LAB_CORTOS = {
    "FUNDACION BANCO CENTRAL DE SANGRE":                                          "Fcndac. Banco Central",
    "HOSPITAL PRIVADO UNIVERSITARIO DE CORDOBA":                                  "Hosp. Privado Univ.",
    "INSTITUTO DE HEMATOLOGIA Y HEMOTERAPIA DE LA UNIVERSIDAD NACIONAL DE CORDOBA": "Inst. Hemat. UNC",
    "LABORATORIO CENTRAL DE LA PROVINCIA DE CORDOBA":                             "Lab. Central Pcia.",
    "SANATORIO ALLENDE":                                                          "San. Allende",
    "DIRECCION DE ESPECIALIDADES MEDICAS ZONA CENTRO":                            "Dir. Espec. Médicas",
}

MARCADOR_CORTO = {
    "Brucelosis (BS)":                                         "Brucelosis",
    "Chagas por 2 técnicas (BS)":                             "Chagas",
    "Hepatitis B por HBsAg (BS)":                             "HBsAg",
    "Hepatitis B por a-HBcore (BS)":                          "a-HBcore",
    "Hepatitis C (BS)":                                        "Hep. C",
    "HTLV I + II (BS)":                                        "HTLV",
    "Sífilis por pruebas de tamizaje - Hombres (BS)":          "Síf. Tamiz. H",
    "Sífilis por pruebas de tamizaje - Mujeres (BS)":          "Síf. Tamiz. M",
    "Sífilis por pruebas confirmatorias - Hombres (BS)":       "Síf. Confirm. H",
    "Sífilis por pruebas confirmatorias - Mujeres (BS)":       "Síf. Confirm. M",
    "VIH - Hombres (BS)":                                      "VIH H",
    "VIH - Mujeres (BS)":                                      "VIH M",
}


# ─── Autenticación ────────────────────────────────────────────────────────────
def _login_form() -> None:
    """Renderiza el formulario de login centrado."""
    _, col, _ = st.columns([1, 1.4, 1])
    with col:
        st.markdown("<br><br>", unsafe_allow_html=True)
        st.markdown(
            """
            <div style='text-align:center; margin-bottom:24px;'>
                <span style='font-size:48px;'>🔬</span>
                <h2 style='margin:8px 0 4px;'>Vigilancia Epidemiológica</h2>
                <p style='color:#666; margin:0;'>Provincia de Córdoba · SNVS-SISA</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.form("login"):
            usuario = st.text_input("Usuario", placeholder="usuario")
            clave   = st.text_input("Contraseña", type="password", placeholder="••••••••")
            ok      = st.form_submit_button("Ingresar", use_container_width=True, type="primary")

        if ok:
            users = st.secrets.get("users", {})
            if usuario in users and users[usuario]["password"] == clave:
                st.session_state.auth       = True
                st.session_state.username   = usuario
                st.session_state.role       = users[usuario]["role"]
                st.session_state.display    = users[usuario]["display_name"]
                # grupos permitidos para referentes
                st.session_state.ref_grupos = list(users[usuario].get("grupos", []))
                st.rerun()
            else:
                st.error("Usuario o contraseña incorrectos.", icon="🔒")


def autenticar() -> bool:
    if st.session_state.get("auth"):
        return True
    _login_form()
    return False


def grupos_permitidos() -> list[str]:
    role = st.session_state.role
    if role in ("admin", "direccion"):
        return list(GRUPOS.keys())
    return [g for g in st.session_state.ref_grupos if g in GRUPOS]


# ─── Datos ────────────────────────────────────────────────────────────────────
@st.cache_data(ttl=300, show_spinner=False)
def _query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def get_anios() -> list[int]:
    df = _query("SELECT DISTINCT anio FROM notif_agrupada ORDER BY anio DESC")
    return df["anio"].tolist()


def get_semanas(anio: int) -> tuple[int, int]:
    df = _query("SELECT MIN(semana), MAX(semana) FROM notif_agrupada WHERE anio=?", (anio,))
    return int(df.iloc[0, 0] or 1), int(df.iloc[0, 1] or 52)


def cargar_datos(grupo_key: str, anio: int, sem_min: int, sem_max: int) -> pd.DataFrame:
    filtro = GRUPOS[grupo_key]["filtro_sql"]
    return _query(
        """SELECT anio, semana, nombre_origen, evento,
                  SUM(estudiadas) AS estudiadas,
                  SUM(positivas)  AS positivas
           FROM   notif_agrupada
           WHERE  evento LIKE ?
             AND  anio   = ?
             AND  semana BETWEEN ? AND ?
           GROUP  BY semana, nombre_origen, evento
           ORDER  BY semana, nombre_origen, evento""",
        (f"%{filtro}%", anio, sem_min, sem_max),
    )


def ultima_actualizacion() -> str:
    df = _query("SELECT MAX(fecha_ingest) FROM ingest_log")
    v = df.iloc[0, 0]
    return v[:10] if v else "–"


# ─── Componentes UI ───────────────────────────────────────────────────────────
def _kpi(label: str, valor: str, color: str = "#1F4E79", nota: str = "") -> None:
    nota_html = f"<p style='margin:2px 0 0;font-size:11px;color:#888;'>{nota}</p>" if nota else ""
    st.markdown(
        f"""
        <div style='background:{color}12; border-left:4px solid {color};
                    padding:14px 18px; border-radius:8px; min-height:80px;'>
            <p style='margin:0;font-size:11px;color:#666;text-transform:uppercase;
                      letter-spacing:.8px;'>{label}</p>
            <p style='margin:4px 0 0;font-size:26px;font-weight:700;color:{color};
                      line-height:1.1;'>{valor}</p>
            {nota_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def seccion_kpis(df: pd.DataFrame, sem_max_db: int) -> None:
    est  = int(df["estudiadas"].sum())
    pos  = int(df["positivas"].sum())
    pct  = pos / est * 100 if est > 0 else 0
    labs = df["nombre_origen"].nunique()
    c1, c2, c3, c4 = st.columns(4)
    with c1: _kpi("Muestras estudiadas", f"{est:,}", "#1F4E79")
    with c2: _kpi("Positivos",           f"{pos:,}", "#C00000")
    with c3: _kpi("% Positividad",       f"{pct:.2f}%", "#375623")
    with c4: _kpi("Labs notificando",    str(labs), "#833C00",
                  nota=f"Última SE en DB: {sem_max_db}")


def seccion_alertas(df: pd.DataFrame, sem_max: int, umbral: int) -> None:
    if df.empty:
        return
    ult_sem = df.groupby("nombre_origen")["semana"].max()
    alertas = [(lab, int(sem)) for lab, sem in ult_sem.items()
               if sem_max - sem >= umbral]
    if alertas:
        for lab, sem in sorted(alertas, key=lambda x: x[1]):
            lab_c = LAB_CORTOS.get(lab, lab)
            st.warning(
                f"⚠ **{lab_c}** — sin notificación desde SE {sem} "
                f"({sem_max - sem} semanas)",
                icon=None,
            )


def tabla_resumen(df: pd.DataFrame, grupo_key: str) -> None:
    if df.empty:
        st.info("Sin datos para el período y filtros seleccionados.")
        return

    orden = GRUPOS[grupo_key]["marcadores_orden"]
    labs  = sorted(df["nombre_origen"].unique())

    p_est = df.pivot_table("estudiadas", "evento", "nombre_origen", aggfunc="sum", fill_value=0)
    p_pos = df.pivot_table("positivas",  "evento", "nombre_origen", aggfunc="sum", fill_value=0)

    rows = []
    for marcador in [m for m in orden if m in p_est.index]:
        row = {"Marcador": MARCADOR_CORTO.get(marcador, marcador)}
        t_est = t_pos = 0
        for lab in labs:
            est = p_est.get(lab, pd.Series(dtype=float)).get(marcador, 0)
            pos = p_pos.get(lab, pd.Series(dtype=float)).get(marcador, 0)
            t_est += est; t_pos += pos
            pct = pos / est * 100 if est > 0 else 0
            lab_c = LAB_CORTOS.get(lab, lab[:22])
            row[lab_c] = f"{int(pos):,} / {int(est):,}  ({pct:.1f}%)"
        pct_t = t_pos / t_est * 100 if t_est > 0 else 0
        row["▶ TOTAL"] = f"{int(t_pos):,} / {int(t_est):,}  ({pct_t:.1f}%)"
        rows.append(row)

    display = pd.DataFrame(rows).set_index("Marcador")
    # Mover TOTAL al final
    cols = [c for c in display.columns if c != "▶ TOTAL"] + ["▶ TOTAL"]
    st.dataframe(display[cols], use_container_width=True, height=400)
    st.caption("Formato: positivos / estudiados  (% positividad)")


def grafico_temporal(df: pd.DataFrame) -> None:
    if df.empty:
        return

    df_g = (
        df.groupby(["semana", "evento"])[["positivas", "estudiadas"]]
        .sum()
        .reset_index()
    )
    df_g["marcador"] = df_g["evento"].map(MARCADOR_CORTO).fillna(df_g["evento"])
    df_g["pct"]      = (df_g["positivas"] / df_g["estudiadas"] * 100).round(2)

    tab_pos, tab_pct = st.tabs(["Positivos por semana", "% Positividad por semana"])

    with tab_pos:
        fig = px.line(
            df_g, x="semana", y="positivas", color="marcador",
            markers=True, template="plotly_white",
            labels={"semana": "Semana epidemiológica", "positivas": "Positivos", "marcador": "Marcador"},
        )
        fig.update_layout(height=420, legend=dict(orientation="h", yanchor="bottom",
                          y=1.02, xanchor="left", x=0), margin=dict(l=0,r=0,t=32,b=0))
        st.plotly_chart(fig, use_container_width=True)

    with tab_pct:
        fig2 = px.line(
            df_g, x="semana", y="pct", color="marcador",
            markers=True, template="plotly_white",
            labels={"semana": "Semana epidemiológica", "pct": "% Positividad", "marcador": "Marcador"},
        )
        fig2.update_layout(height=420, legend=dict(orientation="h", yanchor="bottom",
                           y=1.02, xanchor="left", x=0), margin=dict(l=0,r=0,t=32,b=0))
        st.plotly_chart(fig2, use_container_width=True)


def grafico_labs(df: pd.DataFrame) -> None:
    if df.empty:
        return
    df_l = df.groupby("nombre_origen")[["estudiadas", "positivas"]].sum().reset_index()
    df_l["pct"]  = (df_l["positivas"] / df_l["estudiadas"] * 100).round(2)
    df_l["lab"]  = df_l["nombre_origen"].map(LAB_CORTOS).fillna(df_l["nombre_origen"])

    fig = go.Figure()
    fig.add_bar(name="Estudiadas", x=df_l["lab"], y=df_l["estudiadas"],
                marker_color="#BDD7EE")
    fig.add_bar(name="Positivos",  x=df_l["lab"], y=df_l["positivas"],
                marker_color="#C00000")
    fig.update_layout(
        barmode="overlay", template="plotly_white", height=400,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        margin=dict(l=0, r=0, t=32, b=0),
        xaxis_title="", yaxis_title="Muestras",
    )
    st.plotly_chart(fig, use_container_width=True)


# ─── App principal ────────────────────────────────────────────────────────────
def main() -> None:
    # Inyectar estilo mínimo
    st.markdown(
        """<style>
        [data-testid="stSidebar"] { background: #F0F4F8; }
        .block-container { padding-top: 1.5rem; }
        div[data-testid="metric-container"] { background: transparent; }
        </style>""",
        unsafe_allow_html=True,
    )

    if not autenticar():
        st.stop()

    role    = st.session_state.role
    display = st.session_state.display
    grupos  = grupos_permitidos()

    if not grupos:
        st.error("Tu usuario no tiene grupos de eventos asignados. Contactá al administrador.")
        st.stop()

    # ── Sidebar ──────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown(f"### 🔬 Vigilancia Epi")
        st.markdown(f"**{display}** · `{role}`")
        st.divider()

        # Selector de grupo
        grupo_options = {k: f"{GRUPOS[k]['icono']} {GRUPOS[k]['nombre']}" for k in grupos}
        grupo_sel = st.selectbox(
            "Grupo de eventos",
            options=list(grupo_options.keys()),
            format_func=lambda k: grupo_options[k],
        )

        # Año
        anios = get_anios()
        anio_sel = st.selectbox("Año", options=anios)

        # Semanas del año seleccionado
        sem_min_db, sem_max_db = get_semanas(anio_sel)
        sem_rango = st.slider(
            "Semanas epidemiológicas",
            min_value=1, max_value=52,
            value=(sem_min_db, sem_max_db),
        )

        st.divider()

        # Filtro por laboratorio (opcional)
        with st.expander("Filtrar por laboratorio"):
            df_labs_opt = _query(
                "SELECT DISTINCT nombre_origen FROM notif_agrupada "
                "WHERE evento LIKE ? AND anio=? ORDER BY nombre_origen",
                (f"%{GRUPOS[grupo_sel]['filtro_sql']}%", anio_sel),
            )
            labs_disponibles = df_labs_opt["nombre_origen"].tolist()
            labs_sel = st.multiselect(
                "Laboratorios", labs_disponibles, default=labs_disponibles,
                format_func=lambda x: LAB_CORTOS.get(x, x),
            )

        st.divider()
        st.caption(f"DB actualizada: {ultima_actualizacion()}")

        if role == "admin":
            if st.button("🔄 Limpiar caché", use_container_width=True):
                st.cache_data.clear()
                st.success("Caché limpiado.")

        if st.button("Cerrar sesión", use_container_width=True):
            for k in ["auth", "username", "role", "display", "ref_grupos"]:
                st.session_state.pop(k, None)
            st.rerun()

    # ── Cuerpo principal ──────────────────────────────────────────────────────
    ginfo = GRUPOS[grupo_sel]
    st.markdown(
        f"## {ginfo['icono']} {ginfo['nombre']}",
    )
    st.caption(
        f"Año {anio_sel} · SE {sem_rango[0]}–{sem_rango[1]} · "
        f"Córdoba · Fuente: SNVS-SISA (notificación agrupada)"
    )

    # Cargar datos
    df = cargar_datos(grupo_sel, anio_sel, sem_rango[0], sem_rango[1])

    # Aplicar filtro de laboratorio
    if labs_sel:
        df = df[df["nombre_origen"].isin(labs_sel)]

    # KPIs
    seccion_kpis(df, sem_max_db)
    st.markdown("")

    # Alertas
    seccion_alertas(df, sem_max_db, ginfo["alertas_umbral_semanas"])

    st.divider()

    # Vistas en tabs
    tab1, tab2, tab3 = st.tabs(
        ["📋 Resumen por marcador y laboratorio",
         "📈 Evolución temporal",
         "🏥 Comparativo por laboratorio"]
    )

    with tab1:
        tabla_resumen(df, grupo_sel)

    with tab2:
        grafico_temporal(df)

    with tab3:
        grafico_labs(df)


if __name__ == "__main__":
    main()
