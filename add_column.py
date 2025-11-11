from sqlalchemy import text
from app import app, db  # Ajusta import si tu app.py está en otro módulo o carpeta

with app.app_context():
    try:
        db.engine.execute(text('ALTER TABLE user ADD COLUMN profile_picture VARCHAR(255) DEFAULT "default_profile.png"'))
        print("Columna profile_picture añadida correctamente.")
    except Exception as e:
        print("Posiblemente la columna ya existe o hubo un error:", e)
