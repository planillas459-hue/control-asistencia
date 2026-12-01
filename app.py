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
    c.execute("CREATE TABLE IF NOT EXISTS personal (cedula VARCHAR(20) PRIMARY KEY, nombre VARCHAR(100) NOT NULL, apellido VARCHAR(100) NOT NULL, cargo VARCHAR(50) NOT NULL, coordinador_cedula VARCHAR(20) REFERENCES personal(cedula) ON UPDATE CASCADE ON DELETE SET NULL, password_hash TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS registros (id SERIAL PRIMARY KEY, empleado_cedula VARCHAR(20) NOT NULL REFERENCES personal(cedula) ON UPDATE CASCADE ON DELETE CASCADE, registrado_por VARCHAR(20) NOT NULL REFERENCES personal(cedula) ON UPDATE CASCADE, tipo VARCHAR(50) NOT NULL, fecha_inicio DATE NOT NULL, fecha_fin DATE NOT NULL, observacion TEXT, estado_revision VARCHAR(20) DEFAULT 'PENDIENTE', fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    c.execute("SELECT COUNT(*) FROM personal")
    if c.fetchone()[0] == 0:
        clave_admin = encriptar_clave("admin123")
        c.execute("INSERT INTO personal (cedula, nombre, apellido, cargo, coordinador_cedula, password_hash) VALUES (%s, %s, %s, %s, %s, %s)", ("V-10000001", "Admin", "Supervisor", "Supervisor", None, clave_admin))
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
                c.execute("SELECT cedula, nombre, apellido, cargo, password_hash FROM personal WHERE cedula = %s AND cargo IN ('Supervisor', 'Coordinador')", (cedula_input,))
                user = c.fetchone()
                c.close()
                conn.close()
                if user and user[4] == encriptar_clave(clave_input):
                    st.session_state.usuario = {"cedula": user[0], "nombre": f"{user[1]} {user[2]}", "cargo": user[3]}
                    st.rerun()
                else:
                    st.error("❌ Cédula o contraseña incorrecta, o no tienes permisos de acceso.")
    st.stop()

user_actual = st.session_state.usuario
st.sidebar.success(f"👤 **{user_actual['nombre']}**\n\n💼 Rol: **{user_actual['cargo']}**")
if st.sidebar.button("Cerrar Sesión", use_container_width=True):
    cerrar_sesion()

st.title("📋 Control de Inasistencias y Días Libres")

# ==========================================
# PANEL DEL COORDINADOR
# ==========================================
if user_actual["cargo"] == "Coordinador":
    conn = get_connection()
    tab_reg, tab_hist = st.tabs(["📝 Nuevo Registro", "✏️ Historial y Modificaciones"])
    
    with tab_reg:
        st.subheader("Registrar Novedad de Guía")
        guias = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE coordinador_cedula = %s AND cargo = 'Guía' ORDER BY nombre", conn, params=(user_actual["cedula"],))
        if guias.empty:
            st.warning("No tienes guías asignados a tu cargo. Solicita al Supervisor que te asigne personal.")
        else:
            with st.form("form_novedad"):
                mapa_guias = {f"{row['nombre']} {row['apellido']}": row['cedula'] for _, row in guias.iterrows()}
                guia_sel = st.selectbox("Seleccionar Guía:", list(mapa_guias.keys()))
                tipo_novedad = st.selectbox("Tipo de Registro:", ["Día Libre", "Inasistencia Justificada", "Inasistencia Injustificada"])
                c1, c2 = st.columns(2)
                f_inicio = c1.date_input("Fecha Inicio", date.today())
                f_fin = c2.date_input("Fecha Fin", date.today())
                obs = st.text_area("Observaciones / Justificación")
                if st.form_submit_button("Guardar Registro"):
                    if f_fin < f_inicio:
                        st.error("La fecha final no puede ser anterior a la inicial.")
                    else:
                        cedula_guia = mapa_guias[guia_sel]
                        cur = conn.cursor()
                        cur.execute("INSERT INTO registros (empleado_cedula, registrado_por, tipo, fecha_inicio, fecha_fin, observacion) VALUES (%s, %s, %s, %s, %s, %s)", (cedula_guia, user_actual["cedula"], tipo_novedad, f_inicio, f_fin, obs))
                        conn.commit()
                        cur.close()
                        st.success("✅ Registro guardado exitosamente.")
                        st.rerun()

    with tab_hist:
        st.subheader("📊 Historial de Registros de mi Equipo")
        historial = pd.read_sql_query('SELECT r.id AS "ID", p.cedula AS "Cédula", p.nombre || \' \' || p.apellido AS "Guía", r.tipo AS "Tipo", r.fecha_inicio AS "Desde", r.fecha_fin AS "Hasta", r.observacion AS "Observación", r.estado_revision AS "Estado" FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula WHERE r.registrado_por = %s ORDER BY r.id DESC', conn, params=(user_actual["cedula"],))
        st.dataframe(historial, use_container_width=True, hide_index=True)

        pendientes = historial[historial["Estado"] == "PENDIENTE"]
        if not pendientes.empty:
            st.divider()
            st.subheader("✏️ Modificar o Eliminar un Registro Pendiente")
            st.info("Solo puedes editar registros que aún no han sido revisados por el Supervisor.")
            
            id_edit = st.selectbox("Selecciona el ID del registro a corregir:", pendientes["ID"].tolist())
            fila_actual = pendientes[pendientes["ID"] == id_edit].iloc[0]
            
            tipos_lista = ["Día Libre", "Inasistencia Justificada", "Inasistencia Injustificada"]
            idx_tipo = tipos_lista.index(fila_actual["Tipo"]) if fila_actual["Tipo"] in tipos_lista else 0
            
            with st.form("form_editar_coord"):
                st.write(f"**Guía:** {fila_actual['Guía']} ({fila_actual['Cédula']})")
                nuevo_tipo = st.selectbox("Tipo de Registro:", tipos_lista, index=idx_tipo)
                c1, c2 = st.columns(2)
                nueva_f1 = c1.date_input("Fecha Inicio", fila_actual["Desde"])
                nueva_f2 = c2.date_input("Fecha Fin", fila_actual["Hasta"])
                nueva_obs = st.text_area("Observaciones / Justificación", value=fila_actual["Observación"] or "")
                
                col_btn1, col_btn2 = st.columns(2)
                guardar_cambios = col_btn1.form_submit_button("💾 Guardar Cambios", use_container_width=True)
                eliminar_reg = col_btn2.form_submit_button("🗑️ Eliminar Registro", use_container_width=True)
                
                if guardar_cambios:
                    if nueva_f2 < nueva_f1:
                        st.error("La fecha final no puede ser anterior a la inicial.")
                    else:
                        cur = conn.cursor()
                        cur.execute("UPDATE registros SET tipo = %s, fecha_inicio = %s, fecha_fin = %s, observacion = %s WHERE id = %s AND registrado_por = %s", (nuevo_tipo, nueva_f1, nueva_f2, nueva_obs, int(id_edit), user_actual["cedula"]))
                        conn.commit()
                        cur.close()
                        st.success(f"✅ Registro #{id_edit} modificado correctamente.")
                        st.rerun()
                
                if eliminar_reg:
                    cur = conn.cursor()
                    cur.execute("DELETE FROM registros WHERE id = %s AND registrado_por = %s", (int(id_edit), user_actual["cedula"]))
                    conn.commit()
                    cur.close()
                    st.warning(f"🗑️ Registro #{id_edit} eliminado.")
                    st.rerun()
    conn.close()

# ==========================================
# PANEL DEL SUPERVISOR
# ==========================================
elif user_actual["cargo"] == "Supervisor":
    tab1, tab2 = st.tabs(["🔍 Revisión y Edición de Registros", "👥 Gestión de Personal"])
    conn = get_connection()
    
    with tab1:
        st.subheader("Registros Reportados por Coordinadores")
        filtro_estado = st.selectbox("Filtrar por estado:", ["TODOS", "PENDIENTE", "APROBADO", "RECHAZADO"])
        query = 'SELECT r.id AS "ID", p.cedula AS "Cédula Guía", p.nombre || \' \' || p.apellido AS "Guía", coord.nombre || \' \' || coord.apellido AS "Coordinador", r.tipo AS "Tipo", r.fecha_inicio AS "Desde", r.fecha_fin AS "Hasta", r.observacion AS "Observación", r.estado_revision AS "Estado" FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula JOIN personal coord ON r.registrado_por = coord.cedula'
        if filtro_estado != "TODOS":
            query += f" WHERE r.estado_revision = '{filtro_estado}'"
        query += " ORDER BY r.id DESC"
        df_reg = pd.read_sql_query(query, conn)
        st.dataframe(df_reg, use_container_width=True, hide_index=True)
        
        if not df_reg.empty:
            st.divider()
            col_izq, col_der = st.columns(2)
            
                        with col_izq:
                st.markdown("#### ✅ Validar Estado Rápido")
                id_sel = st.selectbox("Selecciona ID:", df_reg["ID"].tolist(), key="sel_val")
                nuevo_estado = st.selectbox("Nuevo Estado:", ["APROBADO", "RECHAZADO", "PENDIENTE"])
                if st.button("Actualizar Estado", use_container_width=True):
                    cur = conn.cursor()
                    cur.execute("UPDATE registros SET estado_revision = %s WHERE id = %s", (nuevo_estado, int(id_sel)))
                    conn.commit()
                    cur.close()
                    st.success(f"Registro #{id_sel} actualizado a {nuevo_estado}.")
                    st.rerun()

