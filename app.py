from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory, jsonify
from flask import send_file
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import timedelta
import sqlite3
import os


app = Flask(__name__)
app.secret_key = 'your_secret_key'  # Change this to a secure key
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
UPLOAD_FOLDER = "static/uploads"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
# Ensure database file exists   
DB_PATH = "study_material_hub.db"
PROFILE_PIC_FOLDER = 'static/images'

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

@app.before_request
def make_session_permanent():
    session.permanent = True
    app.permanent_session_lifetime = timedelta(days=7)

# Function to get user details from session
def get_user_from_session():
    if 'user_id' not in session:
        return None
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],))
        user = cursor.fetchone()
        conn.close()

        if user:
            return {
                "id": user["id"],
                "username": user["username"],
                "email": user["email"].lower(),  # Convert email to lowercase
                "profile_picture": user["profile_picture"] if "profile_picture" in user else "default.jpg"
            }
        return None
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return None

def get_pending_reports_count():
    """Fetch the count of pending reports from the database."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count FROM reports WHERE status = 'pending'")
        pending_reports = cursor.fetchone()
        conn.close()
        return pending_reports['count'] if pending_reports else 0
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return 0  # Return 0 if there's an error

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        username TEXT UNIQUE NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        profile_picture TEXT DEFAULT 'default.jpg'
    )''')
    
    # Notes table
    cursor.execute('''CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        file_path TEXT NOT NULL,
        tags TEXT,
        downloads INTEGER DEFAULT 0, 
        FOREIGN KEY (user_id) REFERENCES users(id)
    )''')
    
    #Rating table
    cursor.execute('''CREATE TABLE IF NOT EXISTS ratings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        note_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        rating INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (note_id) REFERENCES notes(id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        UNIQUE(note_id, user_id)
    )''')

    # Admin users table
    # cursor.execute('''CREATE TABLE IF NOT EXISTS admin_users (
    #     id INTEGER PRIMARY KEY AUTOINCREMENT,
    #     username TEXT UNIQUE NOT NULL,
    #     password TEXT NOT NULL,
    #     created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    # )''')
    
    # Create reports table
    cursor.execute('''CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        note_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        report_type TEXT NOT NULL,
        description TEXT,
        status TEXT DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TIMESTAMP,
        resolved_at TIMESTAMP,
        FOREIGN KEY (note_id) REFERENCES notes(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )''')

    # Add messages table
    cursor.execute('''CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        message TEXT NOT NULL,
        status TEXT DEFAULT 'pending',
        FOREIGN KEY (user_id) REFERENCES users(id)
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        rating INTEGER NOT NULL,
        review_text TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )''')

    conn.commit()
    conn.close()

init_db()# Initialize DB if it doesn't exist
def get_user_from_session():
    if 'user_id' in session:
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],))
            user = cursor.fetchone()
            conn.close()
            return user
        except sqlite3.Error:
            return None
    return None


def get_notes():
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, title, file_path FROM notes")
    notes = cursor.fetchall()
    conn.close()
    return notes

def get_note_by_id(note_id):
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT title, file_path FROM notes WHERE id = ?", (note_id,))
    note = cursor.fetchone()
    conn.close()
    return note


def search_notes(query):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Search by filename in 'file_path' column
    cursor.execute("SELECT file_path FROM notes WHERE file_path LIKE ?", ('%' + query + '%',))
    
    results = [os.path.basename(row["file_path"]) for row in cursor.fetchall()]  # Get only filenames
    conn.close()
    
    return results

def get_pending_messages_count():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM messages WHERE status = 'pending'")
        count = cursor.fetchone()[0]
        conn.close()
        return count
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return 0  # Return 0 if there's an error


# Home page
@app.route('/')
def home():
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Modified query to properly fetch notes with user information
        cursor.execute("""
            SELECT notes.*, users.username 
            FROM notes 
            JOIN users ON notes.user_id = users.id
            WHERE notes.file_path IS NOT NULL
            ORDER BY notes.id DESC
            LIMIT 3
        """)
        notes = cursor.fetchall()
        
        # Convert notes to list of dictionaries for easier template handling
        notes_list = []
        for note in notes:
            note_dict = dict(note)
            if note_dict['tags']:
                note_dict['tags'] = note_dict['tags'].strip()
                
                # Add a type field for styling
                tags_lower = note_dict['tags'].lower()
                if any(tag in tags_lower for tag in ['#html', '#css', '#javascript']):
                    note_dict['type'] = 'frontend'
                elif any(tag in tags_lower for tag in ['#python', '#flask']):
                    note_dict['type'] = 'backend'
                    
            notes_list.append(note_dict)
            
        conn.close()
        return render_template('index.html', notes=notes_list)
        
    except sqlite3.Error as err:
        print(f"Database error: {err}")  # Add logging for debugging
        return render_template('index.html', notes=[])
   
# Registration page
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('full_name')
        email = request.form.get('email')
        username = request.form.get('username')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        hashed_password = generate_password_hash(password)

        if not all([name, email, username, password, confirm_password]):
            flash('All fields are required!')
            return redirect(url_for('register'))

        if password != confirm_password:
            flash('Passwords do not match!')
            return redirect(url_for('register'))

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM users WHERE username = ? OR email = ?", (username, email))
            if cursor.fetchone():
                flash('Username or email already exists!')
                return redirect(url_for('register'))

            cursor.execute("INSERT INTO users (name, username, email, password) VALUES (?, ?, ?, ?)", 
                           (name, username, email, hashed_password))
            conn.commit()
            flash('Registration successful! You can now log in.')
            return redirect(url_for('login'))
        except sqlite3.Error as err:
            flash(f"Database error: {err}")
            return redirect(url_for('register'))
        finally:
            conn.close()

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session['user_id'] = user["id"]
            session['username'] = user["username"]
            
            # If request is AJAX (JavaScript fetch), return a simple success JSON
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify(success=True, redirect_url=url_for('profile'))
            
            return redirect(url_for('home'))
        else:
            # For AJAX login
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify(success=False, error="Invalid email or password"), 401
            
            # For normal login page (login.html)
            flash('Invalid email or password')
            return redirect(url_for('login'))

    return render_template('login.html')


@app.route('/ajax_login', methods=['POST'])
def ajax_login():
    email = request.form.get('email')
    password = request.form.get('password')

    user = User.query.filter_by(email=email).first()

    if user and check_password_hash(user.password, password):
        session['user_id'] = user.id
        session['username'] = user.username
        return jsonify(success=True)
    else:
        return jsonify(success=False, message="Invalid email or password")


@app.route('/profile')
def profile():
    if 'user_id' not in session:
        flash('Please login to view your profile')
        return redirect(url_for('login'))

    user = get_user_from_session()
    if not user:
        flash('User not found')
        return redirect(url_for('home'))

    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get notes with their average ratings
        cursor.execute("""
            SELECT 
                n.*,
                AVG(r.rating) as avg_rating,
                COUNT(r.id) as total_ratings
            FROM notes n
            LEFT JOIN ratings r ON n.id = r.note_id
            WHERE n.user_id = ?
            GROUP BY n.id
        """, (session['user_id'],))
        
        notes = cursor.fetchall()
        conn.close()
        
        return render_template('profile.html', user=user, notes=notes)
    except sqlite3.Error as e:
        flash(f'Database error: {str(e)}')
        return redirect(url_for('home'))

@app.route('/is_logged_in')
def is_logged_in():
    try:
        is_logged = 'user_id' in session
        return jsonify({
            "logged_in": is_logged,
            "username": session.get('username'),
            "email": session.get('email')
        })
    except Exception as e:
        return jsonify({
            "logged_in": False,
            "error": str(e)
        }), 500

    
@app.route('/leave_message', methods=['POST'])
def leave_message():
    name = request.form['name']
    email = request.form['email']
    subject = request.form['subject']
    message = request.form['message']

    if name and email and subject and message:
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("INSERT INTO messages (name, email, subject, message) VALUES (?, ?, ?, ?)",
                           (name, email, subject, message))
            conn.commit()
            conn.close()
            flash('Your message has been sent. Our admin will view and contact you back.')
        except Exception as e:
            flash('An error occurred while sending your message. Please try again.')
    else:
        flash('All fields are required.')

    return redirect(url_for('home'))  

@app.route('/get_user_details')
def get_user_details():
    if 'user_id' in session:
        user_data = {
            "name": "John Doe",  # Fetch from DB instead
            "email": "johndoe@example.com"
        }
        return jsonify(user_data)
    return jsonify({"error": "Not logged in"}), 401

@app.route('/upload_profile_picture', methods=['POST'])
def upload_profile_picture():
    if 'user_id' not in session:
        flash('Please login to upload a profile picture')
        return redirect(url_for('login'))

    if 'profile_pic' not in request.files:
        flash('No file part')
        return redirect(url_for('profile'))
    
    file = request.files['profile_pic']
    
    if file.filename == '':
        flash('No selected file')
        return redirect(url_for('profile'))

    if file and allowed_image(file.filename):
        try:
            filename = secure_filename(file.filename)
            # Save to the profile pictures folder instead of uploads
            file_path = os.path.join(PROFILE_PIC_FOLDER, filename)
            file.save(file_path)

            # Update the user's profile picture in the database
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET profile_picture = ? WHERE id = ?", 
                         (filename, session['user_id']))
            conn.commit()
            conn.close()

            flash('Profile picture updated successfully')
            return redirect(url_for('profile'))
        except Exception as e:
            flash(f'Error uploading profile picture: {str(e)}')
            return redirect(url_for('profile'))
    
    flash('Invalid file type. Only JPG, JPEG, and PNG files are allowed')
    return redirect(url_for('profile'))

@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify([])

    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Use DISTINCT to prevent duplicate results
        cursor.execute("""
            SELECT DISTINCT file_path 
            FROM notes 
            WHERE LOWER(file_path) LIKE LOWER(?) OR LOWER(tags) LIKE LOWER(?)
        """, (f'%{query}%', f'%{query}%'))
        
        # Use a set to ensure uniqueness of results
        results = list(set(row['file_path'] for row in cursor.fetchall()))
        conn.close()
        
        return jsonify(results)
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return jsonify([])

@app.route("/search_results")
def search_results():
    query = request.args.get("q", "").strip()
    if not query:
        return render_template("search_results.html", query="", results=[])

    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Use DISTINCT and case-insensitive search
        cursor.execute("""
            SELECT DISTINCT file_path 
            FROM notes 
            WHERE LOWER(file_path) LIKE LOWER(?) OR LOWER(tags) LIKE LOWER(?)
        """, (f'%{query}%', f'%{query}%'))
        
        # Use a set to ensure uniqueness of results
        results = list(set(row['file_path'] for row in cursor.fetchall()))
        conn.close()

        return render_template("search_results.html", query=query, results=results)
    
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return render_template("search_results.html", query=query, results=[])

def allowed_image(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in {'jpg', 'jpeg', 'png'}

@app.route('/upload_note', methods=['GET', 'POST'])
def upload_note():
    if 'user_id' not in session:
        flash('You must be logged in to upload notes.', 'error')
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file uploaded.', 'error')
            return redirect(url_for('upload_note'))

        file = request.files['file']
        tags = request.form.get('tags', '')
        
        # Process tags to handle multiple hashtags
        # Split by spaces first to separate multiple hashtags
        words = tags.split()
        processed_tags = []
        
        for word in words:
            # Remove any extra spaces and commas
            word = word.strip().strip(',')
            if word:
                # Add hashtag if it doesn't start with one
                if not word.startswith('#'):
                    word = f'#{word}'
                processed_tags.append(word)
        
        # Join with commas for database storage
        processed_tags = ','.join(processed_tags)

        if file.filename == '':
            flash('No selected file.', 'error')
            return redirect(url_for('upload_note'))

        if file and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)

            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("INSERT INTO notes (user_id, file_path, tags) VALUES (?, ?, ?)", 
                             (session['user_id'], filename, processed_tags))
                conn.commit()
                conn.close()
                
                flash('Note uploaded successfully!', 'success')
                return redirect(url_for('profile'))
            except sqlite3.Error as e:
                flash(f"Database error: {str(e)}", 'error')
                return redirect(url_for('upload_note'))
        else:
            flash('Invalid file type. Allowed: PDF, DOCX, PPTX.', 'error')
            return redirect(url_for('upload_note'))
    
    return render_template('upload_note.html')


@app.route('/notes/tag/<tag>')
def notes_by_tag(tag):
    if 'user_id' not in session:
        flash('Please login to view notes')
        return redirect(url_for('login'))
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Add hashtag if not present
        search_tag = tag if tag.startswith('#') else f'#{tag}'
        
        # Modified query to search for tags more effectively
        cursor.execute("""
            SELECT notes.*, users.username 
            FROM notes 
            JOIN users ON notes.user_id = users.id
            WHERE 
                tags LIKE ? OR               /* Exact match */
                tags LIKE ? OR               /* Tag at start */
                tags LIKE ? OR               /* Tag in middle */
                tags LIKE ?                  /* Tag at end */
            ORDER BY notes.id DESC
        """, (
            search_tag,                      # Exact match
            f'{search_tag},%',              # Tag at start
            f'%,{search_tag},%',            # Tag in middle
            f'%,{search_tag}'               # Tag at end
        ))
        
        notes = cursor.fetchall()
        conn.close()
        
        return render_template('tagged_notes.html', 
                             notes=notes, 
                             current_tag=search_tag)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('home'))
    
@app.route('/category/<category>')
def category_notes(category):
    if 'user_id' not in session:
        flash('Please login to view notes')
        return redirect(url_for('login'))
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Add hashtag if not present
        search_tag = category if category.startswith('#') else f'#{category}'
        
        # Query to get all notes with the category tag
        cursor.execute("""
            SELECT notes.*, users.username 
            FROM notes 
            JOIN users ON notes.user_id = users.id
            WHERE 
                tags = ? OR                  /* Exact match */
                tags LIKE ? OR               /* Tag at start */
                tags LIKE ? OR               /* Tag in middle */
                tags LIKE ?                  /* Tag at end */
            ORDER BY notes.id DESC
        """, (
            search_tag,                      # Exact match
            f'{search_tag},%',              # Tag at start
            f'%,{search_tag},%',            # Tag in middle
            f'%,{search_tag}'               # Tag at end
        ))
        
        notes = cursor.fetchall()
        conn.close()
        
        return render_template('category_notes.html', 
                             notes=notes, 
                             category=category)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('category'))

@app.route('/update_profile_picture', methods=['POST'])
def update_profile_picture():
    if 'user_id' not in session:
        return {'success': False, 'message': 'You need to log in first!'}

    if 'file' not in request.files:
        return {'success': False, 'message': 'No file uploaded'}

    file = request.files['file']
    if file and allowed_image(file.filename):
        filename = secure_filename(file.filename)
        file_path = os.path.join(PROFILE_PIC_FOLDER, filename)
        file.save(file_path)

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET profile_picture = ? WHERE id = ?", (filename, session['user_id']))
            conn.commit()
            return {'success': True}
        except sqlite3.Error as err:
            return {'success': False, 'message': f"Database error: {err}"}
        finally:
            conn.close()
    else:
        return {'success': False, 'message': 'Invalid file type. Allowed types are .jpg, .jpeg, .png'}


@app.route("/view_note/<filename>")
def view_note(filename):
    if 'user_id' not in session:
        flash('Please login to view notes', 'error')
        return redirect(url_for('login'))
    
    try:
        # Get the full file path
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        if not os.path.exists(file_path):
            flash('File not found', 'error')
            return redirect(url_for('home'))
        
        # Get note information from database
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT notes.*, users.username 
            FROM notes 
            JOIN users ON notes.user_id = users.id 
            WHERE notes.file_path = ?
        """, (filename,))
        note = cursor.fetchone()
        conn.close()
        
        if not note:
            flash('Note not found in database', 'error')
            return redirect(url_for('home'))
        
        # Read file content based on file type
        content = None
        if filename.lower().endswith(('.txt', '.md')):
            with open(file_path, 'r', encoding='utf-8', errors='replace') as file:
                content = file.read()
        
        return render_template('view_note.html', 
                             filename=filename,
                             content=content,
                             note=note)
                             
    except Exception as e:
        flash(f'Error accessing note: {str(e)}', 'error')
        return redirect(url_for('home'))
    
