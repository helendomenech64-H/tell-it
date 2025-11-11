import sqlite3

db_path = 'instance/tellit.db'  # Ajusta esta ruta a tu base de datos

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

try:
    cursor.execute("ALTER TABLE post ADD COLUMN club_id INTEGER;")
    print("Columna 'club_id' agregada correctamente.")
except sqlite3.OperationalError as e:
    if "duplicate column name" in str(e):
        print("La columna 'club_id' ya existe.")
    else:
        print("Error:", e)

conn.commit()
conn.close()
