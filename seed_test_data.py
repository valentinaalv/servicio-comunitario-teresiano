"""
seed_test_data.py
=================
Script de generación de datos masivos y estrés (Stress Testing)
para el Sistema de la Semana Deportiva del Colegio Teresiano La Castellana.
Genera más de 150 inscripciones realistas distribuidas en todas las disciplinas
y secciones escolares de Primaria y Bachillerato.
"""

import sqlite3
import random
import os
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'semana_deportiva.db')

NOMBRES = [
    "Alejandro", "Valentina", "Mateo", "Camila", "Santiago", "Sofia", "Diego",
    "Isabella", "Lucas", "Mariana", "Gabriel", "Valeria", "Sebastian", "Gabriela",
    "Luis", "Daniela", "Javier", "Paula", "David", "Ana", "Leonardo", "Victoria",
    "Manuel", "Andrea", "Carlos", "Lucia", "Andres", "Fabiana", "Eduardo", "Natalia",
    "Ricardo", "Elena", "Fernando", "Laura", "Emilio", "Carmen", "Tomas", "Patricia"
]

APELLIDOS = [
    "Rodriguez", "Gomez", "Morales", "Fernandez", "Ramos", "Castillo", "Torres",
    "Pena", "Mendoza", "Herrera", "Rivas", "Castro", "Angeli", "Mendez", "Vargas",
    "Rojas", "Duarte", "Ortiz", "Salazar", "Navarro", "Fuentes", "Romero", "Martinez",
    "Landazabal", "Gil", "Paredes", "Delgado", "Blanco", "Soto", "Contreras"
]

DEPORTES = ['Fútbol Sala', 'Baloncesto', 'Voleibol', 'Kikimbol', 'Atletismo']

NIVELES_PRIMARIA = [
    f"{g} {s}" for g in ['1er Grado', '2do Grado', '3er Grado', '4to Grado', '5to Grado', '6to Grado']
    for s in ['A', 'B']
]

NIVELES_BACHILLERATO = [
    f"{a} {s}" for a in ['1er Año', '2do Año', '3er Año', '4to Año', '5to Año']
    for s in ['A', 'B']
]

TODOS_NIVELES = NIVELES_PRIMARIA + NIVELES_BACHILLERATO

def poblar_datos_masivos():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("PRAGMA foreign_keys = ON")

    print("-> Inicializando tablas y catálogos...")
    # 1. Catálogo de Deportes (Garantizar unicidad estricta)
    cur.execute("CREATE TABLE IF NOT EXISTS deportes (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT UNIQUE NOT NULL)")
    cur.execute("DELETE FROM deportes WHERE id NOT IN (SELECT MIN(id) FROM deportes GROUP BY nombre)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_deportes_nombre ON deportes(nombre)")
    for d in DEPORTES:
        cur.execute("INSERT OR IGNORE INTO deportes (nombre) VALUES (?)", (d,))

    # 2. Catálogo de Niveles (Garantizar unicidad estricta)
    cur.execute("CREATE TABLE IF NOT EXISTS niveles (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT UNIQUE NOT NULL)")
    cur.execute("DELETE FROM niveles WHERE id NOT IN (SELECT MIN(id) FROM niveles GROUP BY nombre)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_niveles_nombre ON niveles(nombre)")
    for n in TODOS_NIVELES:
        cur.execute("INSERT OR IGNORE INTO niveles (nombre) VALUES (?)", (n,))

    # 3. Usuario Administrador con Password Hasheado
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    admin_pw_hash = generate_password_hash("1234")
    cur.execute("INSERT OR REPLACE INTO usuarios (username, password) VALUES (?, ?)", ("admin", admin_pw_hash))

    # 4. Tabla de Inscripciones
    cur.execute("""
        CREATE TABLE IF NOT EXISTS inscripciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cedula TEXT NOT NULL,
            nivel TEXT NOT NULL,
            deporte TEXT NOT NULL,
            fecha TEXT DEFAULT '',
            UNIQUE(cedula, deporte)
        )
    """)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_inscripcion_cedula_deporte ON inscripciones(cedula, deporte)")

    # 5. Tabla de Cronogramas y Configuración
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cronogramas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            disciplina TEXT NOT NULL,
            dia TEXT NOT NULL,
            hora_inicio TEXT NOT NULL,
            hora_fin TEXT NOT NULL,
            enfrentamiento TEXT NOT NULL,
            cancha TEXT NOT NULL,
            estado TEXT DEFAULT 'pendiente',
            ganador TEXT DEFAULT '',
            fase TEXT DEFAULT 'Fase 1',
            etapa TEXT DEFAULT ''
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS configuracion (
            clave TEXT PRIMARY KEY,
            valor TEXT
        )
    """)
    cur.execute("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES ('cronograma_publicado', '1')")
    cur.execute("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES ('inscripciones_abiertas', '1')")

    # Limpiar datos previos de prueba para generar matriz completa y limpia
    cur.execute("DELETE FROM inscripciones")
    cur.execute("DELETE FROM cronogramas")
    cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('inscripciones', 'cronogramas')")

    print("-> Generando matrícula masiva para Primaria y Bachillerato...")
    cedula_base = 32000000
    total_registrados = 0
    CUPO_MAXIMO_INSTITUCIONAL = 50
    # Limitar por disciplina para garantizar que siempre queden cupos disponibles realistas
    MAX_INSCRITOS_POR_DEPORTE = 27
    inscritos_por_deporte = {d: 0 for d in DEPORTES}

    # Garantizar presencia en cada deporte para cada etapa sin sobrepasar cupos
    for nivel in TODOS_NIVELES:
        alumnos_por_seccion = random.randint(5, 7)
        for _ in range(alumnos_por_seccion):
            deportes_disponibles = [d for d in DEPORTES if inscritos_por_deporte[d] < MAX_INSCRITOS_POR_DEPORTE]
            if not deportes_disponibles:
                break
            dep = random.choice(deportes_disponibles)
            cedula_base += 1
            nombre_completo = f"{random.choice(NOMBRES)} {random.choice(APELLIDOS)}"
            fecha = f"2026-11-{random.randint(10, 20):02d} {random.randint(8, 14):02d}:{random.choice(['00', '15', '30', '45'])}"
            try:
                cur.execute(
                    "INSERT INTO inscripciones (nombre, cedula, nivel, deporte, fecha) VALUES (?, ?, ?, ?, ?)",
                    (nombre_completo, str(cedula_base), nivel, dep, fecha)
                )
                inscritos_por_deporte[dep] += 1
                total_registrados += 1
            except sqlite3.IntegrityError:
                pass

    con.commit()
    con.close()
    print(f"¡Éxito! Se registraron {total_registrados} inscripciones en la base de datos.")
    for d, c in inscritos_por_deporte.items():
        print(f"  - {d}: {c} inscritos / {CUPO_MAXIMO_INSTITUCIONAL - c} cupos disponibles")
    print("El sistema cuenta ahora con múltiples secciones por disciplina para un fixture completo.")

if __name__ == "__main__":
    poblar_datos_masivos()
