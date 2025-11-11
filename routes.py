from flask import jsonify, request, session, redirect, url_for, flash, render_template, current_app
from flask_login import login_required, current_user
from app import db
from models import User, Post, Follow
from services import create_club, follow_user, get_visible_posts

# usamos current_app como "app" para las rutas
app = current_app




@app.route('/create_club', methods=['GET', 'POST'])
def create_club_route():
    if 'user_id' not in session:
        flash("Debes iniciar sesión para crear un club.")
        return redirect(url_for('login'))

    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        owner = User.query.get(session['user_id'])
        club = create_club(name, description, owner)
        flash(f"Club '{club.name}' creado con éxito.")
        return redirect(url_for('profile'))

    return render_template('create_club.html')


# Cambia el nombre de la función a `follow` para que coincida con el endpoint esperado
@app.route('/follow/<int:user_id>')
def follow(user_id):
    if 'user_id' not in session:
        flash("Debes iniciar sesión para seguir usuarios.")
        return redirect(url_for('login'))

    follower = User.query.get(session['user_id'])
    followed = User.query.get(user_id)

    if followed is None:
        flash("Usuario no encontrado.")
        return redirect(url_for('profile'))

    follow_user(follower, followed)
    flash(f"Ahora sigues a {followed.nickname}.")
    return redirect(url_for('profile'))


@app.route('/posts')
def posts_route():
    if 'user_id' not in session:
        flash("Debes iniciar sesión para ver las publicaciones.")
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    posts = get_visible_posts(user)

    return render_template('posts.html', posts=posts)


@app.route('/api/feed/<string:post_type>', methods=['GET'])
def api_feed(post_type):
    if 'user_id' not in session:
        return jsonify({"error": "Debes iniciar sesión"}), 401

    user = User.query.get(session['user_id'])
    mode = request.args.get('mode', 'global')  # 'global' o 'friends'

    valid_types = ['song', 'photo', 'description']
    if post_type not in valid_types:
        return jsonify({"error": "Tipo de publicación no válido"}), 400

    if mode == 'global':
        posts = Post.query.filter_by(type=post_type).order_by(Post.id.desc()).all()
    else:
        followed_ids = [f.followed_id for f in user.following]
        posts = Post.query.filter(
            Post.type == post_type,
            Post.user_id.in_(followed_ids)
        ).order_by(Post.id.desc()).all()

    data = []
    for post in posts:
        data.append({
            "id": post.id,
            "user": post.user.nickname,
            "content": post.content,
            "type": post.type,
            "created_at": post.timestamp.strftime("%Y-%m-%d %H:%M")
        })

    return jsonify(data)
