import streamlit as st
import pandas as pd
import psycopg2
import hashlib
from datetime import date
from fpdf import FPDF

st.set_page_config(page_title="Control de Asistencia", page_icon="📋", layout="wide")

def encriptar(clave):
    return hashlib.sha256(clave.encode()).hexdigest()

def conectar():
    return psycopg2.connect(st.secrets["DATABASE_URL"])

def limpiar_txt(texto):
    return str(texto).encode("latin-1", "replace").decode("latin-1")

def generar_pdf_acumulado(df_resumen, f_desde, f_hasta, estado_filtro):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, limpiar_txt("REPORTE ACUMULADO DE INASISTENCIAS, PERMISOS Y DIAS LIBRES"), ln=True, align="C")
    
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 7, limpiar_txt(f"Periodo: {f_desde} al {f_hasta} | Estado: {estado_filtro}"), ln=True, align="C")
    pdf.ln(6)

    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(230, 230, 230)
    anchos_r = [25, 55, 22, 22, 22, 22, 22]
    headers_r = ["Cedula", "Nombre y Apellido", "D. Libres", "Permisos", "Inas. Just.", "Inas. Inj.", "Total Dias"]
    for i, h in enumerate(headers_r):
        pdf.cell(anchos_r[i], 7, limpiar_txt(h), border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    for _, row in df_resumen.iterrows():
        pdf.cell(anchos_r[0], 6, limpiar_txt(row["Cédula"]), border=1)
        pdf.cell(anchos_r[1], 6, limpiar_txt(row["Empleado"][:30]), border=1)
        pdf.cell(anchos_r[2], 6, str(row["Días Libres"]), border=1, align="C")
        pdf.cell(anchos_r[3], 6, str(row["Permisos"]), border=1, align="C")
        pdf.cell(anchos_r[4], 6, str(row["Inas. Justificadas"]), border=1, align="C")
        pdf.cell(anchos_r[5], 6, str(row["Inas. Injustificadas"]), border=1, align="C")
        pdf.cell(anchos_r[6], 6, str(row["Total Días"]), border=1, align="C")
        pdf.ln()

    return bytes(pdf.output())

def generar_pdf_detallado(df_detalle, f_desde, f_hasta, estado_filtro):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, limpiar_txt("REPORTE DETALLADO DE PERMISOS, INASISTENCIAS Y DIAS LIBRES"), ln=True, align="C")
    
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 7, limpiar_txt(f"Periodo: {f_desde} al {f_hasta} | Estado: {estado_filtro}"), ln=True, align="C")
    pdf.ln(6)

    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(230, 230, 230)
    anchos_d = [24, 46, 36, 22, 22, 40]
    headers_d = ["Cedula", "Empleado", "Tipo", "Desde", "Hasta", "Observacion"]
    for i, h in enumerate(headers_d):
        pdf.cell(anchos_d[i], 7, limpiar_txt(h), border=1, fill=True, align="C")
    pdf.ln()

    pdf.set_font("Helvetica", "", 8)
    for _, row in df_detalle.iterrows():
        pdf.cell(anchos_d[0], 6, limpiar_txt(row["Cédula"]), border=1)
        pdf.cell(anchos_d[1], 6, limpiar_txt(row["Guía"][:25]), border=1)
        pdf.cell(anchos_d[2], 6, limpiar_txt(row["Tipo"][:22]), border=1)
        pdf.cell(anchos_d[3], 6, str(row["Desde"]), border=1, align="C")
        pdf.cell(anchos_d[4], 6, str(row["Hasta"]), border=1, align="C")
        pdf.cell(anchos_d[5], 6, limpiar_txt(str(row["Observación"] or "")[:24]), border=1)
        pdf.ln()

    return bytes(pdf.output())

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

st.title("📋 Control de Inasistencias, Permisos y Días Libres")
conn = conectar()
TIPOS_NOVEDAD = ["Día Libre", "Permiso", "Inasistencia Justificada", "Inasistencia Injustificada"]
if user["cargo"] == "Coordinador":
    t1, t2, t3 = st.tabs(["📝 Nuevo Registro", "✏️ Historial y Modificaciones", "👥 Mis Guías (Registrar)"])
    
    with t1:
        guias = pd.read_sql_query("SELECT cedula, nombre, apellido FROM personal WHERE coordinador_cedula = %s AND cargo = 'Guía' ORDER BY nombre", conn, params=(user["cedula"],))
        if guias.empty:
            st.warning("No tienes guías asignados. Regístralos en la pestaña 'Mis Guías (Registrar)'.")
        else:
            mapa_g = {f"{r['nombre']} {r['apellido']}": r['cedula'] for _, r in guias.iterrows()}
            with st.form("f_nov"):
                g_sel = st.selectbox("Guía:", list(mapa_g.keys()))
                tipo = st.selectbox("Tipo:", TIPOS_NOVEDAD)
                f1 = st.date_input("Fecha Inicio", date.today())
                f2 = st.date_input("Fecha Fin", date.today())
                obs = st.text_area("Observación / Motivo del permiso o inasistencia")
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
            with st.form("f_ed_c"):
                ntipo = st.selectbox("Tipo:", TIPOS_NOVEDAD, index=TIPOS_NOVEDAD.index(fila["Tipo"]) if fila["Tipo"] in TIPOS_NOVEDAD else 0)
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

    with t3:
        st.subheader("➕ Registrar Nuevo Guía a mi Equipo")
        with st.form("f_coord_guia"):
            c_ced = st.text_input("Cédula del Guía (Ej: V-12345678)").strip().upper()
            c_nom = st.text_input("Nombre").strip()
            c_ape = st.text_input("Apellido").strip()
            if st.form_submit_button("Registrar Guía"):
                if not c_ced or not c_nom or not c_ape:
                    st.error("Cédula, nombre y apellido son obligatorios.")
                else:
                    cur = conn.cursor()
                    try:
                        cur.execute("INSERT INTO personal (cedula, nombre, apellido, cargo, coordinador_cedula, password_hash) VALUES (%s, %s, %s, 'Guía', %s, NULL)", (c_ced, c_nom, c_ape, user["cedula"]))
                        conn.commit()
                        st.success(f"Guía {c_nom} {c_ape} registrado y asignado a tu equipo.")
                        st.rerun()
                    except psycopg2.IntegrityError:
                        conn.rollback()
                        st.error("Ya existe una persona registrada con esa cédula en el sistema.")
                    finally:
                        cur.close()

        st.divider()
        st.subheader("📋 Mis Guías Asignados")
        mis_guias = pd.read_sql_query('SELECT cedula AS "Cédula", nombre AS "Nombre", apellido AS "Apellido", cargo AS "Cargo" FROM personal WHERE coordinador_cedula = %s AND cargo = \'Guía\' ORDER BY nombre', conn, params=(user["cedula"],))
        st.dataframe(mis_guias, use_container_width=True, hide_index=True)
