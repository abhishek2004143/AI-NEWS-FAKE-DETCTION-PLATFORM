import os
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from pymongo import MongoClient
import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from bson.objectid import ObjectId
from ml_engine import FakeNewsModel

app = Flask(__name__)
app.secret_key = 'fake_news_secret_key_change_me_in_prod'

# Initialize ML Model
print("Loading ML model...")
fake_news_model = FakeNewsModel()

# MongoDB Configuration
try:
    # User-provided URI
    requested_uri = 'mongodb://localhost:27017/AI Fake News Detection Platform'
    
    # We use the base URI for the client
    client = MongoClient('mongodb://localhost:27017/', serverSelectionTimeoutMS=2000)
    client.server_info()
    
    # Sanitize database name (Spaces are not allowed in MongoDB database names)
    db_name = 'AI_Fake_News_Detection_Platform'
    db = client[db_name]
    
    users_collection = db['users']
    news_collection = db['news_queries']
    print("=" * 60)
    print("[OK] MONGODB CONNECTED SUCCESSFULLY!")
    print(f"[OK] ALL DATA IS BEING STORED IN DATABASE: '{db_name}'")
    print("[INFO] (Please open this specific database in MongoDB Compass)")
    print("=" * 60)
except Exception as e:
    print("=" * 60)
    print(f"[ERROR] Failed to connect to MongoDB: {e}")
    print("=" * 60)
    db = None
    users_collection = None
    news_collection = None

@app.route('/')
def home():
    total_verified = 0
    fake_detected = 0
    real_detected = 0
    accuracy_rate = 94.2
    text_count = 0
    url_count = 0
    date_labels = []
    traffic_data = []
    
    if db is not None:
        total_verified = news_collection.count_documents({})
        fake_detected = news_collection.count_documents({"prediction": "FAKE"})
        real_detected = total_verified - fake_detected
        text_count = news_collection.count_documents({"content_type": "text"})
        url_count = news_collection.count_documents({"content_type": "url"})
        
        # Calculate last 7 days of traffic for chart
        import datetime as dt
        today = dt.datetime.now(dt.timezone.utc).date()
        for i in range(6, -1, -1):
            day = today - dt.timedelta(days=i)
            start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
            end = dt.datetime.combine(day, dt.time.max, tzinfo=dt.timezone.utc)
            count = news_collection.count_documents({"timestamp": {"$gte": start, "$lte": end}})
            date_labels.append(day.strftime("%b %d"))
            traffic_data.append(count)
        
    return render_template('home.html',
        total=total_verified,
        fake=fake_detected,
        real=real_detected,
        acc=accuracy_rate,
        text_count=text_count,
        url_count=url_count,
        date_labels=date_labels,
        traffic_data=traffic_data
    )

