from datetime import datetime
from flask_login import UserMixin
from extensions import db
from werkzeug.security import generate_password_hash, check_password_hash


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nickname = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    profile_picture = db.Column(db.String(255), default='uploads/default.png')
    theme_color = db.Column(db.String(20), default='light')
    bg_color = db.Column(db.String(20), default='#ffffff')
    font_style = db.Column(db.String(50), default='Arial')
    is_admin = db.Column(db.Boolean, default=False, nullable=False)

    # 🆕 Campos de seguridad
    security_question = db.Column(db.String(255), nullable=True)
    security_answer_hash = db.Column(db.String(255), nullable=True)

    # ✅ Relación limpia con Post
    posts = db.relationship('Post', back_populates='author', lazy=True)

    following = db.relationship('Follow', foreign_keys='Follow.follower_id', backref='follower', lazy='dynamic')
    followers = db.relationship('Follow', foreign_keys='Follow.followed_id', backref='followed', lazy='dynamic')
    clubs = db.relationship('Club', secondary='club_members', back_populates='members')

    # ---------------- MÉTODOS ----------------
    def following_users(self):
        return [f.followed for f in self.following]

    def is_following(self, user):
        return Follow.query.filter_by(follower_id=self.id, followed_id=user.id).first() is not None

    # ---------------- SEGURIDAD EXTRA ----------------
    def set_security_answer(self, answer):
        """Guarda la respuesta cifrada"""
        if answer:
            self.security_answer_hash = generate_password_hash(answer)

    def check_security_answer(self, answer):
        """Verifica la respuesta del usuario"""
        if not self.security_answer_hash:
            return False
        return check_password_hash(self.security_answer_hash, answer)

    def __repr__(self):
        return f'<User {self.nickname}>'


# ------------------ POST ------------------
# ------------------ POST ------------------
# ------------------ POST ------------------
class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20))  # 'song', 'photo', 'text'
    content = db.Column(db.String(500))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    privacy = db.Column(db.String(10), default='public')
    club_id = db.Column(db.Integer, db.ForeignKey('club.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # ✅ Relación correcta con User
    author = db.relationship('User', back_populates='posts')

    # ✅ Relación con Club
    club = db.relationship('Club', backref=db.backref('posts', lazy=True))

    def __repr__(self):
        return f'<Post {self.type} by {self.author.nickname}>'

# ------------------ RELATIONSHIP (Solicitudes de amistad) ------------------
class Relationship(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    companion_from_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    companion_to_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    status = db.Column(db.String(20), default='pending')  # 'pending', 'accepted'

    companion_from = db.relationship('User', foreign_keys=[companion_from_id], backref='sent_requests')
    companion_to = db.relationship('User', foreign_keys=[companion_to_id], backref='received_requests')


# ------------------ TIME CAPSULE ------------------
class TimeCapsule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    unlock_date = db.Column(db.DateTime, nullable=False)
    is_unlocked = db.Column(db.Boolean, default=False)

    user = db.relationship('User', backref=db.backref('time_capsules', lazy=True))


# ------------------ CLUB ------------------
class Club(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    is_public = db.Column(db.Boolean, default=True)

    owner = db.relationship('User', backref=db.backref('owned_clubs', lazy=True))
    members = db.relationship('User', secondary='club_members', back_populates='clubs')


# Tabla intermedia para miembros del club
club_members = db.Table(
    'club_members',
    db.Column('user_id', db.Integer, db.ForeignKey('user.id')),
    db.Column('club_id', db.Integer, db.ForeignKey('club.id'))
)


# ------------------ FOLLOW (Seguimientos / Amigos) ------------------
class Follow(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    follower_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    followed_id = db.Column(db.Integer, db.ForeignKey('user.id'))

    def __repr__(self):
        return f'<Follow {self.follower_id} → {self.followed_id}>'


# ------------------ MESSAGE (Mensajes en clubs) ------------------
class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    club_id = db.Column(db.Integer, db.ForeignKey('club.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('messages', lazy=True))
    club = db.relationship('Club', backref=db.backref('messages', lazy=True))

    def __repr__(self):
        return f'<Message from {self.user.nickname} in club {self.club_id}>'


# ------------------ COMMENTS ------------------
class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)

    user = db.relationship('User', backref='comments', lazy=True)
    post = db.relationship('Post', backref='comments', lazy=True)


# ------------------ NOTIFICATIONS ------------------
class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))  # destinatario
    message = db.Column(db.String(255), nullable=False)
    type = db.Column(db.String(50), default='info')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read = db.Column(db.Boolean, default=False)

    user = db.relationship('User', backref='notifications', lazy=True)

    def mark_as_read(self):
        self.read = True
        db.session.commit()
