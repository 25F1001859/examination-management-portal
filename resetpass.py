from getpass import getpass
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User

app = create_app()

with app.app_context():
    admin = User.query.filter_by(role="admin").first()

    admin.password = generate_password_hash(getpass("New admin password: "))

    db.session.commit()

    print("Admin password updated successfully!")
