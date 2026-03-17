from pymongo import MongoClient
import datetime
from werkzeug.security import generate_password_hash

c = MongoClient('mongodb://localhost:27017/')
db = c['AI_Fake_News_Detection_Platform']
db['users'].update_one(
    {'username': 'admin'},
    {'$set': {
        'email': 'admin@truthguard.com', 
        'password': generate_password_hash('admin123'), 
        'role': 'admin', 
        'created_at': datetime.datetime.now(datetime.timezone.utc)
    }}, 
    upsert=True
)
print("CREATED ADMIN USER!")
