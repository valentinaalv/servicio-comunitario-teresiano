import sqlite3
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'semana_deportiva.db')

def crear_base_de_datos():
    conexion = sqlite3.connect(DB_PATH)
    cursor = conexion.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")

    # Tabla de inscripciones con restricción UNIQUE(cedula, deporte)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS inscripciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cedula TEXT NOT NULL,
            nivel TEXT NOT NULL,
            deporte TEXT NOT NULL,
            fecha TEXT DEFAULT '',
            UNIQUE(cedula, deporte)
        )
    ''')

    # Tabla: Deportes (Catálogo) con nombre UNIQUE
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS deportes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    ''')

    # Tabla: Niveles/Grados (Catálogo) con nombre UNIQUE
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS niveles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    ''')

    # Tabla: Usuarios (Panel Admin)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')

    # Tabla: Cronogramas / Partidos de la Semana Deportiva
    cursor.execute('''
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
    ''')

    # Tabla: Configuración del Sistema
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS configuracion (
            clave TEXT PRIMARY KEY,
            valor TEXT
        )
    ''')
    cursor.execute("INSERT OR IGNORE INTO configuracion (clave, valor) VALUES ('cronograma_publicado', '0')")
    cursor.execute("INSERT OR IGNORE INTO configuracion (clave, valor) VALUES ('inscripciones_abiertas', '1')")

    # Migraciones en caliente si la tabla cronogramas ya existía
    cursor.execute("PRAGMA table_info(cronogramas)")
    columnas = [info[1] for info in cursor.fetchall()]
    if 'ganador' not in columnas:
        cursor.execute("ALTER TABLE cronogramas ADD COLUMN ganador TEXT DEFAULT ''")
    if 'fase' not in columnas:
        cursor.execute("ALTER TABLE cronogramas ADD COLUMN fase TEXT DEFAULT 'Fase 1'")
    if 'etapa' not in columnas:
        cursor.execute("ALTER TABLE cronogramas ADD COLUMN etapa TEXT DEFAULT ''")

    # Índices únicos para blindar catálogos y evitar duplicados
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_deportes_nombre ON deportes(nombre)")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_niveles_nombre ON niveles(nombre)")
    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_inscripcion_cedula_deporte ON inscripciones(cedula, deporte)")

    conexion.commit()
    conexion.close()
    print("¡Base de datos actualizada con todas las tablas, restricciones y columnas necesarias!")

if __name__ == '__main__':
    crear_base_de_datos()
