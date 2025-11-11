import os
from urllib.parse import urlparse, parse_qs
from functools import wraps
from datetime import datetime

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, jsonify, abort, current_app, session, get_flashed_messages
)
from flask_socketio import SocketIO, join_room, emit
from flask_login import (
    LoginManager, current_user, login_user, logout_user, login_required
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_migrate import Migrate
from sqlalchemy import or_, and_

from extensions import db
from models import (
    User, Post, Relationship, TimeCapsule, Club,
    Follow, Message, Comment
)

# =========================================================
# 🔧 CONFIGURACIÓN INICIAL
# =========================================================
app = Flask(__name__)
app.config['SECRET_KEY'] = 'tu_clave_secreta'

# Carpetas y base de datos
BASEDIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_FOLDER = os.path.join(BASEDIR, 'instance')
os.makedirs(INSTANCE_FOLDER, exist_ok=True)

DB_PATH = os.path.join(INSTANCE_FOLDER, 'tellit.db')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + DB_PATH
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

app.config['UPLOAD_FOLDER'] = os.path.join(BASEDIR, 'static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Extensiones
db.init_app(app)
migrate = Migrate(app, db)
socketio = SocketIO(app, cors_allowed_origins="*", manage_session=True)
login_manager = LoginManager(app)
login_manager.login_view = 'login'


# =========================================================
# 🛡️ DECORADORES Y CARGA DE USUARIO
# =========================================================
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not getattr(current_user, 'is_admin', False):
            abort(403)
        return f(*args, **kwargs)

    return decorated_function


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# =========================================================
# 🧩 AUXILIARES FEED
# =========================================================
def resolve_post_type_alias(pt: str) -> str:
    # En BD tus descripciones se guardan como 'text'
    return 'text' if pt == 'description' else pt


def get_filtered_posts(post_type: str, mode: str):
    canonical = resolve_post_type_alias(post_type)
    if mode == 'friends' and current_user.is_authenticated:
        # admite tanto método helper como relación Follow
        following_ids = []
        if hasattr(current_user, 'following_users'):
            following_ids = [u.id for u in current_user.following_users()]
        if not following_ids and hasattr(current_user, 'following'):
            following_ids = [f.followed_id for f in current_user.following]

        if not following_ids:
            return []
        return Post.query.filter(
            Post.type == canonical,
            Post.user_id.in_(following_ids),
            Post.privacy.in_(['public', 'friends'])
        ).order_by(Post.id.desc()).all()

    # Global: sólo públicos
    return Post.query.filter_by(type=canonical, privacy='public').order_by(Post.id.desc()).all()


# =========================================================
# 🏠 RUTAS PRINCIPALES
# =========================================================
@app.route('/')
def index():
    posts = Post.query.order_by(Post.id.desc()).all()
    return render_template('index.html', posts=posts)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        nickname = request.form['nickname']
        password = request.form['password']
        if User.query.filter_by(nickname=nickname).first():
            return render_template("register.html", error="Este nickname ya existe.")
        new_user = User(nickname=nickname, password=generate_password_hash(password))
        db.session.add(new_user)
        db.session.commit()
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    # Captura cualquier mensaje flash de éxito (por ejemplo, de forgot_password)
    success = None
    flashed_messages = get_flashed_messages(with_categories=True)
    for category, message in flashed_messages:
        if category == "success":
            success = message

    if request.method == 'POST':
        nickname = request.form['nickname']
        password = request.form['password']

        user = User.query.filter_by(nickname=nickname).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('index'))
        else:
            # Si hay error, renderiza con mensaje rojo
            return render_template("login.html", error="❌ Usuario o contraseña incorrectos.", success=success)

    # Si solo entra a la página sin enviar formulario
    return render_template('login.html', success=success)



@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))


# =========================================================
# 📰 FEED + PUBLICACIONES
# =========================================================
@app.route('/feed/<post_type>/<mode>')
@login_required
def feed(post_type, mode):
    canonical = resolve_post_type_alias(post_type)
    valid_types = ['song', 'photo', 'text']  # text = description
    valid_modes = ['global', 'friends']
    if canonical not in valid_types or mode not in valid_modes:
        flash("Tipo o modo de feed no válido.", "warning")
        return redirect(url_for('index'))
    posts = get_filtered_posts(canonical, mode)
    return render_template('feed.html', posts=posts, post_type=post_type, mode=mode)