@app.route('/download/<filename>')
def download_file(filename):
    if 'user_id' not in session:
        return jsonify({"error": "Unauthorized access. Please log in.", "redirect": url_for('login')}), 401

    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    
    if not os.path.exists(file_path):
        return jsonify({"error": "File not found."}), 404

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM notes WHERE file_path = ?", (filename,))
    note = cursor.fetchone()
    conn.close()

    if not note:
        return jsonify({"error": "Unauthorized access. You cannot download this file."}), 403

    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

# Remove or update these routes as they're not secure
# @app.route('/sendfile/<path:filename>')
# def send_file(filename):
#     if 'user_id' not in session:
#         return jsonify({
#             "error": "Please login to download files",
#             "redirect": url_for('login')
#         }), 401
#     return send_file(filename, as_attachment=True)

# @app.route('/downloadnote/<path:note_id>')
# def download_note(note_id):
#     if 'user_id' not in session:
#         return jsonify({
#             "error": "Please login to download files",
#             "redirect": url_for('login')
#         }), 401
#     return send_file(note_id, as_attachment=True)

@app.route('/download/<int:note_id>')
def download_note(note_id):
    note = Note.query.get(note_id)  # Fetch the note from the database
    if not note:
        return "Note not found", 404

    file_path = os.path.join('uploads', note.filename)  # Adjust path as needed
    return send_file(file_path, as_attachment=True)

