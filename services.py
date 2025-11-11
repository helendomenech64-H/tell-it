from models import db, User, Club, Follow, Post

def create_club(name, description, owner):
    club = Club(name=name, description=description, owner=owner)
    db.session.add(club)
    db.session.commit()
    return club

def follow_user(follower, followed):
    exists = Follow.query.filter_by(follower_id=follower.id, followed_id=followed.id).first()
    if not exists:
        follow = Follow(follower_id=follower.id, followed_id=followed.id)
        db.session.add(follow)
        db.session.commit()

def get_visible_posts(user):
    global_posts = Post.query.filter_by(privacy='public').all()

    friend_ids = [f.followed_id for f in user.following]
    friends_posts = Post.query.filter(Post.user_id.in_(friend_ids), Post.privacy=='friends').all()

    club_ids = [club.id for club in user.clubs]
    club_posts = Post.query.filter(Post.club_id.in_(club_ids)).all()

    all_posts = global_posts + friends_posts + club_posts
    return all_posts