# =========================================================
# 🎵 CANCIONES / SONGS
# =========================================================
@app.route('/songs', methods=['GET', 'POST'])
@login_required
def songs():
    if request.method == 'POST':
        url = request.form.get('song', '').strip()
        privacy = request.form.get('privacy', 'public')

        # ⚠️ Validar que haya URL y que empiece correctamente
        if not url or not url.startswith(("http://", "https://")):
            flash("⚠️ Debes introducir una URL válida (que empiece por http o https).", "warning")
            return redirect(url_for('feed', post_type='song', mode='global'))

        # 🎧 YouTube → convertir a embed
        if "youtube.com" in url or "youtu.be" in url:
            parsed = urlparse(url)
            video_id = ""
            if "youtu.be" in url:
                video_id = parsed.path.lstrip("/")
            elif "youtube.com" in url:
                qs = parse_qs(parsed.query)
                video_id = qs.get("v", [""])[0]
            if video_id:
                url = f"https://www.youtube.com/embed/{video_id}"

        # 🎵 Spotify → convertir a embed
        elif "spotify.com" in url and ("track" in url or "playlist" in url):
            url = url.replace("open.spotify.com/", "open.spotify.com/embed/")

        # ✅ Guardar post
        post = Post(type='song', content=url, user_id=current_user.id, privacy=privacy)
        db.session.add(post)
        db.session.commit()

        flash("🎶 Canción publicada correctamente.", "success")
        return redirect(url_for('feed', post_type='song',
                                mode='friends' if privacy == 'friends' else 'global'))

    # 👇 GET = redirige al feed
    return redirect(url_for('feed', post_type='song', mode='global'))

@app.route('/photos', methods=['GET', 'POST'])
@login_required
def photos():
    if request.method == 'POST':
        file = request.files.get('photo')
        privacy = request.form.get('privacy', 'public')

        if not file or not file.filename:
            flash("⚠️ No se seleccionó ninguna imagen.", "warning")
            return redirect(url_for('feed', post_type='photo', mode='global'))

        # 🧹 Asegurar nombre de archivo seguro
        filename = secure_filename(file.filename)

        # 🧭 Guardar en la carpeta static/uploads/
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(save_path)

        # ✅ Guardar solo la ruta relativa (para usar en <img src="...">)
        relative_path = f"uploads/{filename}"

        post = Post(type='photo', content=relative_path, user_id=current_user.id, privacy=privacy)
        db.session.add(post)
        db.session.commit()

        flash("📸 Foto subida correctamente.", "success")
        return redirect(url_for('feed', post_type='photo',
                                mode='friends' if privacy == 'friends' else 'global'))

    # 👇 GET = redirige al feed
    return redirect(url_for('feed', post_type='photo', mode='global'))

# =========================================================
# 💬 DESCRIPCIONES / DESCRIPTIONS
# =========================================================
@app.route('/descriptions', methods=['GET', 'POST'])
@login_required
def descriptions():
    if request.method == 'POST':
        text = request.form.get('text', '').strip()
        privacy = request.form.get('privacy', 'public')

        # ⚠️ Validaciones de contenido
        if not text:
            flash("⚠️ No puedes publicar una descripción vacía.", "warning")
            return redirect(url_for('feed', post_type='description', mode='global'))

        # 🚫 Evitar mensajes repetitivos o spam
        if len(text) > 500:
            flash("⚠️ La descripción es demasiado larga (máx. 500 caracteres).", "warning")
            return redirect(url_for('feed', post_type='description', mode='global'))

        if text.count('😂') > 10 or text.count('🔥') > 10 or text.lower().count('http') > 2:
            flash("⚠️ El texto parece spam o repetitivo.", "warning")
            return redirect(url_for('feed', post_type='description', mode='global'))

        # ✅ Guardar en la base de datos
        post = Post(type='text', content=text, user_id=current_user.id, privacy=privacy)
        db.session.add(post)
        db.session.commit()

        flash("💬 Descripción publicada correctamente.", "success")
        return redirect(url_for(
            'feed',
            post_type='description',
            mode='friends' if privacy == 'friends' else 'global'
        ))

    # 👇 Si entra por GET, redirige al feed
    return redirect(url_for('feed', post_type='description', mode='global'))

# =================================================
# 🔔 NOTIFICACIONES EN TIEMPO REAL
# =========================================================

@socketio.on('connect')
def handle_connect():
    try:
        if current_user.is_authenticated:
            emit('server_message', {'message': f'Bienvenida {current_user.nickname}! 🔮'})
            print(f"{current_user.nickname} se ha conectado.")
        else:
            print("Un visitante anónimo se conectó.")
    except Exception as e:
        print(f"⚠️ Error en handle_connect: {e}")

    # ✅ Cuando un usuario sigue a otro
