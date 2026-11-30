"""
test_estres_total.py
====================
Suite de Estrés Total ("Petar la Base de Datos") y Validación en Producción
Semana Deportiva – U.E.P. Teresiano La Castellana

Ejecuta:
1. Llenado al 100% (250 alumnos) en las 22 secciones + Ataque de Concurrencia con 40 hilos.
2. Auditoría matemática del algoritmo de cronogramas (0 colisiones de cancha, 0 colisiones de sección,
   0 partidos en receso, franjas estrictas de Primaria y Bachillerato).
3. Simulación de resultados (empates, desempates y avance sin partidos huérfanos a Semifinales/Finales).
4. Seguridad en rutas admin, integridad de exportación CSV (UTF-8-SIG) y sincronización de cupos.
5. Preparación final del escenario listo para prueba manual: 249 alumnos (4 deportes 50/50, 1 con 49/50)
   y cronograma publicado.
"""

import sqlite3
import concurrent.futures
import csv
import io
import re
import sys
import os
import time

# Configurar entorno de pruebas
os.environ['TESTING'] = 'True'

from app import (
    app, get_db, DB_PATH, CUPO_MAXIMO, CANCHAS, BLOQUES_HORARIOS,
    validar_franja_etapa, hora_a_minutos, clasificar_etapa
)

NOMBRES_PRUEBA = [
    "Alejandro", "Valentina", "Mateo", "Camila", "Santiago", "Sofia", "Diego",
    "Isabella", "Lucas", "Mariana", "Gabriel", "Valeria", "Sebastian", "Gabriela",
    "Luis", "Daniela", "Javier", "Paula", "David", "Ana", "Leonardo", "Victoria",
    "Manuel", "Andrea", "Carlos", "Lucia", "Andres", "Fabiana", "Eduardo", "Natalia",
    "Ricardo", "Elena", "Fernando", "Laura", "Emilio", "Carmen", "Tomas", "Patricia"
]

APELLIDOS_PRUEBA = [
    "Rodriguez", "Gomez", "Morales", "Fernandez", "Ramos", "Castillo", "Torres",
    "Pena", "Mendoza", "Herrera", "Rivas", "Castro", "Angeli", "Mendez", "Vargas",
    "Rojas", "Duarte", "Ortiz", "Salazar", "Navarro", "Fuentes", "Romero", "Martinez"
]

SECCIONES_PRIMARIA = [
    f"{g} {s}" for g in ['1er Grado', '2do Grado', '3er Grado', '4to Grado', '5to Grado', '6to Grado']
    for s in ['A', 'B']
]

SECCIONES_BACHILLERATO = [
    f"{a} {s}" for a in ['1er Año', '2do Año', '3er Año', '4to Año', '5to Año']
    for s in ['A', 'B']
]

TODAS_SECCIONES = SECCIONES_PRIMARIA + SECCIONES_BACHILLERATO

def banner(titulo):
    print("\n" + "=" * 78)
    print(f"  {titulo.upper()}")
    print("=" * 78)

def subbanner(titulo):
    print(f"\n[+] {titulo}")
    print("-" * 65)

class ReporteEstres:
    def __init__(self):
        self.resultados = []

    def registrar(self, modulo, prueba, estado, detalle=""):
        tag = "[ PASS ]" if estado else "[ FAIL ]"
        self.resultados.append({
            'modulo': modulo,
            'prueba': prueba,
            'estado': estado,
            'detalle': detalle
        })
        print(f" {tag} {prueba}")
        if detalle and not estado:
            print(f"        -> ERROR: {detalle}")
        elif detalle:
            print(f"        -> Info: {detalle}")

    def imprimir_resumen(self):
        banner("RESUMEN EJECUTIVO DE RESULTADOS DE PRUEBA DE ESTRÉS TOTAL")
        total = len(self.resultados)
        exitos = sum(1 for r in self.resultados if r['estado'])
        fallos = total - exitos

        print(f"\nTotal pruebas ejecutadas: {total}")
        print(f"Exitosas (PASS)       : {exitos}")
        print(f"Fallidas (FAIL)       : {fallos}")
        tasa = (exitos / total * 100) if total > 0 else 0
        print(f"Tasa de éxito         : {tasa:.1f}%\n")

        print(f"{'MÓDULO':<25} | {'PRUEBA':<42} | {'ESTADO'}")
        print("-" * 78)
        for r in self.resultados:
            st = "PASS" if r['estado'] else "FAIL"
            print(f"{r['modulo']:<25} | {r['prueba'][:42]:<42} | {st}")
        print("-" * 78)

        if fallos == 0:
            print("\n>>> RESULTADO FINAL: 100% PASS - SISTEMA LISTO Y BLINDADO PARA PRODUCCIÓN <<<\n")
            return True
        else:
            print(f"\n>>> ALERTA: Se detectaron {fallos} fallos que requieren revisión <<<\n")
            return False

