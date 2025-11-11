# create_admin.py
import getpass
from werkzeug.security import generate_password_hash
from extensions import db
from models import User
from app import create_app

app = create_app()

def main():
    nickname = input("👉 Nickname del admin a crear/elevar: ").strip()
    if not nickname:
        print("❌ Nickname vacío. Abortando.")
        return

    password = getpass.getpass("🔒 Contraseña (se ocultará mientras escribes): ").strip()
    if not password:
        print("❌ Contraseña vacía. Abortando.")
        return

    with app.app_context():
        u = User.query.filter_by(nickname=nickname).first()
        if u:
            u.is_admin = True
            u.password = generate_password_hash(password)
            db.session.commit()
            print(f"✅ Usuario '{nickname}' actualizado como admin con nueva contraseña.")
        else:
            u = User(nickname=nickname, password=generate_password_hash(password), is_admin=True)
            db.session.add(u)
            db.session.commit()
            print(f"✅ Usuario '{nickname}' creado y marcado como admin.")

if __name__ == "__main__":
    main()

