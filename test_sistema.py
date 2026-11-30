"""
test_sistema.py
===============
Suite de Pruebas Automatizadas y Stress Testing para el Sistema
de la Semana Deportiva del Colegio Teresiano La Castellana.
Ejecuta validaciones exhaustivas sobre base de datos, seguridad,
casos borde de formularios, anti-colisiones de cronogramas y avance de fases.
"""

import sqlite3
import unittest
import threading
from werkzeug.security import check_password_hash, generate_password_hash
from app import app, hora_a_minutos, clasificar_etapa, validar_franja_etapa, hay_conflicto_partido, DB_PATH, CUPO_MAXIMO

class TestSistemaDeportivo(unittest.TestCase):

    def setUp(self):
        app.config['TESTING'] = True
        app.config['SECRET_KEY'] = 'test_secret_key_12345'
        self.client = app.test_client()

        # Usar la base de datos de pruebas
        self.con = sqlite3.connect(DB_PATH, timeout=30)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.execute("PRAGMA journal_mode = WAL")

    def tearDown(self):
        self.con.close()

    # ========================================================
    # 1. PRUEBAS DE BASE DE DATOS Y SEGURIDAD DE CREDENCIALES
    # ========================================================
    def test_01_password_hashing(self):
        """Verifica que la contraseña del usuario administrador esté cifrada con hash."""
        user = self.con.execute("SELECT * FROM usuarios WHERE username = 'admin'").fetchone()
        self.assertIsNotNone(user, "El usuario admin debe existir.")
        stored_pw = user['password']
        self.assertTrue(
            stored_pw.startswith(('pbkdf2:', 'scrypt:', 'argon2:')),
            f"La contraseña debe estar hasheada con algoritmo seguro. Valor: {stored_pw[:15]}..."
        )
        self.assertTrue(check_password_hash(stored_pw, "1234"), "El hash debe validar la clave correcta.")

    def test_02_foreign_keys_and_tables(self):
        """Verifica que todas las tablas existan y las llaves foráneas estén habilitadas."""
        fk_status = self.con.execute("PRAGMA foreign_keys").fetchone()[0]
        self.assertEqual(fk_status, 1, "PRAGMA foreign_keys debe estar activado (=1).")

        tablas = [r[0] for r in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        tablas_esperadas = ['inscripciones', 'deportes', 'niveles', 'usuarios', 'cronogramas', 'configuracion']
        for t in tablas_esperadas:
            self.assertIn(t, tablas, f"La tabla '{t}' debe existir en el esquema.")

    # ========================================================
    # 2. PRUEBAS DE VALIDACIÓN DE FORMULARIOS Y CASOS BORDE
    # ========================================================
    def test_03_validacion_cedula_invalida(self):
        """Rechaza cédulas con letras, símbolos o longitud inválida."""
        resp = self.client.post('/registrar', data={
            'nombre': 'Carlos Perez',
            'cedula': 'ABC12345',
            'nivel': '1er Grado A',
            'deporte': 'Baloncesto'
        }, follow_redirects=True)
        self.assertIn(b"debe contener entre 5 y 12", resp.data)

    def test_04_validacion_nombre_invalido(self):
        """Rechaza nombres con menos de 3 caracteres o con números/caracteres extraños."""
        resp = self.client.post('/registrar', data={
            'nombre': 'A1',
            'cedula': '33999111',
            'nivel': '1er Grado A',
            'deporte': 'Baloncesto'
        }, follow_redirects=True)
        self.assertTrue(b"entre 3 y 80" in resp.data or b"solo debe contener letras" in resp.data)

    def test_05_rechazo_duplicado_misma_disciplina(self):
        """Rechaza que un alumno se inscriba dos veces en el mismo deporte."""
        cedula_test = "34567890"
        self.con.execute("DELETE FROM inscripciones WHERE cedula = ?", (cedula_test,))
        # Garantizar cupo suficiente eliminando registros previos si está cerca del límite
        self.con.execute("DELETE FROM inscripciones WHERE id IN (SELECT id FROM inscripciones WHERE deporte = 'Atletismo' LIMIT 15)")
        self.con.commit()

        # Primera inscripción
        resp1 = self.client.post('/registrar', data={
            'nombre': 'Estudiante Prueba Duplicado',
            'cedula': cedula_test,
            'nivel': '2do Grado A',
            'deporte': 'Atletismo'
        }, follow_redirects=True)
        self.assertTrue(b"exitosa" in resp1.data or b"registrado" in resp1.data)

        # Intento de duplicado
        resp_dup = self.client.post('/registrar', data={
            'nombre': 'Estudiante Prueba Duplicado',
            'cedula': cedula_test,
            'nivel': '2do Grado A',
            'deporte': 'Atletismo'
        }, follow_redirects=True)
        self.assertIn(b"ya posee una", resp_dup.data)

        # Limpiar registro de prueba para no dejar residuos en la base de datos
        self.con.execute("DELETE FROM inscripciones WHERE cedula = ?", (cedula_test,))
        self.con.commit()

    def test_06_bloqueo_inscripciones_cerradas(self):
        """Si las inscripciones están cerradas por el admin, no permite registrarse."""
        self.con.execute("UPDATE configuracion SET valor = '0' WHERE clave = 'inscripciones_abiertas'")
        self.con.commit()

        resp = self.client.post('/registrar', data={
            'nombre': 'Estudiante Fuera De Tiempo',
            'cedula': '35999888',
            'nivel': '3er Grado A',
            'deporte': 'Fútbol Sala'
        }, follow_redirects=True)
        self.assertIn(b"cerrado", resp.data)

        # Restaurar estado abierto
        self.con.execute("UPDATE configuracion SET valor = '1' WHERE clave = 'inscripciones_abiertas'")
        self.con.commit()

    # ========================================================
    # 3. PRUEBAS DEL ALGORITMO DE CRONOGRAMAS Y 0 COLISIONES
    # ========================================================
    def test_07_franjas_horarias_estrictas(self):
        """Verifica que los juegos de Primaria y Bachillerato respeten su franja exclusiva."""
        # Primaria: 7:45 AM (465 min) - 10:30 AM (630 min)
        self.assertTrue(validar_franja_etapa('Primaria', '07:45 AM', '08:40 AM'))
        self.assertTrue(validar_franja_etapa('Primaria', '09:35 AM', '10:30 AM'))
        self.assertFalse(validar_franja_etapa('Primaria', '11:00 AM', '11:55 AM'), "Primaria no puede jugar a las 11:00 AM")

        # Bachillerato: 11:00 AM (660 min) - 01:45 PM (825 min)
        self.assertTrue(validar_franja_etapa('Bachillerato', '11:00 AM', '11:55 AM'))
        self.assertTrue(validar_franja_etapa('Bachillerato', '12:50 PM', '01:45 PM'))
        self.assertFalse(validar_franja_etapa('Bachillerato', '07:45 AM', '08:40 AM'), "Bachillerato no puede jugar a las 07:45 AM")

    def test_08_cero_colisiones_en_cronograma(self):
        """
        Genera el fixture completo y audita minuciosamente que no existan:
        - Dos partidos en la misma cancha a la misma hora y día.
        - Dos partidos con la misma sección/año a la misma hora y día.
        """
        # Asegurar que existan inscripciones para generar el cronograma
        total_insc = self.con.execute("SELECT COUNT(*) FROM inscripciones").fetchone()[0]
        if total_insc < 10:
            from seed_test_data import poblar_datos_masivos
            poblar_datos_masivos()

        # Iniciar sesión como admin
        with self.client.session_transaction() as sess:
            sess['admin'] = True
            sess['username'] = 'admin'

        # Generar fixture
        resp_gen = self.client.post('/generar_cronograma', follow_redirects=True)
        self.assertEqual(resp_gen.status_code, 200)

        # Consultar partidos generados
        partidos = self.con.execute("SELECT * FROM cronogramas").fetchall()
        self.assertGreater(len(partidos), 0, "Debe haberse generado al menos un partido.")

        # Verificar 0 colisiones de Cancha y Grupo
        reservas_cancha = set()
        reservas_grupo = set()

        for p in partidos:
            dia = p['dia']
            cancha = p['cancha']
            h_ini = p['hora_inicio']
            enf = p['enfrentamiento']

            # 1. Colisión de cancha
            slot_cancha = (dia, cancha, h_ini)
            self.assertNotIn(
                slot_cancha, reservas_cancha,
                f"COLISIÓN DE CANCHA DETECTADA: {cancha} tiene doble partido el {dia} a las {h_ini}"
            )
            reservas_cancha.add(slot_cancha)

            # 2. Colisión de grupos
            equipos = [e.strip() for e in enf.split(' vs ')] if ' vs ' in enf else [enf]
            for eq in equipos:
                slot_grupo = (dia, eq, h_ini)
                self.assertNotIn(
                    slot_grupo, reservas_grupo,
                    f"COLISIÓN DE GRUPO DETECTADA: '{eq}' tiene doble juego el {dia} a las {h_ini}"
                )
                reservas_grupo.add(slot_grupo)

            # 3. Franja por etapa
            etapa = p['etapa']
            self.assertTrue(
                validar_franja_etapa(etapa, p['hora_inicio'], p['hora_fin']),
                f"Violación de franja horaria para {etapa}: {p['hora_inicio']} - {p['hora_fin']}"
            )

    # ========================================================
    # 4. PRUEBAS DE AVANCE DE FASES Y SELECCIÓN DE GANADORES
    # ========================================================
    def test_09_flujo_ganador_y_siguiente_fase(self):
        """Verifica marcar ganadores vía AJAX/POST y avance a Fase 2 (Miércoles-Viernes)."""
        with self.client.session_transaction() as sess:
            sess['admin'] = True
            sess['username'] = 'admin'

        partidos_fase_1 = self.con.execute(
            "SELECT * FROM cronogramas WHERE fase = 'Fase 1' AND disciplina = 'Baloncesto'"
        ).fetchall()

        if partidos_fase_1:
            for p in partidos_fase_1:
                equipos = p['enfrentamiento'].split(' vs ')
                ganador = equipos[0].strip() if len(equipos) >= 1 else "Equipo Ganador"
                resp = self.client.post(
                    f"/admin/cronograma/marcar_ganador/{p['id']}",
                    data={'ganador': ganador},
                    headers={'X-Requested-With': 'XMLHttpRequest'}
                )
                self.assertEqual(resp.status_code, 200)

            # Generar Siguiente Ronda
            resp_sig = self.client.post('/admin/cronograma/siguiente_fase', follow_redirects=True)
            self.assertEqual(resp_sig.status_code, 200)

            # Verificar que los nuevos cruces sean Miércoles, Jueves o Viernes
            partidos_fase_2 = self.con.execute(
                "SELECT * FROM cronogramas WHERE fase LIKE 'Fase 2%'"
            ).fetchall()
            for p2 in partidos_fase_2:
                self.assertIn(
                    p2['dia'], ['Miércoles', 'Jueves', 'Viernes'],
                    f"La Fase 2 debe disputarse entre Miércoles y Viernes. Programado el: {p2['dia']}"
                )

    # ========================================================
    # 5. CONTROL DE VISIBILIDAD (BORRADOR VS PÚBLICO)
    # ========================================================
    def test_10_modo_borrador_no_expone_datos(self):
        """En modo Borrador Privado, el portal público no debe transmitir datos de partidos."""
        self.con.execute("UPDATE configuracion SET valor = '0' WHERE clave = 'cronograma_publicado'")
        self.con.commit()

        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Horario en estructuraci", resp.data)
        # Asegurar que no se envían celdas con partidos en el HTML
        self.assertNotIn(b"vs", resp.data.split(b'vista-cronograma')[-1])

    # ========================================================
    # 6. SEGURIDAD Y CONTROL DE RUTAS
    # ========================================================
    def test_11_seguridad_rutas_administrativas(self):
        """Rutas admin no son accesibles sin login y rechazan métodos GET destructivos."""
        # Intento de entrar al admin sin sesión
        resp_admin = self.client.get('/admin')
        self.assertEqual(resp_admin.status_code, 302)
        self.assertTrue(resp_admin.headers['Location'].endswith('/login'))

        # Intento de GET a rutas destructivas
        resp_get_eliminar = self.client.get('/admin/eliminar/1')
        self.assertEqual(resp_get_eliminar.status_code, 405, "GET en /admin/eliminar debe devolver 405 Method Not Allowed")

        resp_get_gen = self.client.get('/generar_cronograma')
        self.assertEqual(resp_get_gen.status_code, 405, "GET en /generar_cronograma debe devolver 405 Method Not Allowed")

    # ========================================================
    # 7. MANEJO LIMPIO DE ERRORES (404)
    # ========================================================
    def test_12_pagina_error_404(self):
        """Ruta inexistente muestra la página de error personalizada institucional 404."""
        resp = self.client.get('/ruta_totalmente_inexistente_12345')
        self.assertEqual(resp.status_code, 404)
        self.assertIn(b"P\xc3\xa1gina no encontrada", resp.data)
        self.assertIn(b"U.E.P. Teresiano La Castellana", resp.data)

    # ========================================================
    # 8. LIMPIEZA DE CÉDULAS Y PREVENCIÓN DE XSS
    # ========================================================
    def test_13_limpieza_cedula_formatos_variados(self):
        """Verifica que cédulas con prefijos V-, E-, puntos, guiones o espacios se limpien y registren."""
        formatos_test = [
            ("V-36.111.222", "36111222"),
            ("E-36.333.444", "36333444"),
            ("36 555 666", "36555666"),
            ("36-777-888", "36777888")
        ]
        for ced_raw, ced_esperada in formatos_test:
            self.con.execute("DELETE FROM inscripciones WHERE cedula = ?", (ced_esperada,))
            self.con.commit()
            resp = self.client.post('/registrar', data={
                'nombre': 'Atleta Formato Test',
                'cedula': ced_raw,
                'nivel': '1er Grado A',
                'deporte': 'Kikimbol'
            }, follow_redirects=True)
            self.assertTrue(b"exitosa" in resp.data or b"registrado" in resp.data)

            # Verificar en base de datos que se guardó normalizada y limpia
            fila = self.con.execute("SELECT cedula FROM inscripciones WHERE cedula = ?", (ced_esperada,)).fetchone()
            self.assertIsNotNone(fila, f"La cédula {ced_raw} debió guardarse limpia como {ced_esperada}")
            self.assertEqual(fila['cedula'], ced_esperada)

            # Limpiar
            self.con.execute("DELETE FROM inscripciones WHERE cedula = ?", (ced_esperada,))
            self.con.commit()

    def test_14_proteccion_xss_y_caracteres_especiales(self):
        """Rechaza nombres con etiquetas HTML, scripts o caracteres peligrosos."""
        nombres_peligrosos = [
            "<script>alert(1)</script>",
            "Estudiante <img src=x onerror=alert(1)>",
            "Juan Perez 123",
            "Carlos @#$%^"
        ]
        for nom in nombres_peligrosos:
            resp = self.client.post('/registrar', data={
                'nombre': nom,
                'cedula': '37123456',
                'nivel': '2do Grado A',
                'deporte': 'Voleibol'
            }, follow_redirects=True)
            self.assertTrue(
                b"solo debe contener letras" in resp.data or b"caracteres" in resp.data,
                f"El nombre '{nom}' debió ser rechazado por validación de seguridad."
            )

    # ========================================================
    # 9. SEGURIDAD DE RUTAS DE ADMINISTRACIÓN Y CAMBIO DE PASSWORD
    # ========================================================
    def test_15_seguridad_nuevas_rutas_admin(self):
        """Rutas /admin/cambiar_password y /admin/reiniciar_torneo no permiten acceso sin sesión."""
        resp_pw = self.client.post('/admin/cambiar_password', data={
            'password_actual': '1234',
            'password_nueva': 'nueva123',
            'password_confirmar': 'nueva123'
        })
        self.assertEqual(resp_pw.status_code, 302)
        self.assertTrue(resp_pw.headers['Location'].endswith('/login'))

        resp_reset = self.client.post('/admin/reiniciar_torneo', data={
            'confirmacion': 'REINICIAR'
        })
        self.assertEqual(resp_reset.status_code, 302)
        self.assertTrue(resp_reset.headers['Location'].endswith('/login'))

    def test_16_flujo_cambio_password_docente(self):
        """Verifica el cambio de contraseña administrativa con validación de clave actual."""
        with self.client.session_transaction() as sess:
            sess['admin'] = True
            sess['username'] = 'admin'

        # 1. Intento con clave actual errónea
        resp_err = self.client.post('/admin/cambiar_password', data={
            'password_actual': 'clave_totalmente_falsa_999',
            'password_nueva': 'nuevaClave2026',
            'password_confirmar': 'nuevaClave2026'
        }, follow_redirects=True)
        self.assertIn(b"incorrecta", resp_err.data)

        # 2. Intento con contraseñas que no coinciden
        resp_diff = self.client.post('/admin/cambiar_password', data={
            'password_actual': '1234',
            'password_nueva': 'claveA123',
            'password_confirmar': 'claveB456'
        }, follow_redirects=True)
        self.assertIn(b"no coinciden", resp_diff.data)

        # 3. Cambio exitoso
        resp_ok = self.client.post('/admin/cambiar_password', data={
            'password_actual': '1234',
            'password_nueva': 'segura2026',
            'password_confirmar': 'segura2026'
        }, follow_redirects=True)
        self.assertIn(b"actualizada correctamente", resp_ok.data)

        # 4. Verificar que el hash se actualizó
        user = self.con.execute("SELECT password FROM usuarios WHERE username = 'admin'").fetchone()
        self.assertTrue(check_password_hash(user['password'], 'segura2026'))

        # Restaurar contraseña original para no afectar otras pruebas
        restored_hash = generate_password_hash('1234')
        self.con.execute("UPDATE usuarios SET password = ? WHERE username = 'admin'", (restored_hash,))
        self.con.commit()

    # ========================================================
    # 10. ESTRÉS CONCURRENTE SIN SOBRECUPOS NI BLOQUEO SQLITE
    # ========================================================
    def test_17_estres_concurrente_sin_sobrecupo_ni_bloqueo(self):
        """
        Simula 35 peticiones simultáneas en múltiples hilos compitiendo por los últimos 5 cupos.
        Verifica que no ocurra 'database is locked' y que NUNCA se exceda el CUPO_MAXIMO.
        """
        deporte_test = 'Baloncesto'

        # Dejar exactamente 45 inscritos para que queden solo 5 cupos (CUPO_MAXIMO = 50)
        self.con.execute("DELETE FROM inscripciones WHERE deporte = ?", (deporte_test,))
        for i in range(45):
            self.con.execute(
                "INSERT INTO inscripciones (nombre, cedula, nivel, deporte, fecha) VALUES (?,?,?,?,?)",
                (f"Atleta Base {i}", f"380000{i:02d}", "3er Grado A", deporte_test, "2026-11-20 09:00")
            )
        self.con.commit()

        # Lanzar 35 hilos simultáneos
        num_hilos = 35
        resultados = []
        errores_lock = []

        def simular_inscripcion(indice):
            cedula_hilo = f"39000{indice:03d}"
            # Usar letras en lugar de números para cumplir la validación de solo letras
            sufijo_letras = f"{chr(65 + (indice // 26))}{chr(65 + (indice % 26))}"
            try:
                # Cada hilo usa el cliente de pruebas de Flask
                resp = self.client.post('/registrar', data={
                    'nombre': f'Atleta Concurrente {sufijo_letras}',
                    'cedula': cedula_hilo,
                    'nivel': '4to Grado B',
                    'deporte': deporte_test
                }, follow_redirects=True)
                resultados.append(resp.status_code)
                if b"database is locked" in resp.data:
                    errores_lock.append(True)
            except Exception as e:
                if "locked" in str(e).lower():
                    errores_lock.append(True)

        hilos = [threading.Thread(target=simular_inscripcion, args=(i,)) for i in range(num_hilos)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        # Verificaciones
        self.assertEqual(len(errores_lock), 0, "No debe haber errores de 'database is locked' bajo concurrencia.")
        total_final = self.con.execute(
            "SELECT COUNT(*) FROM inscripciones WHERE deporte = ?", (deporte_test,)
        ).fetchone()[0]

        self.assertEqual(
            total_final, CUPO_MAXIMO,
            f"El total final debe ser exactamente el CUPO_MAXIMO ({CUPO_MAXIMO}), pero fue {total_final}."
        )

        # Limpiar atletas de la prueba de concurrencia
        self.con.execute("DELETE FROM inscripciones WHERE deporte = ?", (deporte_test,))
        self.con.commit()

    # ========================================================
    # 11. FLUJO COMPLETO DE REINICIO ANUAL DEL TORNEO
    # ========================================================
    def test_18_flujo_reinicio_anual_torneo(self):
        """
        Verifica el reinicio para nueva edición:
        - Exige palabra clave REINICIAR (rechaza cualquier otra palabra).
        - Elimina inscripciones y cronogramas.
        - Conserva intactos los 5 deportes, los 22 niveles y el usuario admin.
        - Restablece 250 cupos disponibles, inscripciones abiertas y cronograma en borrador.
        """
        with self.client.session_transaction() as sess:
            sess['admin'] = True
            sess['username'] = 'admin'

        # 1. Asegurar que existen registros antes del reinicio
        self.con.execute(
            "INSERT INTO inscripciones (nombre, cedula, nivel, deporte, fecha) VALUES ('Atleta Previo', '39999001', '1er Grado A', 'Atletismo', '2026-11-20 08:00')"
        )
        self.con.execute(
            "INSERT INTO cronogramas (disciplina, dia, hora_inicio, hora_fin, enfrentamiento, cancha) VALUES ('Atletismo', 'Lunes', '07:45 AM', '08:40 AM', '1er Grado A vs 1er Grado B', 'Pista de Velocidad')"
        )
        self.con.commit()

        # 2. Intento de reinicio con confirmación incorrecta
        resp_rechazo = self.client.post('/admin/reiniciar_torneo', data={
            'confirmacion': 'BORRAR'
        }, follow_redirects=True)
        self.assertIn(b"exactamente la palabra REINICIAR", resp_rechazo.data)
        self.assertGreater(self.con.execute("SELECT COUNT(*) FROM inscripciones").fetchone()[0], 0)

        # 3. Reinicio legítimo con confirmación exacta
        resp_reinicio = self.client.post('/admin/reiniciar_torneo', data={
            'confirmacion': 'REINICIAR'
        }, follow_redirects=True)
        self.assertIn(b"Sistema reiniciado correctamente", resp_reinicio.data)

        # 4. Validar estado de la base de datos post-reinicio
        total_insc = self.con.execute("SELECT COUNT(*) FROM inscripciones").fetchone()[0]
        total_crono = self.con.execute("SELECT COUNT(*) FROM cronogramas").fetchone()[0]
        total_dep = self.con.execute("SELECT COUNT(*) FROM deportes").fetchone()[0]
        total_niv = self.con.execute("SELECT COUNT(*) FROM niveles").fetchone()[0]
        user_admin = self.con.execute("SELECT * FROM usuarios WHERE username = 'admin'").fetchone()
        inscr_abiertas = self.con.execute("SELECT valor FROM configuracion WHERE clave = 'inscripciones_abiertas'").fetchone()[0]
        crono_publicado = self.con.execute("SELECT valor FROM configuracion WHERE clave = 'cronograma_publicado'").fetchone()[0]

        self.assertEqual(total_insc, 0, "Las inscripciones deben quedar en 0.")
        self.assertEqual(total_crono, 0, "El cronograma debe quedar en 0 partidos.")
        self.assertEqual(total_dep, 5, "Deben conservarse exactamente 5 deportes oficiales.")
        self.assertEqual(total_niv, 22, "Deben conservarse exactamente 22 niveles escolares.")
        self.assertIsNotNone(user_admin, "El usuario 'admin' debe conservarse.")
        self.assertEqual(inscr_abiertas, '1', "Inscripciones deben quedar abiertas (=1).")
        self.assertEqual(crono_publicado, '0', "Cronograma debe quedar en borrador privado (=0).")

def ejecutar_suite():
    suite = unittest.TestLoader().loadTestsFromTestCase(TestSistemaDeportivo)
    runner = unittest.TextTestRunner(verbosity=2)
    return runner.run(suite)

if __name__ == "__main__":
    ejecutar_suite()
