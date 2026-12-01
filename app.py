import streamlit as st
import pandas as pd
import psycopg2
import hashlib
from datetime import date

st.set_page_config(page_title="Control de Asistencia", page_icon="📋", layout="wide")

def encriptar_clave(clave):
    return hashlib.sha256(clave.encode()).hexdigest()

def get_connection():
    return psycopg2.connect(st.secrets["DATABASE_URL"])

def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS personal (
            cedula VARCHAR(20) PRIMARY KEY,
            nombre VARCHAR(100) NOT NULL,
            apellido VARCHAR(100) NOT NULL,
            cargo VARCHAR(50) NOT NULL,
            coordinador_cedula VARCHAR(20) REFERENCES personal(cedula) ON DELETE SET NULL,
            password_hash TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS registros (
            id SERIAL PRIMARY KEY,
            empleado_cedula VARCHAR(20) NOT NULL REFERENCES personal(cedula) ON DELETE CASCADE,
            registrado_por VARCHAR(20) NOT NULL REFERENCES personal(cedula),
            tipo VARCHAR(50) NOT NULL,
            fecha_inicio DATE NOT NULL,
            fecha_fin DATE NOT NULL,
            observacion TEXT,
            estado_revision VARCHAR(20) DEFAULT 'PENDIENTE',
            fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    c.execute("SELECT COUNT(*) FROM personal")
    if c.fetchone()[0] == 0:
        clave_admin = encriptar_clave("admin123")
        c.execute('''
            INSERT INTO personal (cedula, nombre, apellido, cargo, coordinador_cedula, password_hash)
            VALUES (%s, %s, %s, %s, %s, %s)
        ''', ("V-10000001", "Admin", "Supervisor", "Supervisor", None, clave_admin))
    conn.commit()
    c.close()
    conn.close()

try:
    init_db()
except Exception as e:
    st.error("⚠️ Error conectando a la base de datos. Verifica tu DATABASE_URL en los Secrets.")
    st.stop()

if "usuario" not in st.session_state:
    st.session_state.usuario = None

def cerrar_sesion():
    st.session_state.usuario = None
    st.rerun()

if st.session_state.usuario is None:
    st.title("🔐 Acceso al Sistema de Control de Personal")
    st.markdown("Ingresa tu número de cédula y contraseña asignada.")
    col1, _ = st.columns([1, 2])
    with col1:
        with st.form("login_form"):
            cedula_input = st.text_input("Cédula (Ej: V-10000001)").strip().upper()
            clave_input = st.text_input("Contraseña", type="password")
            btn_login = st.form_submit_button("Iniciar Sesión", use_container_width=True)
            if btn_login:
                conn = get_connection()
                c = conn.cursor()
                c.execute('''
                    SELECT cedula, nombre, apellido, cargo, password_hash 
                    FROM personal 
                    WHERE cedula = %s AND cargo IN ('Supervisor', 'Coordinador')
                ''', (cedula_input,))
                user = c.fetchone()
                c.close()
                conn.close()
                if user and user[4] == encriptar_clave(clave_input):
                    st.session_state.usuario = {
                        "cedula": user[0],
                        "nombre": f"{user[1]} {user[2]}",
                        "cargo": user[3]
                    }
                    st.rerun()
                else:
                    st.error("❌ Cédula o contraseña incorrecta, o no tienes permisos de acceso.")
    st.stop()

user_actual = st.session_state.usuario
st.sidebar.success(f"👤 **{user_actual['nombre']}**\n\n🆔 {user_actual['cedula']}\n\n💼 Rol: **{user_actual['cargo']}**")
if st.sidebar.button("Cerrar Sesión", use_container_width=True):
    cerrar_sesion()

st.title("📋 Control de Inasistencias y Días Libres")

if user_actual["cargo"] == "Coordinador":
    st.subheader("📝 Registrar Novedad de Guía")
    conn = get_connection()
    guias = pd.read_sql_query(
        "SELECT cedula, nombre, apellido FROM personal WHERE coordinador_cedula = %s AND cargo = 'Guía' ORDER BY nombre",
        conn, params=(user_actual["cedula"],)
    )
    if guias.empty:
        st.warning("No tienes guías asignados a tu cargo. Solicita al Supervisor que te asigne personal.")
    else:
        with st.form("form_novedad"):
            opciones_guias = guias.apply(lambda x: f"{x['cedula']} - {x['nombre']} {x['apellido']}", axis=1).tolist()
            guia_sel = st.selectbox("Seleccionar Guía:", opciones_guias)
            tipo_novedad = st.selectbox("Tipo de Registro:", ["Día Libre", "Inasistencia Justificada", "Inasistencia Injustificada"])
            c1, c2 = st.columns(2)
            f_inicio = c1.date_input("Fecha Inicio", date.today())
            f_fin = c2.date_input("Fecha Fin", date.today())
            obs = st.text_area("Observaciones / Justificación")
            if st.form_submit_button("Guardar Registro"):
                if f_fin < f_inicio:
                    st.error("La fecha final no puede ser anterior a la inicial.")
                else:
                    cedula_guia = guia_sel.split(" - ")[0]
                    cur = conn.cursor()
                    cur.execute('''
                        INSERT INTO registros (empleado_cedula, registrado_por, tipo, fecha_inicio, fecha_fin, observacion)
                        VALUES (%s, %s, %s, %s, %s, %s)
                    ''', (cedula_guia, user_actual["cedula"], tipo_novedad, f_inicio, f_fin, obs))
                    conn.commit()
                    cur.close()
                    st.success("✅ Registro guardado exitosamente.")
                    st.rerun()

    st.divider()
    st.subheader("📊 Historial de Registros de mi Equipo")
    historial = pd.read_sql_query('''
        SELECT r.id AS "ID", p.cedula AS "Cédula", p.nombre || ' ' || p.apellido AS "Guía", 
               r.tipo AS "Tipo", r.fecha_inicio AS "Desde", r.fecha_fin AS "Hasta", 
               r.observacion AS "Observación", r.estado_revision AS "Estado"
        FROM registros r
        JOIN personal p ON r.empleado_cedula = p.cedula
        WHERE r.registrado_por = %s
        ORDER BY r.id DESC
    ''', conn, params=(user_actual["cedula"],))
    st.dataframe(historial, use_container_width=True, hide_index=True)
    conn.close()

elif user_actual["cargo"] == "Supervisor":
    tab1, tab2 = st.tabs(["🔍 Revisión de Registros", "👥 Gestión de Personal"])
    conn = get_connection()
    with tab1:
        st.subheader("Registros Reportados por Coordinadores")
        filtro_estado = st.selectbox("Filtrar por estado:", ["TODOS", "PENDIENTE", "APROBADO", "RECHAZADO"])
        query = '''
            SELECT r.id AS "ID", 
                   p.cedula AS "Cédula Guía", 
                   p.nombre || ' ' || p.apellido AS "Guía",
                   coord.nombre || ' ' || coord.apellido AS "Coordinador",
                   r.tipo AS "Tipo", 
                   r.fecha_inicio AS "Desde", 
                   r.fecha_fin AS "Hasta", 
                   r.observacion AS "Observación", 
                   r.estado_revision AS "Estado"
            FROM registros r
            JOIN personal p ON r.empleado_cedula = p.cedula
            JOIN personal coord ON r.registrado_por = coord.cedula
        '''
        if filtro_estado != "TODOS":
            query += f" WHERE r.estado_revision = '{filtro_estado}'"
        query += " ORDER BY r.id DESC"
        df_reg = pd.read_sql_query(query, conn)
        st.dataframe(df_reg, use_container_width=True, hide_index=True)
        if not df_reg.empty:
            st.markdown("#### ✅ Aprobar o Rechazar Registro")
            col1, col2, col3 = st.columns([1, 2, 1])
            id_sel = col1.selectbox("Selecciona ID:", df_reg["ID"].tolist())
            nuevo_estado = col2.selectbox("Nuevo Estado:", ["APROBADO", "RECHAZADO", "PENDIENTE"])
            if col3.button("Actualizar", use_container_width=True):
                cur = conn.cursor()
                cur.execute("UPDATE registros SET estado_revision = %s WHERE id = %s", (nuevo_estado, id_sel))
                conn.commit()
                cur.close()
                st.success(f"Registro #{id_sel} actualizado a {nuevo_estado}.")
                st.rerun()

    with tab2:
        st.subheader("Registrar Nuevo Empleado")
        with st.form("form_nuevo_personal"):
            c1, c2 = st.columns(2)
            ced_nueva = c1.text_input("Cédula (Ej: V-12345678)").strip().upper()
            cargo_nuevo = c2.selectbox("Cargo", ["Guía", "Coordinador", "Supervisor"])
            nom_nuevo = c1.text_input("Nombre").strip()
            ape_nuevo = c2.text_input("Apellido").strip()
            coords = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE cargo = 'Coordinador'", conn)
            lista_coords = ["Ninguno"] + coords.apply(lambda x: f"{x['cedula']} - {x['nombre']} {x['apellido']}", axis=1).tolist()
            coord_sel = c1.selectbox("Coordinador Asignado (Solo para Guías):", lista_coords)
            clave_nueva = c2.text_input("Contraseña de acceso (Solo Coordinadores/Supervisores)", type="password")
            if st.form_submit_button("Guardar Empleado"):
                if not ced_nueva or not nom_nuevo or not ape_nuevo:
                    st.error("Cédula, nombre y apellido son obligatorios.")
                elif cargo_nuevo in ["Coordinador", "Supervisor"] and not clave_nueva:
                    st.error("Debes asignar una contraseña para Coordinadores y Supervisores.")
                else:
                    ced_coord = None if coord_sel == "Ninguno" else coord_sel.split(" - ")[0]
                    pass_hash = encriptar_clave(clave_nueva) if clave_nueva else None
                    cur = conn.cursor()
                    try:
                        cur.execute('''
                            INSERT INTO personal (cedula, nombre, apellido, cargo, coordinador_cedula, password_hash)
                            VALUES (%s, %s, %s, %s, %s, %s)
