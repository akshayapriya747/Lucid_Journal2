import os
import sqlite3
import secrets
from functools import wraps
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / 'static' / 'uploads'
COVER_DIR = BASE_DIR / 'static' / 'covers'
DB_PATH = BASE_DIR / 'database.db'
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
COVER_DIR.mkdir(parents=True, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'replace-this-secret-key-before-deployment')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
ALLOWED_DOCS = {'pdf', 'doc', 'docx', 'txt'}
ALLOWED_IMAGES = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def get_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection

def init_db():
    with get_db() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS blogs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, category TEXT,
            description TEXT, content TEXT NOT NULL, cover TEXT, attachment TEXT,
            status TEXT NOT NULL DEFAULT 'published', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            author_id INTEGER)''')
        columns = [row['name'] for row in db.execute('PRAGMA table_info(blogs)').fetchall()]
        if 'author_id' not in columns:
            db.execute('ALTER TABLE blogs ADD COLUMN author_id INTEGER')
        db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        db.execute('''CREATE TABLE IF NOT EXISTS uploaded_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT,
            filename TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        db.execute('''CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY CHECK (id = 1), username TEXT NOT NULL, password_hash TEXT NOT NULL)''')
        if not db.execute('SELECT id FROM admin WHERE id=1').fetchone():
            db.execute('INSERT INTO admin (id, username, password_hash) VALUES (1, ?, ?)',
                       (os.environ.get('ADMIN_USERNAME', 'admin'),
                        generate_password_hash(os.environ.get('ADMIN_PASSWORD', 'change-me-now'))))

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('user_id') and not session.get('admin_logged_in'):
            return redirect(url_for('member_login', next=request.path))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('login', next=request.path))
        return view(*args, **kwargs)
    return wrapped

def allowed_file(filename, extensions):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in extensions

def save_upload(file_storage, folder, extensions):
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename, extensions):
        raise ValueError('That file type is not supported.')
    original = secure_filename(file_storage.filename)
    unique_name = f'{secrets.token_hex(8)}_{original}'
    file_storage.save(folder / unique_name)
    return unique_name

def owned_blog(blog_id):
    with get_db() as db:
        blog = db.execute('SELECT * FROM blogs WHERE id=?', (blog_id,)).fetchone()
    if not blog:
        abort(404)
    if not session.get('admin_logged_in') and blog['author_id'] != session.get('user_id'):
        abort(403)
    return blog