# ✅ Cuando un usuario sigue a otro
def notify_follow(target_user_id, follower_name):
    from models import Notification
    try:
        if not target_user_id or (current_user.is_authenticated and current_user.id == target_user_id):
            return  # Evita notificarse a sí misma o IDs inválidos

        notification = Notification(
            user_id=target_user_id,
            message=f"👥 {follower_name} te ha empezado a seguir.",
            type='follow'
        )
        db.session.add(notification)
        db.session.commit()

        socketio.emit('new_notification', {
            'message': notification.message,
            'type': notification.type
        }, room=f"user_{target_user_id}")

    except Exception as e:
        print(f"⚠️ Error al notificar follow: {e}")

# ✅ Cuando alguien comenta un post
def notify_comment(post_owner_id, commenter_name):
    from models import Notification
    if not post_owner_id or post_owner_id == current_user.id:
        return  # Evita notificarse a sí misma

    notification = Notification(
        user_id=post_owner_id,
        message=f"💬 {commenter_name} comentó tu publicación.",
        type='comment'
    )
    db.session.add(notification)
    db.session.commit()

    socketio.emit('new_notification', {
        'message': notification.message,
        'type': notification.type
    }, room=f"user_{post_owner_id}")


# ✅ Cuando llega un mensaje en un club/chat
def notify_message(club_id, sender_name):
    message = f"💌 {sender_name} ha enviado un nuevo mensaje en el club {club_id}."
    socketio.emit('new_notification', {
        'message': message,
        'type': 'message'
    }, broadcast=True)


@socketio.on('join_personal_room')
def join_personal_room(data):
    try:
        if current_user.is_authenticated:
            user_room = f"user_{current_user.id}"
            join_room(user_room)
            print(f"{current_user.nickname} se unió a su sala personal: {user_room}")
    except Exception as e:
        print("⚠️ Error al unir a la sala personal:", e)



# =========================================================
# 👥 CLUBS
# =========================================================
@app.route('/create_club', methods=['GET', 'POST'])
@login_required
def create_club():
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        is_public = request.form.get('is_public') == 'on'
        if Club.query.filter_by(name=name).first():
            flash("Ya existe un club con ese nombre.")
            return redirect(url_for('create_club'))
        club = Club(name=name, description=description, owner_id=current_user.id, is_public=is_public)
        db.session.add(club)
        db.session.commit()
        club.members.append(current_user)
        db.session.commit()
        flash("Club creado con éxito.")
        return redirect(url_for('view_club', club_id=club.id))
    return render_template('create_club.html')


@app.route('/clubs/<int:club_id>')
@login_required
def view_club(club_id):
    club = Club.query.get_or_404(club_id)
    posts = Post.query.filter_by(club_id=club.id).order_by(Post.id.desc()).all()
    return render_template('club_detail.html', club=club, posts=posts)


@app.route('/clubs/<int:club_id>/join')
@login_required
def join_club(club_id):
    club = Club.query.get_or_404(club_id)
    if current_user not in club.members:
        club.members.append(current_user)
        db.session.commit()
        flash("Te has unido al club.")
    else:
        flash("Ya eres miembro del club.")
    return redirect(url_for('view_club', club_id=club.id))


@app.route('/clubs/<int:club_id>/add_member', methods=['POST'])
@login_required
def add_member_to_club(club_id):
    club = Club.query.get_or_404(club_id)
    if club.owner_id != current_user.id:
        return jsonify({'success': False, 'message': 'Solo el creador del club puede añadir miembros.'}), 403

    nickname = request.form.get('nickname')
    user_to_add = User.query.filter_by(nickname=nickname).first()

    if not user_to_add:
        return jsonify({'success': False, 'message': 'No se encontró un usuario con ese nickname.'}), 404
    if user_to_add in club.members:
        return jsonify({'success': False, 'message': 'Ese usuario ya es miembro del club.'}), 400

    club.members.append(user_to_add)
    db.session.commit()
    return jsonify({'success': True, 'message': f'{nickname} fue añadido al club {club.name}.'})


# =========================================================
# 💬 COMENTARIOS
# ========================================================
# =========================================================
# 🏛️ CLUBS PÚBLICOS
# =========================================================
@app.route('/public_clubs')
@login_required
def public_clubs():
    clubs = Club.query.filter_by(is_public=True).all()
    return render_template('public_clubs.html', public_clubs=clubs)


