from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from joblib import load
import pandas as pd
from datetime import datetime
from functools import wraps
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

pd.set_option('display.max_colwidth', 1000)

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'

# Load the ML pipeline
pipeline = load("text_classification.joblib")


RECOMMENDATIONS = {
    'severe_toxic': {
        'title': 'Severe Toxicity Detected',
        'icon': '⚠️',
        'color': '#ff4444',
        'tips': [
            'Take a deep breath and step away from the conversation',
            'Do not engage with this content - report it immediately',
            'Block the user if this is on a social platform',
            'Document this for potential reporting',
            'Reach out to a trusted friend or counselor'
        ],
        'resources': [
            {'name': 'Crisis Text Line', 'link': 'text HOME to 741741'}
        ]
    },

    'obscene': {
        'title': 'Obscene Content Detected',
        'icon': '🚫',
        'color': '#ff6b6b',
        'tips': [
            'Use content filters',
            'Report this content',
            'Ignore and do not respond',
            'Adjust privacy settings'
        ],
        'resources': []
    },

    'threat': {
        'title': 'Threat Detected',
        'icon': '🛡️',
        'color': '#ff3333',
        'tips': [
            'Take all threats seriously',
            'Report to law enforcement',
            'Do not engage',
            'Save all evidence'
        ],
        'resources': []
    },

    'insult': {
        'title': 'Insult Detected',
        'icon': '💬',
        'color': '#ffa500',
        'tips': [
            'Do not retaliate',
            'Use mute or block',
            'Talk to someone supportive',
            'Report harassment'
        ],
        'resources': []
    },

    'identity_hate': {
        'title': 'Identity-Based Hate Detected',
        'icon': '🤝',
        'color': '#ff5555',
        'tips': [
            'This is hate speech',
            'Report immediately',
            'Document everything',
            'Seek community support'
        ],
        'resources': []
    },

    'non_toxic': {
        'title': 'Content Appears Safe',
        'icon': '✅',
        'color': '#4CAF50',
       
        'tips': [
            'Great! This content appears respectful',
            'Continue positive interactions'
        ],
        'resources': []
    }
}
# =========================
# DATABASE INITIALIZATION
# =========================
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT,
            password TEXT,
            created_at TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS login_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            login_time TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS prediction_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            text TEXT,
            categories TEXT,
            timestamp TEXT
        )
    ''')

    conn.commit()
    conn.close()


# =========================
# LOGIN REQUIRED
# =========================
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            flash('Please login to access this page', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


@app.route('/')
def index():
    return render_template('index.html')


# =========================
# SIGNUP
# =========================
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        if not username or not email or not password:
            flash('All fields are required!', 'error')
            return redirect(url_for('signup'))

        if password != confirm_password:
            flash('Passwords do not match!', 'error')
            return redirect(url_for('signup'))

        hashed_password = generate_password_hash(password)

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        try:
            c.execute("""
                INSERT INTO users (username, email, password, created_at)
                VALUES (?, ?, ?, ?)
            """, (username, email, hashed_password, datetime.now()))
            conn.commit()
            flash('Account created successfully! Please login.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists!', 'error')
        finally:
            conn.close()

    return render_template('signup.html')


# =========================
# LOGIN
# =========================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        c.execute("SELECT password FROM users WHERE username=?", (username,))
        user = c.fetchone()

        if user and check_password_hash(user[0], password):
            session['user'] = username

            # Store login activity
            c.execute("""
                INSERT INTO login_activity (username, login_time)
                VALUES (?, ?)
            """, (username, datetime.now()))
            conn.commit()
            conn.close()

            flash(f'Welcome back, {username}!', 'success')
            return redirect(url_for('home'))

        conn.close()
        flash('Invalid username or password!', 'error')

    return render_template('login.html')


# =========================
# LOGOUT
# =========================
@app.route('/logout')
def logout():
    session.pop('user', None)
    flash('You have been logged out successfully!', 'success')
    return redirect(url_for('index'))


# =========================
# HOME (ORIGINAL LOGIC KEPT)
# =========================
@app.route('/home', methods=['GET', 'POST'])
@login_required
def home():
    pred = None
    detected_categories = []
    recommendations = []
    user_input = ''

    col = ['severe_toxic', 'obscene', 'threat', 'insult', 'identity_hate']

    if request.method == 'POST':
        user_input = request.form.get('comment', '')

        if user_input:
            # ===== ORIGINAL PREDICTION LOGIC =====
            cat = pipeline.predict([user_input])
            cat_df = pd.DataFrame(cat, columns=col)

            for i in range(len(cat_df)):
                detected = cat_df.columns[(cat_df == 1).iloc[i]].tolist()
                detected_categories.extend(detected)

            if detected_categories:
                for category in detected_categories:
                    if category in RECOMMENDATIONS:
                        recommendations.append(RECOMMENDATIONS[category])
            else:
                recommendations.append(RECOMMENDATIONS['non_toxic'])
                detected_categories = ['non_toxic']

            # ===== ONLY STORAGE CHANGED TO DB =====
            conn = sqlite3.connect('database.db')
            c = conn.cursor()

            c.execute("""
                INSERT INTO prediction_history (username, text, categories, timestamp)
                VALUES (?, ?, ?, ?)
            """, (
                session['user'],
                user_input,
                ','.join(detected_categories),
                datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            ))

            conn.commit()
            conn.close()

    return render_template('home.html',
                           categories=detected_categories,
                           recommendations=recommendations,
                           user_input=user_input)


# =========================
# USER HISTORY (FROM DB)
# =========================
@app.route('/history')
@login_required
def history():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("""
        SELECT text, categories, timestamp
        FROM prediction_history
        WHERE username=?
        ORDER BY id DESC
    """, (session['user'],))

    rows = c.fetchall()
    conn.close()

    user_history = []
    for row in rows:
        user_history.append({
            'user': session['user'],
            'text': row[0],
            'categories': row[1].split(','),
            'timestamp': row[2]
        })

    total_predictions = len(user_history)
    toxic_count = sum(1 for h in user_history if h['categories'] != ['non_toxic'])

    stats = {
        'total': total_predictions,
        'toxic': toxic_count,
        'safe': total_predictions - toxic_count
    }

    return render_template('history.html', history=user_history, stats=stats)


@app.route('/admin/history')
@login_required
def admin_history():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("""
        SELECT username, text, categories, timestamp
        FROM prediction_history
        ORDER BY id DESC
    """)

    rows = c.fetchall()
    conn.close()

    all_history = []
    category_counts = {}

    for row in rows:
        cats = row[2].split(',')

        all_history.append({
            'user': row[0],
            'text': row[1],
            'categories': cats,
            'timestamp': row[3]
        })

        for cat in cats:
            if cat != 'non_toxic':
                category_counts[cat] = category_counts.get(cat, 0) + 1

    total_predictions = len(all_history)
    toxic_count = sum(1 for h in all_history if h['categories'] != ['non_toxic'])

    stats = {
        'total': total_predictions,
        'toxic': toxic_count,
        'safe': total_predictions - toxic_count,
        'categories': category_counts
    }

    return render_template('admin_history.html',
                           history=all_history,
                           stats=stats)

# =========================
# MAIN
# =========================
if __name__ == '__main__':
    init_db()
    app.run(debug=True)