@app.route('/category')
def category():
    return render_template('category.html')# Create a category.html template if needed

@app.route('/about')
def about():
    return render_template('about.html')  # Create an about.html template if needed

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.')
    return redirect(url_for('home'))

# Route to delete a note
@app.route('/delete/<int:note_id>', methods=['POST'])
def delete_note(note_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM notes WHERE id = ?", (note_id,))
        note = cursor.fetchone()

        if not note:
            flash('Note not found!')
            return redirect(url_for('home'))

        # Delete note file from the server
        file_path = note[2]  # Assuming the file path is in the 3rd column
        if os.path.exists(os.path.join(UPLOAD_FOLDER, file_path)):
            os.remove(os.path.join(UPLOAD_FOLDER, file_path))

        # Delete note from the database
        cursor.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        conn.commit()
        conn.close()

        flash('Note deleted successfully!')
        return redirect(url_for('home'))
    except sqlite3.Error as err:
        flash(f"Database error: {err}")
        return redirect(url_for('home'))
    except Exception as e:
        flash(f"Error: {e}")
        return redirect(url_for('home'))

@app.route('/rate_note', methods=['POST'])
def rate_note():
    if 'user_id' not in session:
        return jsonify({"error": "Please login to rate notes"}), 401
    
    note_id = request.json.get('note_id')
    rating = request.json.get('rating')
    
    if not note_id or not rating or not isinstance(rating, int) or rating < 1 or rating > 5:
        return jsonify({"error": "Invalid rating"}), 400
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Check if user has already rated this note
        cursor.execute("""
            INSERT OR REPLACE INTO ratings (note_id, user_id, rating)
            VALUES (?, ?, ?)
        """, (note_id, session['user_id'], rating))
        
        conn.commit()
        
        # Get average rating for the note
        cursor.execute("""
            SELECT AVG(rating) as avg_rating, COUNT(*) as total_ratings
            FROM ratings
            WHERE note_id = ?
        """, (note_id,))
        
        result = cursor.fetchone()
        avg_rating = round(result[0], 1) if result[0] else 0
        total_ratings = result[1]
        
        conn.close()
        
        return jsonify({
            "success": True,
            "avg_rating": avg_rating,
            "total_ratings": total_ratings
        })
        
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.route('/get_note_rating/<int:note_id>')
def get_note_rating(note_id):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Get average rating and user's rating if they've rated
        cursor.execute("""
            SELECT 
                AVG(r.rating) as avg_rating,
                COUNT(*) as total_ratings,
                (SELECT rating FROM ratings 
                 WHERE note_id = ? AND user_id = ?) as user_rating
            FROM ratings r
            WHERE r.note_id = ?
        """, (note_id, session.get('user_id'), note_id))
        
        result = cursor.fetchone()
        conn.close()
        
        return jsonify({
            "avg_rating": round(result[0], 1) if result[0] else 0,
            "total_ratings": result[1],
            "user_rating": result[2] if result[2] else 0
        })
        
    except sqlite3.Error as e:
        return jsonify({"error": str(e)}), 500

@app.route('/test_session')
def test_session():
    if 'user_id' in session:
        return jsonify({"status": "Logged in", "user_id": session['user_id']})
    else:
        return jsonify({"status": "Not logged in"})

# Admin routes
@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Replace with your actual admin credentials
        if username == "admin" and password == "admin123":
            session['admin_logged_in'] = True
            return redirect(url_for('admin_home'))
        else:
            flash('Invalid admin credentials')
            return redirect(url_for('admin_login'))
    
    return render_template('admin.html')

@app.route('/admin/home')
def admin_home():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get all users
        cursor.execute("SELECT * FROM users")
        users = cursor.fetchall()
        
        # Get all notes with user information
        cursor.execute("""
            SELECT notes.*, users.username 
            FROM notes 
            JOIN users ON notes.user_id = users.id
        """)
        notes = cursor.fetchall()
        
        # Get count of pending reports
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM reports
            WHERE status = 'pending'
        """)
        pending_reports = cursor.fetchone()
        pending_reports_count = pending_reports['count'] if pending_reports else 0
        
        # Get count of pending messages
        pending_messages_count = get_pending_messages_count()
        
        # Get admin users for the settings section
        cursor.execute("SELECT * FROM admin_users")
        admin_users = cursor.fetchall()
        
        # Get reviews with usernames
        cursor.execute("""
            SELECT r.*, u.username
            FROM reviews r
            JOIN users u ON r.user_id = u.id
            ORDER BY r.created_at DESC
        """)
        reviews = cursor.fetchall()

        cursor.execute("SELECT SUM(downloads) FROM notes")
        downloads_count = cursor.fetchone()[0] or 0

        cursor.execute("SELECT AVG(rating) FROM reviews")
        avg_rating = cursor.fetchone()[0] or 0

        
        conn.close()
        
        return render_template('admin_home.html', 
                        users=users, 
                        notes=notes,
                        admin_users=admin_users,
                        reviews=reviews,
                        pending_reports_count=pending_reports_count,
                        pending_messages_count=pending_messages_count,
                        downloads_count=downloads_count,
                        avg_rating=avg_rating)  # Add avg_rating in next step
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_login'))

@app.route("/submit_review", methods=["POST"])
def submit_review():
    if "user_id" not in session:
        return jsonify({"success": False, "message": "You need to login first!"}), 401

    data = request.json
    rating = data.get("rating")
    review_text = data.get("review_text", "")

    if not rating:
        return jsonify({"success": False, "message": "Rating is required!"}), 400

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO reviews (user_id, rating, review_text) VALUES (?, ?, ?)", 
                       (session["user_id"], rating, review_text))
        conn.commit()
        conn.close()

        return jsonify({"success": True, "message": "Review submitted successfully!"})
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": f"Database error: {e}"})

@app.route('/admin/delete/user/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Delete user's notes first
        cursor.execute("DELETE FROM notes WHERE user_id = ?", (user_id,))
        
        # Then delete the user
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        
        conn.commit()
        conn.close()
        
        flash('User and associated notes deleted successfully')
        return redirect(url_for('admin_home'))
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_home'))

@app.route('/admin/delete/note/<int:note_id>', methods=['POST'])
def admin_delete_note(note_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get note information first
        cursor.execute("SELECT file_path FROM notes WHERE id = ?", (note_id,))
        note = cursor.fetchone()
        
        if note:
            # Delete the file from storages
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], note[0])
            if os.path.exists(file_path):
                os.remove(file_path)
            
            # Delete note from database
            cursor.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            conn.commit()
            
            flash('Note deleted successfully')
        else:
            flash('Note not found')
            
        conn.close()
        return redirect(url_for('admin_home'))
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_home'))

@app.route('/admin/user/<int:user_id>')
def admin_user_details(user_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get user details
        cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            flash('User not found')
            return redirect(url_for('admin_home'))
        
        # Get user's notes with ratings
        cursor.execute("""
            SELECT 
                notes.*,
                AVG(ratings.rating) as avg_rating,
                COUNT(DISTINCT ratings.id) as total_ratings
            FROM notes
            LEFT JOIN ratings ON notes.id = ratings.note_id
            WHERE notes.user_id = ?
            GROUP BY notes.id
        """, (user_id,))
        
        notes = cursor.fetchall()
        conn.close()
        
        return render_template('admin_user_details.html', user=user, notes=notes)
        
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_home'))

@app.route('/admin/messages')
def admin_messages():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM messages
            ORDER BY 
                CASE status 
                    WHEN 'pending' THEN 1
                    WHEN 'read' THEN 2
                    WHEN 'resolved' THEN 3
                END,
                created_at DESC
        """)
        messages = cursor.fetchall()
        
        # Get count of pending reports for the sidebar
        pending_reports_count = get_pending_reports_count()
        
        conn.close()
        
        return render_template('admin_messages.html', 
                             messages=messages,
                             pending_reports_count=pending_reports_count,
                             pending_messages_count=get_pending_messages_count())
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_home'))

