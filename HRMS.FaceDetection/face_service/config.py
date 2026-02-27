import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Base configuration"""
    FLASK_ENV = os.getenv('FLASK_ENV', 'development')
    DEBUG = os.getenv('DEBUG', False)
    
    # Face Detection
    # 0.6 is the default Euclidean distance threshold. Lower = stricter.
    # 'hog' is faster for CPU; 'cnn' is more accurate but requires GPU.
    FACE_DETECTION_TOLERANCE = float(os.getenv('FACE_DETECTION_TOLERANCE', 0.6))
    FACE_DETECTION_MODEL = os.getenv('FACE_DETECTION_MODEL', 'hog')
    
    # Database
    DB_HOST = os.getenv('DB_HOST', 'localhost')
    DB_PORT = os.getenv('DB_PORT', 5432)
    DB_NAME = os.getenv('DB_NAME', 'hrms_attendance')
    DB_USER = os.getenv('DB_USER', 'face_recognition')
    DB_PASSWORD = os.getenv('DB_PASSWORD', 'YourSecurePassword123')
    
    DB_CONNECTION_STRING = (
        f'postgresql://{DB_USER}:{DB_PASSWORD}@'
        f'{DB_HOST}:{DB_PORT}/{DB_NAME}'
    )
    
    # File uploads
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
    KNOWN_FACES_FOLDER = os.path.join(os.path.dirname(__file__), 'known_faces')
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
    
    # Create folders if they don't exist
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    os.makedirs(KNOWN_FACES_FOLDER, exist_ok=True)

class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}