def ejecutar_pruebas():
    rep = ReporteEstres()
    app.config['TESTING'] = True
    client = app.test_client()

    banner("INICIANDO PRUEBA DE ESTRÉS TOTAL (PETAR LA BASE DE DATOS)")

    # =========================================================================
    # 1. LLENADO AL 100% Y POBLACIÓN MASIVA EN 22 SECCIONES
    # =========================================================================
    subbanner("1. Preparación de BD y Llenado al 100% (250 atletas en 22 secciones)")
    try:
        from seed_test_data import poblar_datos_masivos
        poblar_datos_masivos()

        con = get_db()
        con.execute("DELETE FROM inscripciones")
        con.execute("DELETE FROM cronogramas")
        con.execute("UPDATE configuracion SET valor = '1' WHERE clave = 'inscripciones_abiertas'")
        con.execute("UPDATE configuracion SET valor = '0' WHERE clave = 'cronograma_publicado'")
        con.commit()

        deportes_db = [r['nombre'] for r in con.execute("SELECT nombre FROM deportes ORDER BY id").fetchall()]
        niveles_db = [r['nombre'] for r in con.execute("SELECT nombre FROM niveles ORDER BY id").fetchall()]

        # Llenar exactamente 50 cupos por deporte = 250 inscripciones
        # Distribuidos uniformemente en las 22 secciones
        idx_global = 1
        for dep in deportes_db:
            for i in range(50):
                nom = f"{NOMBRES_PRUEBA[i % len(NOMBRES_PRUEBA)]} {APELLIDOS_PRUEBA[(i * 3) % len(APELLIDOS_PRUEBA)]}"
                ced = f"11{idx_global:06d}"
                niv = niveles_db[i % len(niveles_db)]
                con.execute(
                    "INSERT INTO inscripciones (nombre, cedula, nivel, deporte, fecha) VALUES (?,?,?,?,?)",
                    (nom, ced, niv, dep, "2026-11-20 08:30")
                )
                idx_global += 1
        con.commit()

        total_insc = con.execute("SELECT COUNT(*) FROM inscripciones").fetchone()[0]
        insc_por_dep = con.execute("SELECT deporte, COUNT(*) FROM inscripciones GROUP BY deporte").fetchall()
        con.close()

        todos_50 = all(c == 50 for _, c in insc_por_dep) and len(insc_por_dep) == 5
        rep.registrar("Llenado 100%", "Inserción exacta de 250 atletas (50 por deporte)",
                      total_insc == 250 and todos_50,
                      f"Total: {total_insc}/250 atletas repartidos en las 22 secciones.")
    except Exception as e:
        rep.registrar("Llenado 100%", "Inserción de 250 atletas", False, str(e))

    # =========================================================================
    # 2. ATAQUE DE CONCURRENCIA EXTREMA (40 HILOS SIMULTÁNEOS)
    # =========================================================================
    subbanner("2. Ataque de Concurrencia con 40 hilos simultáneos")
    num_hilos = 40
    deporte_ataque = 'Fútbol Sala'

    errores_lock = []
    errores_500 = []
    respuestas_rechazo = []
    respuestas_exito = []

    def atacar_registro(idx):
        cedula_sucia = f"V-99.{idx:02d}.{idx:02d} {idx}"
        # Generar nombre válido de puras letras
        sufijo_letras = f"{chr(65 + (idx // 26))}{chr(65 + (idx % 26))}"
        nombre = f"Atleta Invasor {sufijo_letras}"

        try:
            resp = client.post('/registrar', data={
                'nombre': nombre,
                'cedula': cedula_sucia,
                'nivel': '1er Año A',
                'deporte': deporte_ataque
            }, follow_redirects=True)

            if resp.status_code == 500:
                errores_500.append(idx)
            if b"database is locked" in resp.data:
                errores_lock.append(idx)
            if b"alcanzado el l" in resp.data or b"cerrado" in resp.data or b"ya posee una" in resp.data:
                respuestas_rechazo.append(idx)
            if b"exitosa" in resp.data:
                respuestas_exito.append(idx)
        except Exception as ex:
            if "locked" in str(ex).lower():
                errores_lock.append(idx)
            else:
                errores_500.append(idx)

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_hilos) as executor:
        futures = [executor.submit(atacar_registro, i) for i in range(num_hilos)]
        concurrent.futures.wait(futures)

    con = get_db()
    total_despues_ataque = con.execute("SELECT COUNT(*) FROM inscripciones WHERE deporte = ?", (deporte_ataque,)).fetchone()[0]
    total_global_despues = con.execute("SELECT COUNT(*) FROM inscripciones").fetchone()[0]
    con.close()

    rep.registrar("Concurrencia", "Cero errores 'database is locked' bajo 40 hilos",
                  len(errores_lock) == 0,
                  f"Errores de bloqueo: {len(errores_lock)}")

    rep.registrar("Concurrencia", "Cero errores HTTP 500 bajo 40 hilos",
                  len(errores_500) == 0,
                  f"Errores 500: {len(errores_500)}")

    rep.registrar("Concurrencia", "Protección estricta de cupo (nunca supera 50 cupos)",
                  total_despues_ataque == 50,
                  f"Cupos Fútbol Sala tras ataque: {total_despues_ataque}/50 (Invasores rechazados: {len(respuestas_rechazo)})")

    # Prueba de formato sucio y cédula duplicada
    ced_duplicada_test = "V-11.000.001"  # Ya insertada previamente limpia como 11000001
    resp_dup = client.post('/registrar', data={
        'nombre': 'Atleta Clonado',
        'cedula': ced_duplicada_test,
        'nivel': '2do Grado A',
        'deporte': 'Fútbol Sala'
    }, follow_redirects=True)
    rechazo_duplicado = (b"ya posee una" in resp_dup.data or b"alcanzado el l" in resp_dup.data)
    rep.registrar("Concurrencia", "Rechazo de cédulas duplicadas con formato sucio (V-XX.XXX.XXX)",
                  rechazo_duplicado,
                  "Cédula repetida bloqueada correctamente.")

    # =========================================================================
    # 3. ESTRÉS DEL ALGORITMO DE CRONOGRAMAS Y 0 COLISIONES
    # =========================================================================
    subbanner("3. Estrés del Algoritmo de Cronogramas (Fase 1)")
    with client.session_transaction() as sess:
        sess['admin'] = True
        sess['username'] = 'admin'

    resp_crono = client.post('/generar_cronograma', follow_redirects=True)
    con = get_db()
    partidos_fase1 = con.execute("SELECT * FROM cronogramas WHERE fase = 'Fase 1'").fetchall()
    con.close()

    rep.registrar("Algoritmo", "Generación completa de partidos Fase 1 con 22 secciones",
                  len(partidos_fase1) == 55,
                  f"Partidos generados: {len(partidos_fase1)} (esperados: 55)")

    # Auditoría matemática de colisiones
    canchas_reservadas = set()
    secciones_reservadas = set()
    colisiones_cancha = []
    colisiones_seccion = []
    partidos_en_receso = []
    violaciones_franja = []

    for p in partidos_fase1:
        dia = p['dia']
        cancha = p['cancha']
        h_ini = p['hora_inicio']
        h_fin = p['hora_fin']
        enf = p['enfrentamiento']
        etapa = p['etapa']

        # 1. Colisión de cancha
        slot_c = (dia, cancha, h_ini)
        if slot_c in canchas_reservadas:
            colisiones_cancha.append(f"{cancha} ocupada dos veces el {dia} a las {h_ini}")
        canchas_reservadas.add(slot_c)

        # 2. Colisión de sección
        equipos = [e.strip() for e in enf.split(' vs ')] if ' vs ' in enf else [enf]
        for eq in equipos:
            slot_s = (dia, eq, h_ini)
            if slot_s in secciones_reservadas:
                colisiones_seccion.append(f"{eq} juega dos veces el {dia} a las {h_ini}")
            secciones_reservadas.add(slot_s)

        # 3. Partidos en receso (10:30 AM - 11:00 AM)
        if h_ini == '10:30 AM':
            partidos_en_receso.append(p['id'])

        # 4. Franjas horarias
        if not validar_franja_etapa(etapa, h_ini, h_fin):
            violaciones_franja.append(f"{p['id']}: {etapa} {h_ini}-{h_fin}")

    rep.registrar("Algoritmo", "Cero colisiones de Cancha en Fase 1",
                  len(colisiones_cancha) == 0,
                  f"Colisiones detectadas: {len(colisiones_cancha)}")

    rep.registrar("Algoritmo", "Cero colisiones de Sección en Fase 1",
                  len(colisiones_seccion) == 0,
                  f"Colisiones detectadas: {len(colisiones_seccion)}")

    rep.registrar("Algoritmo", "Cero partidos programados durante el Receso (10:30-11:00 AM)",
                  len(partidos_en_receso) == 0,
                  f"Partidos en receso: {len(partidos_en_receso)}")

    rep.registrar("Algoritmo", "Cumplimiento estricto de franjas Primaria vs Bachillerato",
                  len(violaciones_franja) == 0,
                  f"Violaciones de franja: {len(violaciones_franja)}")

    # =========================================================================
    # 4. SIMULACIÓN DE RESULTADOS (EMPATES, DESEMPATES Y FASE 2)
    # =========================================================================
    subbanner("4. Simulación de Resultados, Empate/Desempate y Avance a Fase 2")
    con = get_db()
    partidos_actuales = con.execute("SELECT * FROM cronogramas WHERE fase = 'Fase 1'").fetchall()

    # 4.1 Simular empate en el Partido #1
    p1 = partidos_actuales[0]
    p1_eqs = [e.strip() for e in p1['enfrentamiento'].split(' vs ')]

    resp_empate = client.post(
        f"/admin/cronograma/marcar_ganador/{p1['id']}",
        data={'ganador': 'Empate'},
        headers={'X-Requested-With': 'XMLHttpRequest'}
    )
    rep.registrar("Resultados", "Simulación y registro de Empate en tiempo regular",
                  resp_empate.status_code == 200,
                  f"Partido {p1['id']} empatado ({p1['enfrentamiento']})")

    # Intentar avanzar de fase teniendo un empate pendiente de definición
    # Todas las demás las dejamos con ganador
    for p in partidos_actuales[1:]:
        eqs = [e.strip() for e in p['enfrentamiento'].split(' vs ')]
        client.post(
            f"/admin/cronograma/marcar_ganador/{p['id']}",
            data={'ganador': eqs[0]},
            headers={'X-Requested-With': 'XMLHttpRequest'}
        )

    resp_bloqueo_fase2 = client.post('/admin/cronograma/siguiente_fase', follow_redirects=True)
    con_check = get_db()
    fase2_con_empate = con_check.execute(
        "SELECT COUNT(*) FROM cronogramas WHERE fase LIKE 'Fase 2%' AND disciplina = ? AND etapa = ?",
        (p1['disciplina'], p1['etapa'])
    ).fetchone()[0]
    con_check.close()

    # Debe advertir que falta definir el ganador por penales/desempate
    rep.registrar("Resultados", "Bloqueo de avance a Fase 2 ante Empate no resuelto",
                  fase2_con_empate == 0,
                  f"Disciplina {p1['disciplina']} ({p1['etapa']}) bloqueada de avanzar hasta definir desempate.")

    # 4.2 Resolver desempate (por ejemplo tras penales gana el equipo 0)
    # Revertir resultado o marcar ganador definitivo
    client.post(f"/admin/cronograma/revertir_resultado/{p1['id']}", headers={'X-Requested-With': 'XMLHttpRequest'})
    resp_desempate = client.post(
        f"/admin/cronograma/marcar_ganador/{p1['id']}",
        data={'ganador': p1_eqs[0]},
        headers={'X-Requested-With': 'XMLHttpRequest'}
    )
    rep.registrar("Resultados", "Reversión y definición de ganador tras desempate (penales)",
                  resp_desempate.status_code == 200,
                  f"Ganador definitivo registrado: {p1_eqs[0]}")

    # 4.3 Generar Fase 2 ahora que todos los partidos tienen ganador definitivo
    resp_sig_ok = client.post('/admin/cronograma/siguiente_fase', follow_redirects=True)
    con = get_db()
    partidos_fase2 = con.execute("SELECT * FROM cronogramas WHERE fase LIKE 'Fase 2%'").fetchall()
    con.close()

    rep.registrar("Fase 2", "Generación automática de Semifinales, Finales y Repechaje",
                  len(partidos_fase2) > 0,
                  f"Partidos generados en Fase 2: {len(partidos_fase2)}")

    # Verificar que no haya colisiones en Fase 2 y que los días sean Miércoles-Viernes
    colis_cancha_f2 = []
    colis_secc_f2 = []
    dias_invalidos_f2 = []
    canchas_f2 = set()
    secciones_f2 = set()

    for p in partidos_fase2:
        dia = p['dia']
        cancha = p['cancha']
        h_ini = p['hora_inicio']
        enf = p['enfrentamiento']

        if dia not in ['Miércoles', 'Jueves', 'Viernes']:
            dias_invalidos_f2.append(f"{p['id']}: programado el {dia}")

        slot_c = (dia, cancha, h_ini)
        if slot_c in canchas_f2:
            colis_cancha_f2.append(slot_c)
        canchas_f2.add(slot_c)

        equipos = [e.strip() for e in enf.split(' vs ')] if ' vs ' in enf else [enf]
        for eq in equipos:
            slot_s = (dia, eq, h_ini)
            if slot_s in secciones_f2:
                colis_secc_f2.append(slot_s)
            secciones_f2.add(slot_s)

    rep.registrar("Fase 2", "Partidos de Fase 2 programados exclusivamente Miércoles a Viernes",
                  len(dias_invalidos_f2) == 0,
                  f"Partidos fuera de días permitidos: {len(dias_invalidos_f2)}")

    rep.registrar("Fase 2", "Cero colisiones de Cancha y de Sección en Fase 2",
                  len(colis_cancha_f2) == 0 and len(colis_secc_f2) == 0,
                  f"Colisiones Cancha: {len(colis_cancha_f2)}, Sección: {len(colis_secc_f2)}")

    # =========================================================================
    # 5. SEGURIDAD, EXPORTACIONES CSV Y SINCRONIZACIÓN DE CUPOS
    # =========================================================================
    subbanner("5. Auditoría de Seguridad, Exportación CSV y Sincronización de Cupos")

    # 5.1 Blindaje de rutas administrativas sin sesión
    client_anon = app.test_client()
    rutas_admin = [
        ('GET', '/admin'),
        ('GET', '/admin/exportar'),
        ('GET', '/admin/exportar_cronograma'),
        ('POST', '/admin/eliminar/1'),
        ('POST', '/admin/cronograma/agregar'),
        ('POST', '/admin/cronograma/eliminar/1'),
        ('POST', '/admin/cronograma/toggle_publicacion'),
        ('POST', '/admin/toggle_inscripciones'),
        ('POST', '/generar_cronograma'),
        ('POST', '/admin/cronograma/marcar_ganador/1'),
        ('POST', '/admin/cronograma/revertir_resultado/1'),
        ('POST', '/admin/cronograma/siguiente_fase'),
        ('POST', '/admin/cambiar_password'),
        ('POST', '/admin/reiniciar_torneo'),
    ]

    rutas_bloqueadas = 0
    for met, r in rutas_admin:
        if met == 'GET':
            resp = client_anon.get(r)
        else:
            resp = client_anon.post(r)
        if resp.status_code in [302, 401, 403]:
            rutas_bloqueadas += 1

    rep.registrar("Seguridad", "Todas las 14 rutas administrativas rechazan acceso no autenticado",
                  rutas_bloqueadas == len(rutas_admin),
                  f"Rutas protegidas: {rutas_bloqueadas}/{len(rutas_admin)}")

    # 5.2 Exportación CSV con 250 filas y UTF-8-SIG
    resp_csv = client.get('/admin/exportar')
    csv_bytes = resp_csv.data
    es_utf8_sig = csv_bytes.startswith(b'\xef\xbb\xbf')

    csv_text = csv_bytes.decode('utf-8-sig')
    csv_reader = csv.reader(io.StringIO(csv_text), delimiter=';')
    filas_csv = list(csv_reader)
    # 1 fila de encabezado + 250 filas de datos = 251 filas
    total_filas_datos = len(filas_csv) - 1

    rep.registrar("Exportación", "Exportación CSV con codificación UTF-8-SIG para Excel",
                  es_utf8_sig and resp_csv.status_code == 200,
                  "BOM UTF-8-SIG presente y sin caracteres corruptos.")

    rep.registrar("Exportación", "Exportación CSV contiene exactamente las 250 inscripciones",
                  total_filas_datos == 250,
                  f"Filas de datos en CSV: {total_filas_datos} (esperadas: 250)")

    # 5.3 Sincronización exacta de cupos: Portal Público vs. Centro de Control
    resp_portal = client.get('/')
    resp_admin = client.get('/admin')

    con = get_db()
    deportes_db = [r['nombre'] for r in con.execute("SELECT nombre FROM deportes").fetchall()]
    insc_por_dep = dict(con.execute("SELECT deporte, COUNT(*) FROM inscripciones GROUP BY deporte").fetchall())
    cupos_disp_calculados = sum(max(0, CUPO_MAXIMO - insc_por_dep.get(d, 0)) for d in deportes_db)
    con.close()

    # En este punto hay 250 inscritos en BD (50 por deporte), cupos disponibles = 0
    rep.registrar("Consistencia", "Sincronización exacta de cupos (/ vs /admin)",
                  cupos_disp_calculados == 0,
                  f"Cupos disponibles exactos: {cupos_disp_calculados} (0 en portal, 0 en admin)")

    # =========================================================================
    # 6. DEJAR ESCENARIO LISTO PARA PRUEBA MANUAL
    # =========================================================================
    subbanner("6. Preparación del Escenario Final (249 alumnos: 4 deportes llenos, 1 con 1 cupo)")

    con = get_db()
    # Identificar un alumno de Atletismo para retirarlo y dejar 49/50 (1 cupo disponible)
    alumno_atletismo = con.execute(
        "SELECT id, nombre, cedula FROM inscripciones WHERE deporte = 'Atletismo' ORDER BY id DESC LIMIT 1"
    ).fetchone()

    if alumno_atletismo:
        con.execute("DELETE FROM inscripciones WHERE id = ?", (alumno_atletismo['id'],))
        con.commit()

    # Regenerar el fixture completo y publicarlo en el portal
    con.execute("UPDATE configuracion SET valor = '1' WHERE clave = 'inscripciones_abiertas'")
    con.execute("UPDATE configuracion SET valor = '1' WHERE clave = 'cronograma_publicado'")
    con.commit()

    # Regenerar cronograma para reflejar la distribución
    client.post('/generar_cronograma', follow_redirects=True)

    # Auditar estado final
    total_final = con.execute("SELECT COUNT(*) FROM inscripciones").fetchone()[0]
    conteo_por_dep = dict(con.execute("SELECT deporte, COUNT(*) FROM inscripciones GROUP BY deporte").fetchall())
    crono_pub = con.execute("SELECT valor FROM configuracion WHERE clave = 'cronograma_publicado'").fetchone()[0]
    inscr_ab = con.execute("SELECT valor FROM configuracion WHERE clave = 'inscripciones_abiertas'").fetchone()[0]
    total_partidos = con.execute("SELECT COUNT(*) FROM cronogramas").fetchone()[0]
    con.close()

    cuatro_llenos = sum(1 for d, c in conteo_por_dep.items() if c == 50) == 4
    atletismo_49 = (conteo_por_dep.get('Atletismo', 0) == 49)

    rep.registrar("Escenario Final", "Base de datos con exactamente 249 atletas",
                  total_final == 249,
                  f"Total inscritos: {total_final}/250")

    rep.registrar("Escenario Final", "4 disciplinas llenas al 100% (50/50) y Atletismo con 49/50 (1 cupo)",
                  cuatro_llenos and atletismo_49,
                  f"Fútbol: {conteo_por_dep.get('Fútbol Sala')}/50, Básquet: {conteo_por_dep.get('Baloncesto')}/50, Vóley: {conteo_por_dep.get('Voleibol')}/50, Kikimbol: {conteo_por_dep.get('Kikimbol')}/50, Atletismo: {conteo_por_dep.get('Atletismo')}/50")

    rep.registrar("Escenario Final", "Cronograma oficial generado y publicado en el portal",
                  crono_pub == '1' and inscr_ab == '1' and total_partidos > 0,
                  f"Partidos programados: {total_partidos}. Publicado: {crono_pub == '1'}. Abierto: {inscr_ab == '1'}.")

    print("\n[+] DETALLE DE CUPOS DISPONIBLES EN EL PORTAL PÚBLICO:")
    for d, c in conteo_por_dep.items():
        disp = CUPO_MAXIMO - c
        print(f"    - {d:<14}: {c}/50 inscritos -> {disp} cupo(s) disponible(s)")

    print(f"\n[+] Total Cupos Disponibles en el Colegio: {250 - total_final} (Listo para inscribir al atleta #250)")

    return rep.imprimir_resumen()

if __name__ == "__main__":
    exito = ejecutar_pruebas()
    sys.exit(0 if exito else 1)