@app.route('/admin/reports')
def admin_reports():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Fetch all reports
        cursor.execute("""
            SELECT r.* 
            FROM reports r
            ORDER BY 
                CASE r.status 
                    WHEN 'pending' THEN 1
                    WHEN 'reviewed' THEN 2
                    WHEN 'resolved' THEN 3
                END,
                r.created_at DESC
        """)
        reports = cursor.fetchall()

        # Get note details for each report
        note_details = {}
        for report in reports:
            cursor.execute("""
                SELECT n.*, u.username 
                FROM notes n
                JOIN users u ON n.user_id = u.id
                WHERE n.id = ?
            """, (report['note_id'],))
            note = cursor.fetchone()
            if note:
                note_details[report['note_id']] = note

        # Get user details for each reporter
        user_details = {}
        for report in reports:
            cursor.execute("SELECT * FROM users WHERE id = ?", (report['user_id'],))
            user = cursor.fetchone()
            if user:
                user_details[report['user_id']] = user

        # Get the count of pending reports
        pending_reports_count = get_pending_reports_count()
        
        # Get the count of pending messages
        pending_messages_count = get_pending_messages_count()

        conn.close()

        return render_template('admin_reports.html', 
                              reports=reports, 
                              note_details=note_details,
                              user_details=user_details,
                              pending_reports_count=pending_reports_count,
                              pending_messages_count=pending_messages_count)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_login'))

