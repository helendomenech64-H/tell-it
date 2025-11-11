from app import db, app as create_app

with app.app_context():
    db.create_all()
    print("Tablas creadas correctamente.")
