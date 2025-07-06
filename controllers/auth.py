from flask import Blueprint, render_template, request, redirect, session, url_for
from models.User import db, User

auth_frame = Blueprint('auth', __name__)

@auth_frame.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        uname = request.form['username'].strip()
        pword = request.form['password']
        fname = request.form['name'].strip()

        if uname.lower() == 'admin':
            error = "Cannot register as admin."
            return render_template('register.html', error=error)

        if User.query.filter_by(username=uname).first():
            error = "User already exists."
        else:
            new_user = User(username=uname, password=pword, name=fname, role='user')
            db.session.add(new_user)
            db.session.commit()
            return redirect(url_for('auth.login'))

    return render_template('register.html', error=error)

@auth_frame.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        uname = request.form['username'].strip()
        pword = request.form['password']
        user = User.query.filter_by(username=uname, password=pword).first()

        if user:
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role

            if user.role == 'admin':
                return redirect(url_for('admin.admin_dashboard'))
            else:
                return redirect(url_for('user.user_dashboard'))
        else:
            error = "Invalid username or password."

    return render_template('login.html', error=error)
@auth_frame.route('/profile')
def profile():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    user = User.query.get_or_404(user_id)
    history = user.reservations
    return render_template('profile.html', user=user, history=history)

@auth_frame.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))