@app.route('/dashboard')
def dashboard():
    if 'user_id' in session:
        user_queries = []
        if db is not None:
            user_queries = list(news_collection.find({'user_id': session.get('user_id')}).sort("timestamp", -1).limit(5))
        return render_template('index.html', user=session.get('username'), role=session.get('role'), recent_queries=user_queries)
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        phone = request.form.get('phone')

        if users_collection is None:
            flash("Database connection error. Try again later.", "danger")
            return redirect(url_for('register'))

        if users_collection.find_one({'$or': [{'username': username}, {'email': email}]}):
            flash("Username or email already exists", "danger")
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password)
        
        is_first_user = users_collection.count_documents({}) == 0
        user_role = 'admin' if is_first_user else 'user'
        
        user_data = {
            'username': username,
            'email': email,
            'password': hashed_password,
            'phone': phone,
            'role': user_role,
            'created_at': datetime.datetime.now(datetime.timezone.utc)
        }
        
        users_collection.insert_one(user_data)
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if users_collection is None:
            flash("Database connection error. Try again later.", "danger")
            return redirect(url_for('login'))

        # Check by username or email
        user = users_collection.find_one({'$or': [{'username': username}, {'email': username}]})

        if user and check_password_hash(user['password'], password):
            if user.get('role') == 'admin':
                flash("Admin accounts must use the Admin Login portal.", "danger")
                return redirect(url_for('login'))
                
            session['user_id'] = str(user['_id'])
            session['username'] = user['username']
            session['role'] = user.get('role', 'user')
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid credentials", "danger")

    return render_template('login.html')

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if users_collection is None:
            flash("Database connection error. Try again later.", "danger")
            return redirect(url_for('admin_login'))

        user = users_collection.find_one({'$or': [{'username': username}, {'email': username}]})

        if user and check_password_hash(user['password'], password):
            if user.get('role') != 'admin':
                flash("Access denied. Admin privileges required.", "danger")
                return redirect(url_for('admin_login'))
                
            session['user_id'] = str(user['_id'])
            session['username'] = user['username']
            session['role'] = 'admin'
            return redirect(url_for('admin'))
        else:
            flash("Invalid admin credentials", "danger")

    return render_template('admin_login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    user_queries = []
    user_info = None
    user_fake_count = 0
    user_real_count = 0
    
    if db is not None:
        user_info = users_collection.find_one({"_id": ObjectId(session['user_id'])})
        user_queries = list(news_collection.find({'user_id': session.get('user_id')}).sort("timestamp", -1))
        
        # Calculate visualization variables
        user_fake_count = sum(1 for q in user_queries if q.get('prediction') == 'FAKE')
        user_real_count = len(user_queries) - user_fake_count
        
    return render_template('profile.html', user=session.get('username'), role=session.get('role'), queries=user_queries, user_info=user_info, fake_count=user_fake_count, real_count=user_real_count)

@app.route('/profile/delete_query/<query_id>', methods=['POST'])
def profile_delete_query(query_id):
    if 'user_id' not in session:
        return jsonify({"error": "Unauthorized"}), 403
        
    if news_collection is not None:
        # Ensure the user only deletes their own query
        news_collection.delete_one({"_id": ObjectId(query_id), "user_id": session.get('user_id')})
        flash('Query removed from your history.', 'success')
    return redirect(url_for('profile'))

@app.route('/predict', methods=['POST'])
def predict():
    data = request.json
    text_to_analyze = ""
    
    if data.get('type') == 'text':
        text_to_analyze = data.get('content', '')
    elif data.get('type') == 'url':
        url = data.get('url', '')
        # Simplistic parsing of URL to analyze words inside URL path
        text_to_analyze = url.replace('-', ' ').replace('/', ' ').replace('http:', '').replace('https:', '')
    
    if not text_to_analyze.strip():
        return jsonify({"error": "No valid content provided."}), 400
        
    try:
        prediction, confidence = fake_news_model.predict(text_to_analyze)
        
        # Store query in DB asynchronously ideally, but doing it synchronously here
        if news_collection is not None:
            user_id = session.get('user_id', 'anonymous')
            news_collection.insert_one({
                'user_id': user_id,
                'content_type': data.get('type'),
                'content': data.get('content') or data.get('url'),
                'prediction': prediction,
                'confidence': confidence,
                'timestamp': datetime.datetime.now(datetime.timezone.utc)
            })

        return jsonify({
            "prediction": prediction,
            "confidence": confidence
        })
    except Exception as e:
        print(f"Prediction Error: {e}")
        return jsonify({"error": "Failed to process the request."}), 500

@app.route('/admin')
def admin():
    if 'user_id' not in session or session.get('role') != 'admin':
        flash("Access denied. Admin privileges required.", "danger")
        return redirect(url_for('dashboard'))

    total_queries = 0
    fake_count = 0
    real_count = 0
    text_count = 0
    url_count = 0
    user_count = 0
    queries = []
    users = []
    date_labels = []
    traffic_data = []
    
    if db is not None:
        total_queries = news_collection.count_documents({})
        fake_count = news_collection.count_documents({"prediction": "FAKE"})
        real_count = total_queries - fake_count
        
        text_count = news_collection.count_documents({"content_type": "text"})
        url_count = news_collection.count_documents({"content_type": "url"})
        
        user_count = users_collection.count_documents({})
        queries = list(news_collection.find().sort("timestamp", -1).limit(20))
        users = list(users_collection.find().sort("created_at", -1).limit(20))
        
        # Calculate last 7 days of traffic
        import datetime as dt # just to be safe
        today = dt.datetime.now(dt.timezone.utc).date()
        for i in range(6, -1, -1):
            day = today - dt.timedelta(days=i)
            start = dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc)
            end = dt.datetime.combine(day, dt.time.max, tzinfo=dt.timezone.utc)
            count = news_collection.count_documents({"timestamp": {"$gte": start, "$lte": end}})
            date_labels.append(day.strftime("%b %d"))
            traffic_data.append(count)
        
    return render_template(
        'admin.html',
        total_queries=total_queries,
        fake_count=fake_count,
        real_count=real_count,
        text_count=text_count,
        url_count=url_count,
        user_count=user_count,
        queries=queries,
        users=users,
        date_labels=date_labels,
        traffic_data=traffic_data,
        accuracy_score=94.2 # mock metric for now
    )

@app.route('/admin/delete_query/<query_id>', methods=['POST'])
def delete_query(query_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return jsonify({"error": "Unauthorized"}), 403
        
    if news_collection is not None:
        news_collection.delete_one({"_id": ObjectId(query_id)})
        flash('Query deleted successfully.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/delete_user/<user_id>', methods=['POST'])
def delete_user(user_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return jsonify({"error": "Unauthorized"}), 403
        
    # Prevent self-deletion
    if user_id == session.get('user_id'):
        flash('You cannot delete your own admin account.', 'danger')
        return redirect(url_for('admin'))

    if users_collection is not None:
        users_collection.delete_one({"_id": ObjectId(user_id)})
        flash('User deleted successfully.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/make_admin/<user_id>', methods=['POST'])
def make_admin(user_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return jsonify({"error": "Unauthorized"}), 403
        
    if users_collection is not None:
        users_collection.update_one({"_id": ObjectId(user_id)}, {"$set": {"role": "admin"}})
        flash('User role updated to admin.', 'success')
    return redirect(url_for('admin'))

if __name__ == '__main__':
     app.run(debug=True)