elif user["cargo"] == "Supervisor":
    t1, t2, t3 = st.tabs(["🔍 Revisión de Registros", "📄 Reportes PDF y Acumulados", "👥 Gestión de Personal"])
    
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
            estados = ["PENDIENTE", "APROBADO", "RECHAZADO"]
            with st.form("f_sup_ed"):
                st.write(f"**Guía:** {fila_s['Guía']} | **Coordinador:** {fila_s['Coordinador']}")
                est_n = st.selectbox("Estado:", estados, index=estados.index(fila_s["Estado"]))
                tip_n = st.selectbox("Tipo:", TIPOS_NOVEDAD, index=TIPOS_NOVEDAD.index(fila_s["Tipo"]) if fila_s["Tipo"] in TIPOS_NOVEDAD else 0)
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
        st.subheader("📊 Acumulado de Inasistencias, Permisos y Días Libres")
        col_f1, col_f2, col_f3 = st.columns(3)
        rep_desde = col_f1.date_input("Desde fecha:", date.today().replace(day=1), key="rep_d")
        rep_hasta = col_f2.date_input("Hasta fecha:", date.today(), key="rep_h")
        rep_est = col_f3.selectbox("Estado de registros:", ["APROBADO", "PENDIENTE"])
        
        q_rep = 'SELECT p.cedula AS "Cédula", p.nombre || \' \' || p.apellido AS "Guía", r.tipo AS "Tipo", r.fecha_inicio AS "Desde", r.fecha_fin AS "Hasta", (r.fecha_fin - r.fecha_inicio + 1) AS "Dias", r.observacion AS "Observación" FROM registros r JOIN personal p ON r.empleado_cedula = p.cedula WHERE r.fecha_inicio >= %s AND r.fecha_fin <= %s AND r.estado_revision = %s ORDER BY p.nombre, r.fecha_inicio'
        df_det = pd.read_sql_query(q_rep, conn, params=(rep_desde, rep_hasta, rep_est))
        
        if df_det.empty:
            st.info(f"No hay registros en estado {rep_est} para el rango de fechas seleccionado.")
        else:
            resumen_lista = []
            for (ced_emp, nom_emp), grupo in df_det.groupby(["Cédula", "Guía"]):
                d_lib = int(grupo[grupo["Tipo"] == "Día Libre"]["Dias"].sum())
                d_per = int(grupo[grupo["Tipo"] == "Permiso"]["Dias"].sum())
                d_ij = int(grupo[grupo["Tipo"] == "Inasistencia Justificada"]["Dias"].sum())
                d_ii = int(grupo[grupo["Tipo"] == "Inasistencia Injustificada"]["Dias"].sum())
                resumen_lista.append({
                    "Cédula": ced_emp,
                    "Empleado": nom_emp,
                    "Días Libres": d_lib,
                    "Permisos": d_per,
                    "Inas. Justificadas": d_ij,
                    "Inas. Injustificadas": d_ii,
                    "Total Días": d_lib + d_per + d_ij + d_ii
                })
            df_res = pd.DataFrame(resumen_lista)
            
            st.markdown("#### 1. Vista Previa: Resumen Acumulado (en días)")
            st.dataframe(df_res, use_container_width=True, hide_index=True)
            
            st.markdown("#### 2. Vista Previa: Detalle de Movimientos")
            st.dataframe(df_det[["Cédula", "Guía", "Tipo", "Desde", "Hasta", "Dias", "Observación"]], use_container_width=True, hide_index=True)
            
            st.divider()
            col_pdf1, col_pdf2 = st.columns(2)
            pdf_acum = generar_pdf_acumulado(df_res, rep_desde, rep_hasta, rep_est)
            pdf_det = generar_pdf_detallado(df_det, rep_desde, rep_hasta, rep_est)
            
            col_pdf1.download_button(
                label="📥 Descargar PDF Acumulado",
                data=pdf_acum,
                file_name=f"Acumulado_{rep_est}_{rep_desde}_al_{rep_hasta}.pdf",
                mime="application/pdf",
                use_container_width=True
            )
            col_pdf2.download_button(
                label="📥 Descargar PDF Detallado",
                data=pdf_det,
                file_name=f"Detallado_{rep_est}_{rep_desde}_al_{rep_hasta}.pdf",
                mime="application/pdf",
                use_container_width=True
            )
    with t3:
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