# =========================================================
# 👤 PERFIL + TEMA
# =========================================================
@app.route('/profile')
@login_required
def profile():
    session.modified = True
    user = current_user
    posts = Post.query.filter_by(user_id=user.id).order_by(Post.id.desc()).all()
    user_clubs = user.clubs
    public_clubs_list = Club.query.filter(Club.is_public == True, ~Club.members.any(User.id == user.id)).all()
    already_following_ids = [f.followed_id for f in user.following]
    users_to_follow = User.query.filter(User.id != user.id, ~User.id.in_(already_following_ids)).all()
    companions = [f.followed for f in user.following]
    accomplices = [f.follower for f in user.followers]
    capsules = TimeCapsule.query.filter_by(user_id=user.id, is_unlocked=True).order_by(
        TimeCapsule.unlock_date.desc()).all()
    return render_template('profile.html', user=user, posts=posts, companions=companions,
                           accomplices=accomplices, capsules=capsules,
                           user_clubs=user_clubs, public_clubs=public_clubs_list,
                           users_to_follow=users_to_follow)


@app.route('/change_theme', methods=['POST'])
@login_required
def change_theme():
    theme_color = request.form.get('theme_color')
    bg_color = request.form.get('bg_color')
    font_style = request.form.get('font_style')

    if not theme_color:
        flash("⚠️ No se recibió un color de tema válido.", "warning")
        return redirect(url_for('profile', nickname=current_user.nickname))

    current_user.theme_color = theme_color
    if bg_color:
        current_user.bg_color = bg_color
    if font_style:
        current_user.font_style = font_style

    db.session.commit()
    flash("🎨 Tema actualizado correctamente.", "success")
    return redirect(url_for('profile', nickname=current_user.nickname))



@app.route('/profile/theme', methods=['POST'])
@login_required
def update_profile_theme():
    user = current_user
    user.theme_color = request.form.get('theme_color', 'light')
    user.bg_color = request.form.get('bg_color', '#ffffff')
    user.font_style = request.form.get('font_style', 'Arial')
    db.session.commit()
    return redirect(url_for('profile'))


@app.route('/profile/upload_photo', methods=['POST'])
@login_required
def profile_upload_photo():
    photo = request.files.get('profile_photo')
    if photo and photo.filename:
        filename = secure_filename(photo.filename)
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        photo.save(save_path)
        current_user.profile_picture = os.path.join('static', 'uploads', filename)
        db.session.commit()
    return redirect(url_for('profile'))


@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    file = request.files.get('profile_picture')
    if file and file.filename:
        filename = secure_filename(file.filename)
        save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(save_path)
        current_user.profile_picture = f'static/uploads/{filename}'
    db.session.commit()
    flash("Perfil actualizado correctamente.", "success")
    return redirect(url_for('profile'))


@app.route('/send_feedback', methods=['POST'])
@login_required
def send_feedback():
    message = request.form.get('message')
    if message and message.strip():
        with open('feedback.txt', 'a', encoding='utf-8') as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {current_user.nickname}: {message}\n")
        flash("💜 ¡Gracias por tu sugerencia! Nos ayudará a mejorar.", "success")
    else:
        flash("⚠️ El mensaje no puede estar vacío.", "warning")
    return redirect(url_for('profile'))


# =========================================================
# 👥 SEGUIR A UN USUARIO
# =========================================================
@app.route('/follow_user/<int:user_id>', methods=['POST'])
@login_required
def follow_user(user_id):
    target_user = User.query.get_or_404(user_id)

    # No puedes seguirte a ti misma
    if target_user.id == current_user.id:
        return jsonify({'success': False, 'message': 'No puedes seguirte a ti misma.'})

    # Ya lo sigues
    existing = Follow.query.filter_by(follower_id=current_user.id, followed_id=target_user.id).first()
    if existing:
        return jsonify({'success': False, 'message': 'Ya sigues a esta persona.'})

    # Crear la relación
    new_follow = Follow(follower_id=current_user.id, followed_id=target_user.id)
    db.session.add(new_follow)
    db.session.commit()

    # 🔔 Enviar notificación en tiempo real
    try:
        from app import notify_follow
        notify_follow(target_user.id, current_user.nickname)
    except Exception as e:
        print("⚠️ Error enviando notificación de follow:", e)

    return jsonify({'success': True, 'message': f'Ahora sigues a {target_user.nickname} 💜'})