@app.route("/admin/reviews")
def admin_reviews():
    if "admin_id" not in session:  # Ensure only admins can view
        return redirect(url_for("admin_login"))

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT reviews.id, users.username, users.email, reviews.rating, 
               COALESCE(reviews.review_text, ''), reviews.created_at 
        FROM reviews 
        JOIN users ON reviews.user_id = users.id
    """)
    reviews = cursor.fetchall()
    conn.close()

    # Convert rating to float and ensure review text is not None
    formatted_reviews = []
    for review in reviews:
        formatted_reviews.append((
            review[0],  # Review ID
            review[1],  # Username
            review[2],  # Email
            float(review[3]),  # Convert rating to float
            review[4] if review[4] else "No review provided",  # Handle empty review text
            review[5],  # Created At
        ))

    return render_template("admin_home.html", reviews=formatted_reviews)

# Messages API route (to add messages)
@app.route('/add_message', methods=['POST'])
def add_message():
    if 'user_id' not in session:
        return jsonify({"error": "Not logged in"}), 401

    message = request.form.get('message')
    if not message:
        return jsonify({"error": "Message cannot be empty"}), 400

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO messages (user_id, message) VALUES (?, ?)", (session['user_id'], message))
        conn.commit()
        conn.close()
        return jsonify({"success": "Message added successfully"})
    except sqlite3.Error as e:
        return jsonify({"error": f"Database error: {str(e)}"}), 500


@app.route("/admin/delete_review/<int:review_id>", methods=["POST"])
def delete_review(review_id):
    if "admin_id" not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        conn.commit()
        conn.close()
        return jsonify({"success": True})
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": str(e)})


# Add these routes for report functionality
@app.route('/report_note', methods=['POST'])
def report_note():
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "Please login to report notes"}), 401

    try:
        data = request.get_json()
        note_id = data.get('note_id')
        report_type = data.get('report_type')
        description = data.get('description', '')

        if not note_id or not report_type:
            return jsonify({"success": False, "message": "Missing required fields"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if note exists
        cursor.execute("SELECT id FROM notes WHERE id = ?", (note_id,))
        if not cursor.fetchone():
            return jsonify({"success": False, "message": "Note not found"}), 404

        # Insert report
        cursor.execute("""
            INSERT INTO reports (note_id, user_id, report_type, description, created_at)
            VALUES (?, ?, ?, ?, datetime('now'))
        """, (note_id, session['user_id'], report_type, description))
        
        conn.commit()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Report submitted successfully"
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "message": f"Error submitting report: {str(e)}"
        }), 500

# @app.route('/admin/reports')
# def admin_reports():
#     if not session.get('admin_logged_in'):
#         return redirect(url_for('admin_login'))

#     try:
#         conn = get_db_connection()
#         cursor = conn.cursor()
        
#         # Get all reports with related information
#         cursor.execute("""
#             SELECT 
#                 r.*,
#                 n.file_path as note_name,
#                 u1.username as note_owner_name,
#                 u2.username as reporter_name
#             FROM reports r
#             JOIN notes n ON r.note_id = n.id
#             JOIN users u1 ON n.user_id = u1.id
#             JOIN users u2 ON r.user_id = u2.id
#             ORDER BY 
#                 CASE r.status 
#                     WHEN 'pending' THEN 1
#                     WHEN 'reviewed' THEN 2
#                     WHEN 'resolved' THEN 3
#                 END,
#                 r.created_at DESC
#         """)
        
