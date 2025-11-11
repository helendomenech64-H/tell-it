from sqlalchemy import text
from app import app, db  # Asegúrate que 'app' y 'db' están accesibles desde aquí

with app.app_context():
    conn = db.engine.connect()
    conn.execute(text("ALTER TABLE user RENAME TO user_old;"))
    conn.execute(text("""
    CREATE TABLE user (
        id INTEGER NOT NULL PRIMARY KEY,
        nickname VARCHAR(32) UNIQUE NOT NULL,
        password VARCHAR(128) NOT NULL,
        profile_picture VARCHAR(255) DEFAULT 'default_profile.png'
    );
    """))
    conn.execute(text("""
    INSERT INTO user (id, nickname, password, profile_picture)
    SELECT id, nickname, password, 'default_profile.png' FROM user_old;
    """))
    conn.execute(text("DROP TABLE user_old;"))
    conn.close()
    print("Tabla user actualizada con nuevo campo profile_picture correctamente.")