@app.route('/unfollow_user/<int:user_id>', methods=['POST'])
@login_required
def unfollow_user(user_id):
    target_user = User.query.get_or_404(user_id)

    # Verificamos si el usuario ya está siguiendo
    follow = Follow.query.filter_by(follower_id=current_user.id, followed_id=target_user.id).first()
    if not follow:
        return jsonify({'success': False, 'message': 'No estabas siguiendo a esta persona.'})

    # Eliminamos la relación de seguimiento
    db.session.delete(follow)
    db.session.commit()

    return jsonify({'success': True, 'message': f'Has dejado de seguir a {target_user.nickname} 💔'})


# =========================================================
# 💬 AÑADIR COMENTARIOS A PUBLICACIONES
# =========================================================
@app.route('/add_comment/<int:post_id>', methods=['POST'])
@login_required
def add_comment(post_id):
    content = request.form.get('comment', '').strip()
    post = Post.query.get_or_404(post_id)

    if not content:
        return jsonify({'success': False, 'message': 'El comentario no puede estar vacío.'})

    # Dentro de /add_comment
    new_comment = Comment(content=content, user_id=current_user.id, post_id=post.id)
    db.session.add(new_comment)
    db.session.commit()

    # 🔔 Notificación al autor
    if post.user_id != current_user.id:
        notify_comment(post.user_id, current_user.nickname)

    return jsonify({
        'success': True,
        'nickname': current_user.nickname,
        'comment': content,
        'created_at': new_comment.created_at.strftime('%H:%M')
    })


@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        nickname = request.form['nickname']
        question = request.form['security_question']
        answer = request.form['security_answer']
        new_password = request.form['new_password']

        user = User.query.filter_by(nickname=nickname).first()
        if not user:
            return render_template('forgot_password.html', error="⚠️ Usuario no encontrado.")

        if user.security_question != question:
            return render_template('forgot_password.html', error="❌ La pregunta no coincide.")

        if not user.check_security_answer(answer):
            return render_template('forgot_password.html', error="❌ Respuesta incorrecta.")

        user.password = generate_password_hash(new_password)
        db.session.commit()

        # ✅ Redirige al login con un mensaje flash de éxito
        flash("✅ Contraseña restablecida correctamente. Inicia sesión con tu nueva clave.", "success")
        return redirect(url_for('login'))

    return render_template('forgot_password.html')


# =========================================================
# 💬 CHAT SOCKET.IO
# =========================================================
@socketio.on('join_club')
def on_join(data):
    room = str(data['club_id'])
    join_room(room)
    messages = Message.query.filter_by(club_id=int(room)).order_by(Message.created_at).all()
    emit('load_messages', [
        {'nickname': m.user.nickname, 'message': m.content,
         'created_at': m.created_at.strftime('%H:%M')}
        for m in messages
    ], room=room)


@socketio.on('chat_message')
def handle_send_message(data):
    if not current_user.is_authenticated:
        return
    msg = Message(club_id=int(data['club_id']), user_id=current_user.id, content=data.get('message', ""))
    db.session.add(msg)
    db.session.commit()
    emit('chat_message', {
        'nickname': msg.user.nickname,
        'message': msg.content,
        'created_at': msg.created_at.strftime('%H:%M')
    }, room=str(data['club_id']))


# 🗨️ Enviar comentarios en tiempo real
@socketio.on('new_comment')
def handle_new_comment(data):
    post_id = data.get('post_id')
    message = data.get('comment', '').strip()

    if not current_user.is_authenticated or not message:
        return

    # Guardar en la base de datos
    new_comment = Comment(
        content=message,
        user_id=current_user.id,
        post_id=post_id
    )
    db.session.add(new_comment)
    db.session.commit()

    # Obtener información para emitir
    emit('broadcast_comment', {
        'nickname': current_user.nickname,
        'comment': message,
        'post_id': post_id,
        'created_at': new_comment.created_at.strftime('%H:%M')
    }, broadcast=True)


# =========================================================
# 👤 PERFIL PÚBLICO / BUSCADOR / SOLICITUDES
# =========================================================
@app.route('/user/<nickname>')
@login_required
def user_profile(nickname):
    user = User.query.filter_by(nickname=nickname).first_or_404()
    if user.id == current_user.id:
        return redirect(url_for('profile'))
    is_following = Follow.query.filter_by(follower_id=current_user.id, followed_id=user.id).first() is not None
    posts = Post.query.filter_by(user_id=user.id).order_by(Post.id.desc()).all()
    return render_template('profile_public.html', user=user, posts=posts, is_following=is_following)