#         reports = cursor.fetchall()
#         conn.close()
        
#         return render_template('admin_reports.html', reports=reports)
        
#     except sqlite3.Error as e:
#         flash(f"Database error: {str(e)}")
#         return redirect(url_for('admin_home'))

@app.route('/admin/reports/pending')
def admin_pending_reports():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Fetch only pending reports
        cursor.execute("SELECT * FROM reports WHERE status = 'pending'")
        pending_reports = cursor.fetchall()

        pending_reports_count = len(pending_reports)

        conn.close()

        return render_template('admin_pending_reports.html', 
                               reports=pending_reports,
                               pending_reports_count=pending_reports_count)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_login'))


@app.route('/admin/review_report/<int:report_id>', methods=['POST'])
def review_report(report_id):
    if not session.get('admin_logged_in'):
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE reports 
            SET status = 'reviewed',
                reviewed_at = datetime('now')
            WHERE id = ?
        """, (report_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            "success": True,
            "message": "Report marked as reviewed"
        })
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/admin/reports/resolved')
def admin_resolved_reports():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Fetch only resolved reports
        cursor.execute("SELECT * FROM reports WHERE status = 'resolved'")
        resolved_reports = cursor.fetchall()

        resolved_reports_count = len(resolved_reports)

        conn.close()

        return render_template('admin_resolved_reports.html', 
                               reports=resolved_reports,
                               resolved_reports_count=resolved_reports_count)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_login'))


@app.route('/admin/resolve_report/<int:report_id>', methods=['POST'])
def resolve_report(report_id):
    if not session.get('admin_logged_in'):
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE reports 
            SET status = 'resolved',
                resolved_at = datetime('now')
            WHERE id = ?
        """, (report_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            "success": True,
            "message": "Report resolved successfully"
        })
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/admin/delete_report/<int:report_id>', methods=['POST'])
def delete_report(report_id):
    if not session.get('admin_logged_in'):
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        conn.commit()
        conn.close()
        
        return jsonify({
            "success": True,
            "message": "Report deleted successfully"
        })
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/admin/messages/pending')
def admin_pending_messages():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Fetch only pending messages
        cursor.execute("SELECT * FROM messages WHERE status = 'pending'")
        pending_messages = cursor.fetchall()

        pending_messages_count = len(pending_messages)

        conn.close()

        return render_template('admin_pending_messages.html', 
                               messages=pending_messages,
                               pending_messages_count=pending_messages_count)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_login'))
    
