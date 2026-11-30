"""
limpiar_bd.py
=============
Script de preparación para Entrega Final / Puesta en Producción.
Limpia todos los datos de prueba (inscripciones y cronogramas simulados),
resetea los contadores autonuméricos y deja la base de datos impecable,
con sus catálogos oficiales y el usuario administrativo listo para la entrega al Colegio.
"""

import sqlite3
import os
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'semana_deportiva.db')

DEPORTES_OFICIALES = [
    'Fútbol Sala',
    'Baloncesto',
    'Voleibol',
    'Kikimbol',
    'Atletismo'
]

NIVELES_OFICIALES = [
    '1er Grado A', '1er Grado B',
    '2do Grado A', '2do Grado B',
    '3er Grado A', '3er Grado B',
    '4to Grado A', '4to Grado B',
    '5to Grado A', '5to Grado B',
    '6to Grado A', '6to Grado B',
    '1er Año A', '1er Año B',
    '2do Año A', '2do Año B',
    '3er Año A', '3er Año B',
    '4to Año A', '4to Año B',
    '5to Año A', '5to Año B'
]

def limpiar_base_de_datos(confirmar=True):
    if confirmar:
        print("=" * 65)
        print("  REINICIO DE BASE DE DATOS — ENTREGA FINAL COLEGIO LA CASTELLANA")
        print("=" * 65)

    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("PRAGMA foreign_keys = ON")

    # 1. Asegurar tablas requeridas
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS deportes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS niveles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    """)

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

    # 2. Limpieza de datos transaccionales
    print("-> Eliminando registros de inscripciones y cronogramas de prueba...")
    cur.execute("DELETE FROM inscripciones")
    cur.execute("DELETE FROM cronogramas")

    # 3. Reinicio de secuencias autoincrementales
    cur.execute("DELETE FROM sqlite_sequence WHERE name IN ('inscripciones', 'cronogramas')")

    # 4. Configuración inicial de producción
    print("-> Restableciendo configuración inicial (Borrador Privado, Inscripciones Abiertas)...")
    cur.execute("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES ('cronograma_publicado', '0')")
    cur.execute("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES ('inscripciones_abiertas', '1')")

    # 5. Catálogos oficiales y blindaje contra duplicados
    print("-> Verificando catálogo de deportes y niveles oficiales...")
    cur.execute("DELETE FROM deportes WHERE id NOT IN (SELECT MIN(id) FROM deportes GROUP BY nombre)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_deportes_nombre ON deportes(nombre)")
    for dep in DEPORTES_OFICIALES:
        cur.execute("INSERT OR IGNORE INTO deportes (nombre) VALUES (?)", (dep,))

    cur.execute("DELETE FROM niveles WHERE id NOT IN (SELECT MIN(id) FROM niveles GROUP BY nombre)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_niveles_nombre ON niveles(nombre)")
    for niv in NIVELES_OFICIALES:
        cur.execute("INSERT OR IGNORE INTO niveles (nombre) VALUES (?)", (niv,))

    # 6. Cuenta de Administrador Oficial con contraseña cifrada
    admin_pw_hash = generate_password_hash("1234")
    cur.execute("INSERT OR REPLACE INTO usuarios (username, password) VALUES (?, ?)", ("admin", admin_pw_hash))

    con.commit()
    con.close()

    # Compactar archivo de base de datos
    con_vac = sqlite3.connect(DB_PATH)
    con_vac.execute("VACUUM")
    con_vac.close()

    print("=" * 65)
    print(" ¡Base de datos reiniciada con éxito y lista para la Entrega Final!")
    print(" - Inscripciones: 0 (lista para inscripciones de los alumnos)")
    print(" - Cronograma: 0 partidos (listo para autogenerar o armar)")
    print(" - Modo Visibilidad: 'Borrador Privado' (0)")
    print(" - Modo Inscripciones: 'Abiertas' (1)")
    print(" - Usuario Administrador: 'admin' (password cifrado con hash)")
    print("=" * 65)

if __name__ == "__main__":
    limpiar_base_de_datos()
