@'
import streamlit as st
import pandas as pd
import sqlite3
import hashlib
from datetime import date

st.set_page_config(page_title="Control de Asistencia", layout="wide")

def encriptar_clave(clave):
    return hashlib.sha256(clave.encode()).hexdigest()

def get_connection():
    return sqlite3.connect("control_personal.db", check_same_thread=False)

def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS personal (cedula TEXT PRIMARY KEY, nombre TEXT NOT NULL, apellido TEXT NOT NULL, cargo TEXT NOT NULL, coordinador_cedula TEXT, password_hash TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS registros (id INTEGER PRIMARY KEY AUTOINCREMENT, empleado_cedula TEXT NOT NULL, registrado_por TEXT NOT NULL, tipo TEXT NOT NULL, fecha_inicio DATE NOT NULL, fecha_fin DATE NOT NULL, observacion TEXT, estado_revision TEXT DEFAULT 'PENDIENTE')")
    c.execute("SELECT COUNT(*) FROM personal")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO personal VALUES (?, ?, ?, ?, ?, ?)", ("V-10000001", "Admin", "Supervisor", "Supervisor", None, encriptar_clave("admin123")))
    conn.commit()
    conn.close()

init_db()

if "usuario" not in st.session_state:
    st.session_state.usuario = None

if st.session_state.usuario is None:
    st.title("Acceso al Sistema de Control de Personal")
    with st.form("login_form"):
        ced = st.text_input("Cedula (Ej: V-10000001)").strip().upper()
        pwd = st.text_input("Contrasena", type="password")
        if st.form_submit_button("Iniciar Sesion"):
            conn = get_connection()
            c = conn.cursor()
            c.execute("SELECT cedula, nombre, apellido, cargo, password_hash FROM personal WHERE cedula = ? AND cargo IN ('Supervisor', 'Coordinador')", (ced,))
            u = c.fetchone()
            conn.close()
            if u and u[4] == encriptar_clave(pwd):
                st.session_state.usuario = {"cedula": u[0], "nombre": f"{u[1]} {u[2]}", "cargo": u[3]}
                st.rerun()
            else:
                st.error("Datos incorrectos o sin permiso.")
    st.stop()

user = st.session_state.usuario
st.sidebar.success(f"{user['nombre']} ({user['cargo']})")
if st.sidebar.button("Cerrar Sesion"):
    st.session_state.usuario = None
    st.rerun()

st.title("Control de Inasistencias y Dias Libres")
conn = get_connection()

if user["cargo"] == "Coordinador":
    st.subheader("Registrar Novedad")
    guias = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE coordinador_cedula = ? AND cargo = 'Guia'", conn, params=(user["cedula"],))
    if guias.empty:
        st.warning("No tienes guias asignados.")
    else:
        with st.form("novedad"):
            g_sel = st.selectbox("Guia:", guias.apply(lambda x: f"{x['cedula']} - {x['nombre']} {x['apellido']}", axis=1).tolist())
            tipo = st.selectbox("Tipo:", ["Dia Libre", "Inasistencia Justificada", "Inasistencia Injustificada"])
            f1 = st.date_input("Fecha Inicio", date.today())
            f2 = st.date_input("Fecha Fin", date.today())
            obs = st.text_area("Observacion")
            if st.form_submit_button("Guardar"):
                c = conn.cursor()
                c.execute("INSERT INTO registros (empleado_cedula, registrado_por, tipo, fecha_inicio, fecha_fin, observacion) VALUES (?, ?, ?, ?, ?, ?)", (g_sel.split(" - ")[0], user["cedula"], tipo, str(f1), str(f2), obs))
                conn.commit()
                st.success("Guardado")
                st.rerun()
    st.dataframe(pd.read_sql_query("SELECT r.id, p.cedula, p.nombre, p.apellido, r.tipo, r.fecha_inicio, r.fecha_fin, r.observacion, r.estado_revision FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula WHERE r.registrado_por = ?", conn, params=(user["cedula"],)), use_container_width=True)

elif user["cargo"] == "Supervisor":
    t1, t2 = st.tabs(["Revisar Registros", "Gestion de Personal"])
    with t1:
        df_r = pd.read_sql_query("SELECT r.id, p.cedula AS Cedula, p.nombre || ' ' || p.apellido AS Guia, c.nombre || ' ' || c.apellido AS Coordinador, r.tipo, r.fecha_inicio, r.fecha_fin, r.observacion, r.estado_revision FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula JOIN personal c ON r.registrado_por = c.cedula", conn)
        st.dataframe(df_r, use_container_width=True)
        if not df_r.empty:
            id_s = st.selectbox("ID a revisar:", df_r["id"].tolist())
            est = st.selectbox("Estado:", ["APROBADO", "RECHAZADO", "PENDIENTE"])
            if st.button("Actualizar Estado"):
                c = conn.cursor()
                c.execute("UPDATE registros SET estado_revision = ? WHERE id = ?", (est, id_s))
                conn.commit()
                st.rerun()
    with t2:
        with st.form("nuevo_p"):
            ced_n = st.text_input("Cedula").strip().upper()
            cargo_n = st.selectbox("Cargo", ["Guia", "Coordinador", "Supervisor"])
            nom_n = st.text_input("Nombre").strip()
            ape_n = st.text_input("Apellido").strip()
            coords = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE cargo = 'Coordinador'", conn)
            l_coords = ["Ninguno"] + coords.apply(lambda x: f"{x['cedula']} - {x['nombre']} {x['apellido']}", axis=1).tolist()
            c_sel = st.selectbox("Coordinador (si es Guia):", l_coords)
            pwd_n = st.text_input("Contrasena (Coordinador/Supervisor)", type="password")
            if st.form_submit_button("Registrar"):
                c = conn.cursor()
                c.execute("INSERT OR REPLACE INTO personal VALUES (?, ?, ?, ?, ?, ?)", (ced_n, nom_n, ape_n, cargo_n, None if c_sel == "Ninguno" else c_sel.split(" - ")[0], encriptar_clave(pwd_n) if pwd_n else None))
                conn.commit()
                st.success("Registrado")
                st.rerun()
        st.dataframe(pd.read_sql_query("SELECT cedula, nombre, apellido, cargo, coordinador_cedula FROM personal", conn), use_container_width=True)
conn.close()
'@ | Set-Content -Path "app.py" -Encoding UTF8
