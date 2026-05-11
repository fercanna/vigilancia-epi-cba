# Dashboard de Vigilancia Epidemiológica · Córdoba
Fase 1 — Banco de Sangre (notificación agrupada SNVS-SISA)

---

## Estructura del proyecto

```
vigilancia-epi-cba/
├── app.py                    # Dashboard Streamlit
├── ingest.py                 # Script de ingestión semanal
├── requirements.txt          # Dependencias Python
├── .gitignore
├── .streamlit/
│   ├── config.toml           # Tema visual
│   └── secrets.toml          # Contraseñas (NO se sube a GitHub)
└── data/
    └── datos.sqlite          # Base de datos acumulativa (SÍ se sube)
```

---

## Primera vez: publicar en GitHub + Streamlit Cloud

### 1. Crear el repositorio en GitHub

```bash
cd vigilancia-epi-cba
git init
git add .
git commit -m "Fase 1: Dashboard Banco de Sangre"
git branch -M main
git remote add origin https://github.com/fercanna/vigilancia-epi-cba.git
git push -u origin main
```

> Crear el repositorio vacío en https://github.com/new antes de hacer el push.

### 2. Desplegar en Streamlit Community Cloud

1. Ir a https://share.streamlit.io
2. **New app** → conectar con GitHub → elegir `fercanna/vigilancia-epi-cba`
3. Branch: `main` | Main file: `app.py`
4. **Advanced settings → Secrets** → pegar el contenido de `.streamlit/secrets.toml`
5. Deploy → en ~2 minutos la URL queda activa

---

## Flujo semanal (cada vez que llega el Excel de SISA)

```bash
# 1. Ingestar el nuevo Excel
python ingest.py "ruta/al/Notificación_agrupada_BS_2025-2026.xlsx"

# 2. Publicar la actualización
git add data/datos.sqlite
git commit -m "Update SISA SE-XX/2025"
git push
```
Streamlit Cloud detecta el push y redespliega en ~1 minuto.

---

## Contraseñas y usuarios

Las contraseñas se configuran en `.streamlit/secrets.toml` (local, nunca en GitHub)
y en Streamlit Cloud → Settings → Secrets.

Formato del secrets.toml:

```toml
[users.fer]
password = "tu_contraseña_admin"
role = "admin"
display_name = "Fer (Admin)"

[users.direccion]
password = "contraseña_direccion"
role = "direccion"
display_name = "Dirección"

[users.ref_bs]
password = "contraseña_referente_bs"
role = "referente"
grupos = ["banco_sangre"]
display_name = "Referente Banco de Sangre"
```

**Roles:**
- `admin` → acceso total + botón para limpiar caché
- `direccion` → acceso total a todos los grupos
- `referente` → acceso solo a los grupos listados en `grupos`

---

## Agregar un nuevo grupo de eventos (Fase 2)

1. Correr `ingest.py` con el nuevo Excel que contenga los eventos.
2. En `app.py`, agregar una entrada en el diccionario `GRUPOS`:

```python
GRUPOS = {
    "banco_sangre": { ... },  # existente
    "respiratorias": {
        "nombre": "Infecciones Respiratorias",
        "icono": "🫁",
        "filtro_sql": "Influenza",   # coincide con LIKE '%Influenza%'
        "marcadores_orden": [...],
        "color_primario": "#833C00",
        "alertas_umbral_semanas": 3,
    },
}
```

3. Para los referentes del nuevo grupo, agregar un usuario con `grupos = ["respiratorias"]`.

---

## Dependencias

```
streamlit>=1.32.0
pandas>=2.0.0
openpyxl>=3.1.0
plotly>=5.18.0
```

Instalar localmente:
```bash
pip install -r requirements.txt
streamlit run app.py
```