def save_blog(blog=None):
    title = request.form.get('title', '').strip()
    content = request.form.get('content', '').strip()
    if not title or not content:
        flash('Please add a title and your blog content.', 'error')
        return None
    try:
        cover = save_upload(request.files.get('cover'), COVER_DIR, ALLOWED_IMAGES)
        attachment = save_upload(request.files.get('attachment'), UPLOAD_DIR, ALLOWED_DOCS)
    except ValueError as error:
        flash(str(error), 'error')
        return None
    category = request.form.get('category', '').strip()
    description = request.form.get('description', '').strip()
    status = 'draft' if request.form.get('action') == 'draft' else 'published'
    with get_db() as db:
        if blog:
            db.execute('''UPDATE blogs SET title=?, category=?, description=?, content=?, cover=?, attachment=?, status=? WHERE id=?''',
                       (title, category, description, content, cover or blog['cover'],
                        attachment or blog['attachment'], status, blog['id']))
        else:
            db.execute('''INSERT INTO blogs (title, category, description, content, cover, attachment, status, author_id)
                          VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
                       (title, category, description, content, cover, attachment, status,
                        session.get('user_id')))
    return True

@app.route('/')
def home():
    with get_db() as db:
        blogs = db.execute("SELECT * FROM blogs WHERE status='published' ORDER BY created_at DESC").fetchall()
    return render_template('index.html', blogs=blogs)

@app.route('/blog/<int:blog_id>')
def blog_detail(blog_id):
    with get_db() as db:
        blog = db.execute("SELECT * FROM blogs WHERE id=? AND status='published'", (blog_id,)).fetchone()
    if not blog:
        abort(404)
    return render_template('blog.html', blog=blog)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('admin_logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username, password = request.form.get('username', '').strip(), request.form.get('password', '')
        with get_db() as db:
            admin = db.execute('SELECT * FROM admin WHERE id=1').fetchone()
        if admin and username == admin['username'] and check_password_hash(admin['password_hash'], password):
            session.clear(); session['admin_logged_in'] = True
            flash('Welcome back, Admin!', 'success')
            return redirect(url_for('dashboard'))
        flash('Incorrect username or password.', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if len(username) < 3 or not email or len(password) < 8:
            flash('Use a username with at least 3 characters and a password with at least 8 characters.', 'error')
        elif password != confirm:
            flash('Passwords do not match.', 'error')
        else:
            try:
                with get_db() as db:
                    db.execute('INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
                               (username, email, generate_password_hash(password)))
                flash('Account created. You can now log in.', 'success')
                return redirect(url_for('member_login'))
            except sqlite3.IntegrityError:
                flash('That username or email is already registered.', 'error')
    return render_template('register.html')

@app.route('/member-login', methods=['GET', 'POST'])
def member_login():
    if request.method == 'POST':
        identity = request.form.get('identity', '').strip()
        password = request.form.get('password', '')
        with get_db() as db:
            user = db.execute('SELECT * FROM users WHERE username=? OR email=?', (identity, identity.lower())).fetchone()
        if user and check_password_hash(user['password_hash'], password):
            session.clear(); session['user_id'] = user['id']; session['username'] = user['username']
            flash('Welcome to The Lucid Journal!', 'success')
            return redirect(url_for('member_dashboard'))
        flash('Incorrect username/email or password.', 'error')
    return render_template('member_login.html')

@app.route('/logout')
def logout():
    session.clear(); flash('You have been logged out.', 'success')
    return redirect(url_for('home'))

@app.route('/my-account')
@login_required
def member_dashboard():
    if session.get('admin_logged_in'):
        return redirect(url_for('dashboard'))
    with get_db() as db:
        blogs = db.execute('SELECT * FROM blogs WHERE author_id=? ORDER BY created_at DESC',
                           (session['user_id'],)).fetchall()
    return render_template('member_dashboard.html', blogs=blogs)

@app.route('/my-blogs/new', methods=['GET', 'POST'])
@login_required
def member_new_blog():
    if request.method == 'POST':
        if save_blog():
            flash('Your blog is published!' if request.form.get('action') != 'draft' else 'Your draft has been saved.', 'success')
            return redirect(url_for('member_dashboard'))
    return render_template('upload_blog.html')

@app.route('/my-blogs/<int:blog_id>/edit', methods=['GET', 'POST'])
@login_required
def member_edit_blog(blog_id):
    blog = owned_blog(blog_id)
    if request.method == 'POST':
        if save_blog(blog):
            flash('Your blog has been updated.', 'success')
            return redirect(url_for('member_dashboard'))
    return render_template('upload_blog.html', blog=blog, editing=True)

@app.route('/my-blogs/<int:blog_id>/delete', methods=['POST'])
@login_required
def member_delete_blog(blog_id):
    blog = owned_blog(blog_id)
    with get_db() as db:
        db.execute('DELETE FROM blogs WHERE id=?', (blog_id,))
    for folder, name in ((COVER_DIR, blog['cover']), (UPLOAD_DIR, blog['attachment'])):
        if name: (folder / name).unlink(missing_ok=True)
    flash('Your blog has been deleted.', 'success')
    return redirect(url_for('member_dashboard'))

@app.route('/dashboard')
@admin_required
def dashboard():
    with get_db() as db:
        total = db.execute('SELECT COUNT(*) FROM blogs').fetchone()[0]
        published = db.execute("SELECT COUNT(*) FROM blogs WHERE status='published'").fetchone()[0]
        drafts = db.execute("SELECT COUNT(*) FROM blogs WHERE status='draft'").fetchone()[0]
        file_count = db.execute('SELECT COUNT(*) FROM uploaded_files').fetchone()[0]
        member_count = db.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        recent = db.execute('SELECT * FROM blogs ORDER BY created_at DESC LIMIT 5').fetchall()
    return render_template('dashboard.html', total=total, published=published, drafts=drafts,
                           file_count=file_count, member_count=member_count, recent=recent)

@app.route('/admin/blogs/new', methods=['GET', 'POST'])
@admin_required
def upload_blog():
    if request.method == 'POST':
        if save_blog():
            flash('Your writing has been saved.', 'success')
            return redirect(url_for('manage_blogs'))
    return render_template('upload_blog.html')

@app.route('/admin/blogs')
@admin_required
def manage_blogs():
    with get_db() as db:
        blogs = db.execute('''SELECT blogs.*, users.username AS author_name FROM blogs
                              LEFT JOIN users ON blogs.author_id=users.id ORDER BY created_at DESC''').fetchall()
    return render_template('manage_blogs.html', blogs=blogs)

@app.route('/admin/blogs/<int:blog_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_blog(blog_id):
    with get_db() as db:
        blog = db.execute('SELECT * FROM blogs WHERE id=?', (blog_id,)).fetchone()
    if not blog: abort(404)
    if request.method == 'POST':
        if save_blog(blog):
            flash('Your writing has been updated.', 'success')
            return redirect(url_for('manage_blogs'))
    return render_template('upload_blog.html', blog=blog, editing=True)

@app.route('/admin/blogs/<int:blog_id>/delete', methods=['POST'])
@admin_required
def delete_blog(blog_id):
    with get_db() as db:
        blog = db.execute('SELECT * FROM blogs WHERE id=?', (blog_id,)).fetchone()
        if blog: db.execute('DELETE FROM blogs WHERE id=?', (blog_id,))
    if blog:
        for folder, name in ((COVER_DIR, blog['cover']), (UPLOAD_DIR, blog['attachment'])):
            if name: (folder / name).unlink(missing_ok=True)
    flash('Blog deleted.', 'success')
    return redirect(url_for('manage_blogs'))

@app.route('/admin/members')
@admin_required
def manage_members():
    with get_db() as db:
        members = db.execute('''SELECT users.id, users.username, users.email, users.created_at,
                                COUNT(blogs.id) AS blog_count FROM users LEFT JOIN blogs
                                ON blogs.author_id=users.id GROUP BY users.id ORDER BY users.created_at DESC''').fetchall()
    return render_template('manage_members.html', members=members)

@app.route('/admin/members/<int:user_id>/delete', methods=['POST'])
@admin_required
def delete_member(user_id):
    with get_db() as db:
        member = db.execute('SELECT id FROM users WHERE id=?', (user_id,)).fetchone()
        if member:
            db.execute('DELETE FROM blogs WHERE author_id=?', (user_id,))
            db.execute('DELETE FROM users WHERE id=?', (user_id,))
    flash('Member and their blogs have been deleted.', 'success')
    return redirect(url_for('manage_members'))

@app.route('/admin/files', methods=['GET', 'POST'])
@admin_required
def manage_files():
    if request.method == 'POST':
        title, file = request.form.get('title', '').strip(), request.files.get('file')
        if not title or not file or not file.filename:
            flash('Please provide a title and choose a file.', 'error')
        else:
            try:
                filename = save_upload(file, UPLOAD_DIR, ALLOWED_DOCS)
                with get_db() as db:
                    db.execute('INSERT INTO uploaded_files (title, description, filename) VALUES (?, ?, ?)',
                               (title, request.form.get('description', '').strip(), filename))
                flash('File uploaded successfully.', 'success')
            except ValueError as error: flash(str(error), 'error')
        return redirect(url_for('manage_files'))
    with get_db() as db:
        files = db.execute('SELECT * FROM uploaded_files ORDER BY created_at DESC').fetchall()
    return render_template('manage_files.html', files=files)

@app.route('/admin/files/<int:file_id>/delete', methods=['POST'])
@admin_required
def delete_file(file_id):
    with get_db() as db:
        item = db.execute('SELECT * FROM uploaded_files WHERE id=?', (file_id,)).fetchone()
        if item: db.execute('DELETE FROM uploaded_files WHERE id=?', (file_id,))
    if item: (UPLOAD_DIR / item['filename']).unlink(missing_ok=True)
    flash('File deleted.', 'success')
    return redirect(url_for('manage_files'))

@app.route('/files/<path:filename>')
def download_file(filename):
    with get_db() as db:
        blog_file = db.execute("SELECT id FROM blogs WHERE attachment=? AND status='published'", (filename,)).fetchone()
        library_file = db.execute('SELECT id FROM uploaded_files WHERE filename=?', (filename,)).fetchone()
    if not blog_file and not library_file: abort(404)
    return send_from_directory(UPLOAD_DIR, filename, as_attachment=True)

@app.errorhandler(413)
def too_large(_error):
    flash('The file is too large. Maximum upload size is 16 MB.', 'error')
    return redirect(request.referrer or url_for('home'))

@app.context_processor
def inject_globals():
    return {'admin_logged_in': bool(session.get('admin_logged_in')),
            'member_logged_in': bool(session.get('user_id')),
            'member_username': session.get('username')}

init_db()
if __name__ == '__main__':
    app.run(debug=True,port=5002)
