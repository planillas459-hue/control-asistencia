import streamlit as st
import pandas as pd
import psycopg2
import hashlib
from datetime import date

st.set_page_config(page_title="Control de Asistencia", page_icon="📋", layout="wide")

def encriptar(clave):
    return hashlib.sha256(clave.encode()).hexdigest()

def conectar():
    return psycopg2.connect(st.secrets["DATABASE_URL"])

def iniciar_db():
    conn = conectar()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS personal (cedula VARCHAR(20) PRIMARY KEY, nombre VARCHAR(100) NOT NULL, apellido VARCHAR(100) NOT NULL, cargo VARCHAR(50) NOT NULL, coordinador_cedula VARCHAR(20) REFERENCES personal(cedula) ON UPDATE CASCADE ON DELETE SET NULL, password_hash TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS registros (id SERIAL PRIMARY KEY, empleado_cedula VARCHAR(20) NOT NULL REFERENCES personal(cedula) ON UPDATE CASCADE ON DELETE CASCADE, registrado_por VARCHAR(20) NOT NULL REFERENCES personal(cedula) ON UPDATE CASCADE, tipo VARCHAR(50) NOT NULL, fecha_inicio DATE NOT NULL, fecha_fin DATE NOT NULL, observacion TEXT, estado_revision VARCHAR(20) DEFAULT 'PENDIENTE', fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    cur.execute("SELECT COUNT(*) FROM personal")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO personal VALUES (%s, %s, %s, %s, %s, %s)", ("V-10000001", "Admin", "Supervisor", "Supervisor", None, encriptar("admin123")))
    conn.commit()
    cur.close()
    conn.close()

try:
    iniciar_db()
except Exception:
    st.error("Error conectando a la base de datos. Revisa DATABASE_URL en Secrets.")
    st.stop()

if "usuario" not in st.session_state:
    st.session_state.usuario = None

if st.session_state.usuario is None:
    st.title("🔐 Acceso al Sistema de Control de Personal")
    with st.form("login"):
        ced = st.text_input("Cédula (Ej: V-10000001)").strip().upper()
        pwd = st.text_input("Contraseña", type="password")
        if st.form_submit_button("Iniciar Sesión"):
            conn = conectar()
            cur = conn.cursor()
            cur.execute("SELECT cedula, nombre, apellido, cargo, password_hash FROM personal WHERE cedula = %s AND cargo IN ('Supervisor', 'Coordinador')", (ced,))
            u = cur.fetchone()
            cur.close()
            conn.close()
            if u and u[4] == encriptar(pwd):
                st.session_state.usuario = {"cedula": u[0], "nombre": f"{u[1]} {u[2]}", "cargo": u[3]}
                st.rerun()
            else:
                st.error("Cédula o contraseña incorrecta.")
    st.stop()

user = st.session_state.usuario
st.sidebar.success(f"👤 **{user['nombre']}**\n\n💼 Rol: **{user['cargo']}**")
if st.sidebar.button("Cerrar Sesión"):
    st.session_state.usuario = None
    st.rerun()

st.title("📋 Control de Inasistencias y Días Libres")
conn = conectar()
if user["cargo"] == "Coordinador":
    t1, t2 = st.tabs(["📝 Nuevo Registro", "✏️ Historial y Modificaciones"])
    
    with t1:
        guias = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE coordinador_cedula = %s AND cargo = 'Guía' ORDER BY nombre", conn, params=(user["cedula"],))
        if guias.empty:
            st.warning("No tienes guías asignados.")
        else:
            mapa_g = {f"{r['nombre']} {r['apellido']}": r['cedula'] for _, r in guias.iterrows()}
            with st.form("f_nov"):
                g_sel = st.selectbox("Guía:", list(mapa_g.keys()))
                tipo = st.selectbox("Tipo:", ["Día Libre", "Inasistencia Justificada", "Inasistencia Injustificada"])
                f1 = st.date_input("Fecha Inicio", date.today())
                f2 = st.date_input("Fecha Fin", date.today())
                obs = st.text_area("Observación")
                if st.form_submit_button("Guardar Registro"):
                    if f2 < f1:
                        st.error("La fecha final no puede ser menor a la inicial.")
                    else:
                        cur = conn.cursor()
                        cur.execute("INSERT INTO registros (empleado_cedula, registrado_por, tipo, fecha_inicio, fecha_fin, observacion) VALUES (%s, %s, %s, %s, %s, %s)", (mapa_g[g_sel], user["cedula"], tipo, f1, f2, obs))
                        conn.commit()
                        cur.close()
                        st.success("Guardado correctamente.")
                        st.rerun()

    with t2:
        hist = pd.read_sql_query('SELECT r.id AS "ID", p.cedula AS "Cédula", p.nombre || \' \' || p.apellido AS "Guía", r.tipo AS "Tipo", r.fecha_inicio AS "Desde", r.fecha_fin AS "Hasta", r.observacion AS "Observación", r.estado_revision AS "Estado" FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula WHERE r.registrado_por = %s ORDER BY r.id DESC', conn, params=(user["cedula"],))
        st.dataframe(hist, use_container_width=True, hide_index=True)
        pend = hist[hist["Estado"] == "PENDIENTE"]
        if not pend.empty:
            st.subheader("✏️ Modificar o Eliminar Registro Pendiente")
            id_e = st.selectbox("ID a editar:", pend["ID"].tolist())
            fila = pend[pend["ID"] == id_e].iloc[0]
            tipos = ["Día Libre", "Inasistencia Justificada", "Inasistencia Injustificada"]
            with st.form("f_ed_c"):
                ntipo = st.selectbox("Tipo:", tipos, index=tipos.index(fila["Tipo"]) if fila["Tipo"] in tipos else 0)
                nf1 = st.date_input("Desde", fila["Desde"])
                nf2 = st.date_input("Hasta", fila["Hasta"])
                nobs = st.text_area("Observación", value=fila["Observación"] or "")
                b1, b2 = st.columns(2)
                if b1.form_submit_button("💾 Guardar Cambios"):
                    cur = conn.cursor()
                    cur.execute("UPDATE registros SET tipo=%s, fecha_inicio=%s, fecha_fin=%s, observacion=%s WHERE id=%s", (ntipo, nf1, nf2, nobs, int(id_e)))
                    conn.commit()
                    cur.close()
                    st.success("Modificado.")
                    st.rerun()
                if b2.form_submit_button("🗑️ Eliminar"):
                    cur = conn.cursor()
                    cur.execute("DELETE FROM registros WHERE id=%s", (int(id_e),))
                    conn.commit()
                    cur.close()
                    st.warning("Eliminado.")
                    st.rerun()
elif user["cargo"] == "Supervisor":
    t1, t2 = st.tabs(["🔍 Revisión de Registros", "👥 Gestión de Personal"])
    
    with t1:
        est_f = st.selectbox("Filtrar por estado:", ["TODOS", "PENDIENTE", "APROBADO", "RECHAZADO"])
        q = 'SELECT r.id AS "ID", p.cedula AS "Cédula", p.nombre || \' \' || p.apellido AS "Guía", c.nombre || \' \' || c.apellido AS "Coordinador", r.tipo AS "Tipo", r.fecha_inicio AS "Desde", r.fecha_fin AS "Hasta", r.observacion AS "Observación", r.estado_revision AS "Estado" FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula JOIN personal c ON r.registrado_por = c.cedula'
        if est_f != "TODOS":
            q += f" WHERE r.estado_revision = '{est_f}'"
        q += " ORDER BY r.id DESC"
        df_r = pd.read_sql_query(q, conn)
        st.dataframe(df_r, use_container_width=True, hide_index=True)
        
        if not df_r.empty:
            st.subheader("✅ Validar o Editar Registro")
            id_s = st.selectbox("Selecciona ID:", df_r["ID"].tolist())
            fila_s = df_r[df_r["ID"] == id_s].iloc[0]
            tipos = ["Día Libre", "Inasistencia Justificada", "Inasistencia Injustificada"]
            estados = ["PENDIENTE", "APROBADO", "RECHAZADO"]
            with st.form("f_sup_ed"):
                st.write(f"**Guía:** {fila_s['Guía']} | **Coordinador:** {fila_s['Coordinador']}")
                est_n = st.selectbox("Estado:", estados, index=estados.index(fila_s["Estado"]))
                tip_n = st.selectbox("Tipo:", tipos, index=tipos.index(fila_s["Tipo"]) if fila_s["Tipo"] in tipos else 0)
                f1_n = st.date_input("Desde", fila_s["Desde"])
                f2_n = st.date_input("Hasta", fila_s["Hasta"])
                obs_n = st.text_area("Observación", value=fila_s["Observación"] or "")
                bs1, bs2 = st.columns(2)
                if bs1.form_submit_button("💾 Guardar Cambios"):
                    cur = conn.cursor()
                    cur.execute("UPDATE registros SET estado_revision=%s, tipo=%s, fecha_inicio=%s, fecha_fin=%s, observacion=%s WHERE id=%s", (est_n, tip_n, f1_n, f2_n, obs_n, int(id_s)))
                    conn.commit()
                    cur.close()
                    st.success("Actualizado.")
                    st.rerun()
                if bs2.form_submit_button("🗑️ Eliminar Registro"):
                    cur = conn.cursor()
                    cur.execute("DELETE FROM registros WHERE id=%s", (int(id_s),))
                    conn.commit()
                    cur.close()
                    st.warning("Eliminado.")
                    st.rerun()
    with t2:
        st.subheader("➕ Registrar Nuevo Personal")
        coords = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE cargo = 'Coordinador' ORDER BY nombre", conn)
        mapa_c = {"Ninguno": None}
        for _, r in coords.iterrows():
            mapa_c[f"{r['nombre']} {r['apellido']}"] = r['cedula']
            
        with st.form("f_new_p"):
            ced_n = st.text_input("Cédula (Ej: V-12345678)").strip().upper()
            nom_n = st.text_input("Nombre").strip()
            ape_n = st.text_input("Apellido").strip()
            car_n = st.selectbox("Cargo:", ["Guía", "Coordinador", "Supervisor"])
            coo_n = st.selectbox("Coordinador Asignado (Solo Guías):", list(mapa_c.keys()))
            pwd_n = st.text_input("Contraseña (Solo Coordinadores/Supervisores):", type="password")
            if st.form_submit_button("Guardar Empleado"):
                if not ced_n or not nom_n or not ape_n:
                    st.error("Cédula, nombre y apellido son obligatorios.")
                else:
                    cur = conn.cursor()
                    try:
                        cur.execute("INSERT INTO personal VALUES (%s, %s, %s, %s, %s, %s)", (ced_n, nom_n, ape_n, car_n, mapa_c[coo_n], encriptar(pwd_n) if pwd_n else None))
                        conn.commit()
                        st.success("Empleado registrado.")
                        st.rerun()
                    except psycopg2.IntegrityError:
                        conn.rollback()
                        st.error("Esa cédula ya existe.")
                    finally:
                        cur.close()

        st.divider()
        st.subheader("📋 Directorio de Personal")
        df_p = pd.read_sql_query('SELECT p.cedula AS "Cédula", p.nombre AS "Nombre", p.apellido AS "Apellido", p.cargo AS "Cargo", COALESCE(c.nombre || \' \' || c.apellido, \'Ninguno\') AS "Coordinador" FROM personal p LEFT JOIN personal c ON p.coordinador_cedula = c.cedula ORDER BY p.cargo, p.nombre', conn)
        st.dataframe(df_p, use_container_width=True, hide_index=True)

        if not df_p.empty:
            st.divider()
            st.subheader("✏️ Modificar o Eliminar Personal")
            op_p = {f"{r['Nombre']} {r['Apellido']} ({r['Cédula']})": r['Cédula'] for _, r in df_p.iterrows()}
            sel_p = st.selectbox("Selecciona empleado:", list(op_p.keys()))
            ced_e = op_p[sel_p]
            p_act = df_p[df_p["Cédula"] == ced_e].iloc[0]
            cargos = ["Guía", "Coordinador", "Supervisor"]
            lista_cn = list(mapa_c.keys())
            with st.form("f_ed_p"):
                eced = st.text_input("Cédula:", value=p_act["Cédula"]).strip().upper()
                enom = st.text_input("Nombre:", value=p_act["Nombre"]).strip()
                eape = st.text_input("Apellido:", value=p_act["Apellido"]).strip()
                ecar = st.selectbox("Cargo:", cargos, index=cargos.index(p_act["Cargo"]) if p_act["Cargo"] in cargos else 0)
                ecoo = st.selectbox("Coordinador:", lista_cn, index=lista_cn.index(p_act["Coordinador"]) if p_act["Coordinador"] in lista_cn else 0)
                epwd = st.text_input("Nueva Contraseña (vacío = mantener):", type="password")
                bp1, bp2 = st.columns(2)
                if bp1.form_submit_button("💾 Guardar Cambios"):
                    cur = conn.cursor()
                    if epwd:
                        cur.execute("UPDATE personal SET cedula=%s, nombre=%s, apellido=%s, cargo=%s, coordinador_cedula=%s, password_hash=%s WHERE cedula=%s", (eced, enom, eape, ecar, mapa_c[ecoo], encriptar(epwd), ced_e))
                    else:
                        cur.execute("UPDATE personal SET cedula=%s, nombre=%s, apellido=%s, cargo=%s, coordinador_cedula=%s WHERE cedula=%s", (eced, enom, eape, ecar, mapa_c[ecoo], ced_e))
                    conn.commit()
                    cur.close()
                    st.success("Actualizado.")
                    st.rerun()
                if bp2.form_submit_button("🗑️ Eliminar Empleado"):
                    if ced_e == user["cedula"]:
                        st.error("No puedes eliminar tu propio usuario.")
                    else:
                        cur = conn.cursor()
                        cur.execute("DELETE FROM personal WHERE cedula=%s", (ced_e,))
                        conn.commit()
                        cur.close()
                        st.warning("Eliminado.")
                        st.rerun()

conn.close()