@app.route('/admin/messages/resolved')
def admin_resolved_messages():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Fetch only resolved messages
        cursor.execute("SELECT * FROM messages WHERE status = 'resolved'")
        resolved_messages = cursor.fetchall()

        resolved_messages_count = len(resolved_messages)

        conn.close()

        return render_template('admin_resolved_messages.html', 
                               messages=resolved_messages,
                               resolved_messages_count=resolved_messages_count)
    except sqlite3.Error as e:
        flash(f"Database error: {str(e)}")
        return redirect(url_for('admin_login'))

@app.route('/admin/update_message_status/<int:message_id>', methods=['POST'])
def update_message_status(message_id):
    if not session.get('admin_logged_in'):
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    try:
        data = request.get_json()
        new_status = data.get('status')
        
        if new_status not in ['read', 'resolved']:
            return jsonify({"success": False, "message": "Invalid status"}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE messages 
            SET status = ? 
            WHERE id = ?
        """, (new_status, message_id))
        conn.commit()
        conn.close()
        
        return jsonify({"success": True})
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/admin/delete_message/<int:message_id>', methods=['POST'])
def delete_message(message_id):
    if not session.get('admin_logged_in'):
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM messages WHERE id = ?", (message_id,))
        conn.commit()
        conn.close()
        
        return jsonify({"success": True})
    except sqlite3.Error as e:
        return jsonify({"success": False, "message": str(e)}), 500

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_login'))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'pdf', 'docx', 'pptx'}

def allowed_image(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'jpg', 'jpeg', 'png'}

if __name__ == '__main__':
    app.run(debug=True, port=3009)