@app.route('/search_users')
@login_required
def search_users():
    query = request.args.get('q', '')
    users = User.query.filter(User.nickname.contains(query)).all()
    return render_template('search_results.html', users=users, query=query)


@app.route('/send_request/<int:friend_id>')
@login_required
def send_request(friend_id):
    target_user = User.query.get_or_404(friend_id)
    exists = Relationship.query.filter(
        ((Relationship.companion_from_id == current_user.id) & (Relationship.companion_to_id == target_user.id)) |
        ((Relationship.companion_from_id == target_user.id) & (Relationship.companion_to_id == current_user.id))
    ).first()
    if exists:
        flash("Ya existe una solicitud o amistad con este usuario.")
    else:
        new_request = Relationship(
            companion_from_id=current_user.id,
            companion_to_id=friend_id,
            status='pending'
        )
        db.session.add(new_request)
        db.session.commit()
        flash("Solicitud enviada.")
    return redirect(url_for('profile'))


# =========================================================
# 🛠️ PANEL ADMIN
# =========================================================
@app.route('/admin')
@login_required
@admin_required
def admin_panel():
    users = User.query.order_by(User.nickname).all()
    posts = Post.query.order_by(Post.id.desc()).all()
    clubs = Club.query.order_by(Club.name).all()
    messages = Message.query.order_by(Message.id.desc()).all()
    return render_template('admin_panel.html', users=users, posts=posts, clubs=clubs, messages=messages)


@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        return jsonify({'success': False, 'message': 'No puedes eliminarte a ti misma.'}), 400
    if user.is_admin:
        return jsonify({'success': False, 'message': 'No puedes eliminar a otro administrador.'}), 400
    Post.query.filter_by(user_id=user.id).delete()
    Follow.query.filter((Follow.follower_id == user.id) | (Follow.followed_id == user.id)).delete()
    db.session.delete(user)
    db.session.commit()
    return jsonify({'success': True})


@app.route('/admin/delete_post/<int:post_id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_post(post_id):
    post = Post.query.get_or_404(post_id)
    db.session.delete(post)
    db.session.commit()
    return jsonify({'success': True})


@app.route('/admin/delete_club/<int:club_id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_club(club_id):
    club = Club.query.get_or_404(club_id)
    db.session.delete(club)
    db.session.commit()
    return jsonify({'success': True})


@app.route('/admin/delete_message/<int:message_id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_message(message_id):
    msg = Message.query.get_or_404(message_id)
    db.session.delete(msg)
    db.session.commit()
    return jsonify({'success': True})


@app.route('/admin/cleanup_photos', methods=['POST'])
@login_required
def cleanup_photos():
    if not current_user.is_admin:
        abort(403)
    folder = os.path.join(app.root_path, 'static', 'uploads')
    deleted = 0
    for filename in os.listdir(folder):
        file_path = os.path.join(folder, filename)
        if os.path.isfile(file_path):
            os.remove(file_path)
            deleted += 1
    flash(f"🧹 Se eliminaron {deleted} fotos antiguas del servidor.", "success")
    return redirect(url_for('admin_panel'))


# =========================================================
# 🌐 API PÚBLICA DE PRUEBA (para móvil/Flutter)
# =========================================================
@app.route('/api/feed/photo')
def api_feed_photo():
    data = [
        {"id": 1, "user": "Helen", "url": "https://picsum.photos/300/200"},
        {"id": 2, "user": "Carmen", "url": "https://picsum.photos/300/201"},
        {"id": 3, "user": "Luna", "url": "https://picsum.photos/300/202"}
    ]
    return jsonify(data)

@app.route('/notifications')
@login_required
def get_notifications():
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).all()
    return jsonify([
        {
            'message': n.message,
            'type': n.type,
            'created_at': n.created_at.strftime('%d/%m %H:%M'),
            'read': n.read
        }
        for n in notifications
    ])

@app.route('/notifications/read_all', methods=['POST'])
@login_required
def read_all_notifications():
    notifications = Notification.query.filter_by(user_id=current_user.id, read=False).all()
    for n in notifications:
        n.read = True
    db.session.commit()
    return jsonify({'success': True, 'message': 'Todas las notificaciones marcadas como leídas'})

# =========================================================
# 🚀 INICIO
# =========================================================
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    # host=0.0.0.0 para que el móvil en la misma Wi-Fi pueda acceder
    socketio.run(app, host='0.0.0.0', debug=True)
