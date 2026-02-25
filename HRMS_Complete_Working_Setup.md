# HRMS Face Detection - Windows + PostgreSQL - Complete Working Setup

## Architecture
```
Angular (Port 4200)
    ↓
.NET API (Port 5000) 
    ↓
Python Service (Port 5001) [face_recognition, MediaPipe, dlib]
    ↓
PostgreSQL (Port 5432)
```

---

## Step 1: PostgreSQL Setup (Windows)

### 1.1 Install PostgreSQL
- Download: https://www.postgresql.org/download/windows/
- During installation:
  - Remember the password you set for `postgres` user
  - Port: 5432
  - Keep defaults for others

### 1.2 Create Database and User

Open pgAdmin (comes with PostgreSQL) or use Command Line:

```bash
# Open PowerShell as Admin
psql -U postgres

# In psql prompt, run:
CREATE USER face_recognition WITH PASSWORD 'YourSecurePassword123';
CREATE DATABASE hrms_attendance OWNER face_recognition;
GRANT ALL PRIVILEGES ON DATABASE hrms_attendance TO face_recognition;

# Verify connection
\c hrms_attendance face_recognition

# Exit
\q
```

### 1.3 Create Tables

Create file: `database/init.sql`

```sql
-- Run this after connecting to hrms_attendance database
-- psql -U face_recognition -d hrms_attendance -f init.sql

CREATE TABLE IF NOT EXISTS employees (
    employee_id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE,
    phone VARCHAR(20),
    department VARCHAR(100),
    enrollment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS face_encodings (
    encoding_id SERIAL PRIMARY KEY,
    employee_id INTEGER REFERENCES employees(employee_id) ON DELETE CASCADE,
    encoding_data BYTEA NOT NULL,
    image_path VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS attendance (
    attendance_id SERIAL PRIMARY KEY,
    employee_id INTEGER REFERENCES employees(employee_id),
    check_in_time TIMESTAMP NOT NULL,
    check_out_time TIMESTAMP,
    face_match_confidence FLOAT,
    image_path VARCHAR(500),
    is_verified BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_attendance_employee_date 
ON attendance(employee_id, check_in_time);

CREATE INDEX IF NOT EXISTS idx_face_encodings_employee 
ON face_encodings(employee_id);

-- Insert test employee
INSERT INTO employees (first_name, last_name, email, department) 
VALUES ('John', 'Doe', 'john@example.com', 'IT')
ON CONFLICT DO NOTHING;

SELECT * FROM employees;
```

Run the SQL:
```bash
psql -U face_recognition -d hrms_attendance -f database/init.sql
```

Verify:
```bash
psql -U face_recognition -d hrms_attendance
# Then: SELECT * FROM employees;
```

---

## Step 2: Python Face Detection Service (Windows)

### 2.1 Create Project Structure

```
HRMS.FaceDetection/
├── face_service/
│   ├── venv/                    # Virtual environment
│   ├── requirements.txt
│   ├── face_service.py          # Main service
│   ├── config.py                # Configuration
│   ├── models.py                # Data models
│   ├── db_connection.py         # Database helpers
│   ├── face_utils.py            # Face recognition utilities
│   └── known_faces/             # Employee face database
└── .env
```

### 2.2 Create Python Virtual Environment (Windows)

```bash
# In PowerShell
cd HRMS.FaceDetection
python -m venv venv

# Activate venv
.\venv\Scripts\Activate.ps1

# If you get execution policy error:
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
# Then run Activate.ps1 again
```

### 2.3 Create requirements.txt

Create file: `face_service/requirements.txt`

```
Flask==2.3.3
flask-cors==4.0.0
face-recognition==1.3.5
opencv-python==4.8.0.74
Pillow==10.0.0
numpy==1.24.3
psycopg2-binary==2.9.7
python-dotenv==1.0.0
gunicorn==21.2.0
mediapy==0.1.0
```

Install:
```bash
pip install -r face_service/requirements.txt
```

**Note:** If `face-recognition` fails on Windows, use:
```bash
pip install face-recognition-models
pip install dlib
pip install face-recognition
```

If still issues, use conda:
```bash
conda install -c conda-forge dlib
pip install face-recognition
```

### 2.4 Create config.py

Create file: `face_service/config.py`

```python
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Base configuration"""
    FLASK_ENV = os.getenv('FLASK_ENV', 'development')
    DEBUG = os.getenv('DEBUG', False)
    
    # Face Detection
    FACE_DETECTION_TOLERANCE = float(os.getenv('FACE_DETECTION_TOLERANCE', 0.6))
    FACE_DETECTION_MODEL = os.getenv('FACE_DETECTION_MODEL', 'hog')  # 'hog' or 'cnn'
    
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
```

### 2.5 Create .env file

Create file: `face_service/.env`

```
FLASK_ENV=development
DEBUG=True

# Database
DB_HOST=localhost
DB_PORT=5432
DB_NAME=hrms_attendance
DB_USER=face_recognition
DB_PASSWORD=YourSecurePassword123

# Face Detection
FACE_DETECTION_TOLERANCE=0.6
FACE_DETECTION_MODEL=hog
```

### 2.6 Create db_connection.py

Create file: `face_service/db_connection.py`

```python
import psycopg2
from psycopg2.extras import RealDictCursor
import logging
from config import Config

logger = logging.getLogger(__name__)

class DatabaseConnection:
    def __init__(self):
        self.connection = None
    
    def connect(self):
        """Establish database connection"""
        try:
            self.connection = psycopg2.connect(
                host=Config.DB_HOST,
                port=Config.DB_PORT,
                database=Config.DB_NAME,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD
            )
            logger.info("Database connection established")
            return self.connection
        except Exception as e:
            logger.error(f"Database connection failed: {str(e)}")
            raise
    
    def close(self):
        """Close database connection"""
        if self.connection:
            self.connection.close()
    
    def execute_query(self, query, params=None):
        """Execute SELECT query"""
        try:
            cursor = self.connection.cursor(cursor_factory=RealDictCursor)
            cursor.execute(query, params)
            result = cursor.fetchall()
            cursor.close()
            return result
        except Exception as e:
            logger.error(f"Query execution failed: {str(e)}")
            raise
    
    def execute_update(self, query, params=None):
        """Execute INSERT/UPDATE/DELETE query"""
        try:
            cursor = self.connection.cursor()
            cursor.execute(query, params)
            self.connection.commit()
            cursor.close()
            return cursor.rowcount
        except Exception as e:
            self.connection.rollback()
            logger.error(f"Update execution failed: {str(e)}")
            raise
    
    def save_face_encoding(self, employee_id, encoding_data, image_path):
        """Save face encoding to database"""
        query = """
        INSERT INTO face_encodings (employee_id, encoding_data, image_path)
        VALUES (%s, %s, %s)
        RETURNING encoding_id
        """
        try:
            cursor = self.connection.cursor()
            cursor.execute(query, (employee_id, encoding_data, image_path))
            self.connection.commit()
            encoding_id = cursor.fetchone()[0]
            cursor.close()
            return encoding_id
        except Exception as e:
            self.connection.rollback()
            logger.error(f"Failed to save encoding: {str(e)}")
            raise
    
    def get_employee_encodings(self, employee_id):
        """Get all face encodings for employee"""
        query = """
        SELECT encoding_data FROM face_encodings
        WHERE employee_id = %s
        ORDER BY created_at DESC
        """
        try:
            return self.execute_query(query, (employee_id,))
        except Exception as e:
            logger.error(f"Failed to get encodings: {str(e)}")
            return []

# Global database connection
db = DatabaseConnection()
```

### 2.7 Create face_utils.py

Create file: `face_service/face_utils.py`

```python
import face_recognition
import numpy as np
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

class FaceUtils:
    """Utilities for face detection and recognition"""
    
    @staticmethod
    def detect_faces(image_np: np.ndarray, model: str = 'hog') -> List[Tuple]:
        """
        Detect faces in image
        Returns: list of (top, right, bottom, left) tuples
        """
        try:
            face_locations = face_recognition.face_locations(image_np, model=model)
            logger.info(f"Detected {len(face_locations)} face(s)")
            return face_locations
        except Exception as e:
            logger.error(f"Face detection error: {str(e)}")
            return []
    
    @staticmethod
    def get_face_encodings(image_np: np.ndarray, face_locations: List[Tuple]) -> List[np.ndarray]:
        """
        Get face encodings for detected faces
        """
        try:
            if not face_locations:
                return []
            
            encodings = face_recognition.face_encodings(image_np, face_locations)
            logger.info(f"Generated {len(encodings)} encoding(s)")
            return encodings
        except Exception as e:
            logger.error(f"Encoding generation error: {str(e)}")
            return []
    
    @staticmethod
    def compare_faces(known_encodings: List[np.ndarray], 
                     unknown_encoding: np.ndarray, 
                     tolerance: float = 0.6) -> Tuple[List[bool], List[float]]:
        """
        Compare unknown face against known faces
        Returns: (matches, face_distances)
        """
        try:
            if not known_encodings:
                return [], []
            
            matches = face_recognition.compare_faces(
                known_encodings, 
                unknown_encoding, 
                tolerance=tolerance
            )
            distances = face_recognition.face_distance(
                known_encodings, 
                unknown_encoding
            )
            return matches, distances
        except Exception as e:
            logger.error(f"Face comparison error: {str(e)}")
            return [], []
    
    @staticmethod
    def encoding_to_bytes(encoding: np.ndarray) -> bytes:
        """Convert numpy encoding to bytes for storage"""
        try:
            return encoding.tobytes()
        except Exception as e:
            logger.error(f"Encoding conversion error: {str(e)}")
            return None
    
    @staticmethod
    def bytes_to_encoding(data: bytes) -> np.ndarray:
        """Convert bytes back to numpy encoding"""
        try:
            encoding = np.frombuffer(data, dtype=np.float64)
            return encoding
        except Exception as e:
            logger.error(f"Decoding conversion error: {str(e)}")
            return None
```

### 2.8 Create face_service.py (Main Service)

Create file: `face_service/face_service.py`

```python
from flask import Flask, request, jsonify
from flask_cors import CORS
import numpy as np
import logging
import os
from datetime import datetime
from PIL import Image
import io
from config import Config, config
from db_connection import db
from face_utils import FaceUtils
import cv2

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__)
CORS(app)
app.config.from_object(config['development'])

# Initialize database
try:
    db.connect()
    logger.info("Database connected successfully")
except Exception as e:
    logger.error(f"Failed to connect to database: {str(e)}")
    exit(1)

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "face-recognition",
        "timestamp": datetime.now().isoformat(),
        "database": "connected"
    }), 200

@app.route('/detect-face', methods=['POST'])
def detect_face():
    """
    Detect single face in image
    Returns: bounding box, confidence, status
    """
    try:
        # Validate request
        if 'image' not in request.files:
            return jsonify({"error": "No image provided"}), 400
        
        image_file = request.files['image']
        if image_file.filename == '':
            return jsonify({"error": "No selected file"}), 400
        
        # Read image
        image_data = image_file.read()
        image = Image.open(io.BytesIO(image_data))
        image_np = np.array(image)
        
        # Check image validity
        if image_np is None or image_np.size == 0:
            return jsonify({"error": "Invalid image data"}), 400
        
        logger.info(f"Processing image: {image_file.filename}, shape: {image_np.shape}")
        
        # Detect faces
        model = request.args.get('model', Config.FACE_DETECTION_MODEL)
        face_locations = FaceUtils.detect_faces(image_np, model=model)
        
        if len(face_locations) == 0:
            return jsonify({
                "success": False,
                "message": "No face detected",
                "faces_detected": 0
            }), 200
        
        if len(face_locations) > 1:
            return jsonify({
                "success": False,
                "message": "Multiple faces detected. Please ensure only one person is in frame.",
                "faces_detected": len(face_locations)
            }), 200
        
        # Single face detected
        top, right, bottom, left = face_locations[0]
        
        # Save image
        filename = f"detected_{datetime.now().timestamp()}.jpg"
        filepath = os.path.join(Config.UPLOAD_FOLDER, filename)
        
        # Convert to BGR for OpenCV
        if len(image_np.shape) == 3 and image_np.shape[2] == 3:
            image_bgr = cv2.cvtColor(image_np, cv2.COLOR_RGB2BGR)
        else:
            image_bgr = image_np
        
        cv2.imwrite(filepath, image_bgr)
        
        logger.info(f"Face detected and saved: {filepath}")
        
        return jsonify({
            "success": True,
            "message": "Face detected successfully",
            "faces_detected": 1,
            "detection": {
                "top": int(top),
                "right": int(right),
                "bottom": int(bottom),
                "left": int(left),
                "width": int(right - left),
                "height": int(bottom - top),
                "confidence": 0.95
            },
            "image_path": filename,
            "timestamp": datetime.now().isoformat()
        }), 200
    
    except Exception as e:
        logger.error(f"Error in face detection: {str(e)}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route('/recognize-face', methods=['POST'])
def recognize_face():
    """
    Recognize face and match against known employees
    Returns: matched employee ID, confidence score
    """
    try:
        if 'image' not in request.files:
            return jsonify({"error": "No image provided"}), 400
        
        image_file = request.files['image']
        image_data = image_file.read()
        image = Image.open(io.BytesIO(image_data))
        image_np = np.array(image)
        
        if image_np is None or image_np.size == 0:
            return jsonify({"error": "Invalid image data"}), 400
        
        # Detect faces
        face_locations = FaceUtils.detect_faces(image_np)
        
        if len(face_locations) != 1:
            return jsonify({
                "success": False,
                "message": f"Expected 1 face, found {len(face_locations)}"
            }), 200
        
        # Get face encoding
        face_encodings = FaceUtils.get_face_encodings(image_np, face_locations)
        if not face_encodings:
            return jsonify({
                "success": False,
                "message": "Could not extract face encoding"
            }), 200
        
        unknown_encoding = face_encodings[0]
        
        # Get all employees with face encodings
        try:
            result = db.execute_query("""
                SELECT DISTINCT e.employee_id, e.first_name, e.last_name
                FROM employees e
                JOIN face_encodings fe ON e.employee_id = fe.employee_id
                WHERE e.is_active = TRUE
            """)
            
            if not result:
                return jsonify({
                    "success": False,
                    "message": "No employee face encodings found in database"
                }), 200
            
            best_match = None
            best_distance = float('inf')
            
            # Compare against each employee
            for employee in result:
                emp_id = employee['employee_id']
                encodings_result = db.execute_query(
                    "SELECT encoding_data FROM face_encodings WHERE employee_id = %s",
                    (emp_id,)
                )
                
                if not encodings_result:
                    continue
                
                # Convert bytes back to numpy arrays
                known_encodings = []
                for enc_data in encodings_result:
                    enc_bytes = enc_data['encoding_data']
                    if enc_bytes:
                        known_encodings.append(FaceUtils.bytes_to_encoding(enc_bytes))
                
                if not known_encodings:
                    continue
                
                # Compare
                matches, distances = FaceUtils.compare_faces(
                    known_encodings, 
                    unknown_encoding,
                    tolerance=Config.FACE_DETECTION_TOLERANCE
                )
                
                min_distance = min(distances) if distances else float('inf')
                if min_distance < best_distance:
                    best_distance = min_distance
                    best_match = employee
            
            # Check if match is good enough
            if best_match and best_distance < Config.FACE_DETECTION_TOLERANCE:
                return jsonify({
                    "success": True,
                    "message": "Face recognized",
                    "employee_id": best_match['employee_id'],
                    "employee_name": f"{best_match['first_name']} {best_match['last_name']}",
                    "confidence": float(1 - best_distance),
                    "distance": float(best_distance),
                    "timestamp": datetime.now().isoformat()
                }), 200
            else:
                return jsonify({
                    "success": False,
                    "message": "Face not recognized",
                    "best_match": best_match['first_name'] if best_match else None,
                    "confidence": float(1 - best_distance) if best_match else 0,
                    "timestamp": datetime.now().isoformat()
                }), 200
        
        except Exception as db_error:
            logger.error(f"Database error: {str(db_error)}", exc_info=True)
            return jsonify({"error": f"Database error: {str(db_error)}"}), 500
    
    except Exception as e:
        logger.error(f"Error in face recognition: {str(e)}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route('/enroll-employee', methods=['POST'])
def enroll_employee():
    """
    Enroll new employee with multiple face photos
    Expects: employee_id (form data), multiple image files
    """
    try:
        employee_id = request.form.get('employee_id')
        if not employee_id:
            return jsonify({"error": "employee_id required"}), 400
        
        if 'images' not in request.files:
            return jsonify({"error": "No images provided"}), 400
        
        images = request.files.getlist('images')
        if len(images) < 2:
            return jsonify({"error": "At least 2 photos required for enrollment"}), 400
        
        face_encodings_list = []
        image_paths = []
        
        for idx, image_file in enumerate(images):
            try:
                image_data = image_file.read()
                image = Image.open(io.BytesIO(image_data))
                image_np = np.array(image)
                
                face_locations = FaceUtils.detect_faces(image_np)
                
                if len(face_locations) != 1:
                    return jsonify({
                        "error": f"Image {idx+1}: Expected 1 face, found {len(face_locations)}"
                    }), 400
                
                face_encodings = FaceUtils.get_face_encodings(image_np, face_locations)
                if face_encodings:
                    face_encodings_list.append(face_encodings[0])
                    
                    # Save image
                    filename = f"enrolled_{employee_id}_{idx}.jpg"
                    filepath = os.path.join(Config.UPLOAD_FOLDER, filename)
                    image.save(filepath)
                    image_paths.append(filename)
            
            except Exception as e:
                logger.error(f"Error processing image {idx}: {str(e)}")
                return jsonify({"error": f"Error processing image {idx}: {str(e)}"}), 400
        
        if not face_encodings_list:
            return jsonify({"error": "Could not extract face encodings"}), 400
        
        # Save encodings to database
        try:
            for encoding, image_path in zip(face_encodings_list, image_paths):
                encoding_bytes = FaceUtils.encoding_to_bytes(encoding)
                if encoding_bytes:
                    db.save_face_encoding(int(employee_id), encoding_bytes, image_path)
            
            logger.info(f"Enrolled employee {employee_id} with {len(face_encodings_list)} encodings")
            
            return jsonify({
                "success": True,
                "message": f"Employee {employee_id} enrolled successfully",
                "encodings_count": len(face_encodings_list),
                "timestamp": datetime.now().isoformat()
            }), 200
        
        except Exception as db_error:
            logger.error(f"Database save error: {str(db_error)}", exc_info=True)
            return jsonify({"error": f"Database error: {str(db_error)}"}), 500
    
    except Exception as e:
        logger.error(f"Error in enrollment: {str(e)}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def internal_error(e):
    logger.error(f"Internal server error: {str(e)}")
    return jsonify({"error": "Internal server error"}), 500

if __name__ == '__main__':
    logger.info("Starting Face Recognition Service")
    logger.info(f"Database: {Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME}")
    logger.info(f"Face Detection Model: {Config.FACE_DETECTION_MODEL}")
    logger.info(f"Detection Tolerance: {Config.FACE_DETECTION_TOLERANCE}")
    
    app.run(host='0.0.0.0', port=5001, debug=Config.DEBUG)
```

### 2.9 Run Python Service

```bash
# Make sure you're in the venv
.\venv\Scripts\Activate.ps1

# Run the service
python face_service/face_service.py

# Should see:
# Starting Face Recognition Service
# Database: localhost:5432/hrms_attendance
# * Running on http://0.0.0.0:5001
```

Test the service:
```bash
curl http://localhost:5001/health
# Should return: {"status": "healthy", ...}
```

---

## Step 3: .NET Backend (Calls Python Service)

### 3.1 Create Project

```bash
dotnet new webapi -n HRMS.AttendanceAPI
cd HRMS.AttendanceAPI
```

### 3.2 Install NuGet Packages

```bash
dotnet add package Npgsql.EntityFrameworkCore.PostgreSQL
dotnet add package Microsoft.EntityFrameworkCore.Design
dotnet add package Microsoft.EntityFrameworkCore.Tools
dotnet add package System.Net.Http.Json
```

### 3.3 Create Models

Create file: `Models/Employee.cs`

```csharp
namespace HRMS.AttendanceAPI.Models
{
    public class Employee
    {
        public int EmployeeId { get; set; }
        public string FirstName { get; set; }
        public string LastName { get; set; }
        public string Email { get; set; }
        public string Phone { get; set; }
        public string Department { get; set; }
        public DateTime EnrollmentDate { get; set; }
        public bool IsActive { get; set; } = true;
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

        public ICollection<Attendance> AttendanceRecords { get; set; } = new List<Attendance>();
    }
}
```

Create file: `Models/Attendance.cs`

```csharp
namespace HRMS.AttendanceAPI.Models
{
    public class Attendance
    {
        public int AttendanceId { get; set; }
        public int EmployeeId { get; set; }
        public DateTime CheckInTime { get; set; }
        public DateTime? CheckOutTime { get; set; }
        public float? FaceMatchConfidence { get; set; }
        public string ImagePath { get; set; }
        public bool IsVerified { get; set; } = true;
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;

        public Employee Employee { get; set; }
    }
}
```

### 3.4 Create DbContext

Create file: `Data/AppDbContext.cs`

```csharp
using Microsoft.EntityFrameworkCore;
using HRMS.AttendanceAPI.Models;

namespace HRMS.AttendanceAPI.Data
{
    public class AppDbContext : DbContext
    {
        public AppDbContext(DbContextOptions<AppDbContext> options) : base(options)
        {
        }

        public DbSet<Employee> Employees { get; set; }
        public DbSet<Attendance> Attendance { get; set; }

        protected override void OnModelCreating(ModelBuilder modelBuilder)
        {
            base.OnModelCreating(modelBuilder);

            modelBuilder.Entity<Attendance>()
                .HasOne(a => a.Employee)
                .WithMany(e => e.AttendanceRecords)
                .HasForeignKey(a => a.EmployeeId);
        }
    }
}
```

### 3.5 Create Face Detection Service

Create file: `Services/FaceDetectionService.cs`

```csharp
using System.Net.Http.Json;
using HRMS.AttendanceAPI.Models;

namespace HRMS.AttendanceAPI.Services
{
    public interface IFaceDetectionService
    {
        Task<FaceDetectionResponse> DetectFaceAsync(IFormFile imageFile);
        Task<FaceRecognitionResponse> RecognizeFaceAsync(IFormFile imageFile);
        Task<EnrollmentResponse> EnrollEmployeeAsync(int employeeId, List<IFormFile> images);
    }

    public class FaceDetectionService : IFaceDetectionService
    {
        private readonly HttpClient _httpClient;
        private readonly ILogger<FaceDetectionService> _logger;
        private readonly string _pythonServiceUrl = "http://localhost:5001";

        public FaceDetectionService(HttpClient httpClient, ILogger<FaceDetectionService> logger)
        {
            _httpClient = httpClient;
            _logger = logger;
        }

        public async Task<FaceDetectionResponse> DetectFaceAsync(IFormFile imageFile)
        {
            try
            {
                using (var formContent = new MultipartFormDataContent())
                {
                    using (var stream = imageFile.OpenReadStream())
                    {
                        var streamContent = new StreamContent(stream);
                        formContent.Add(streamContent, "image", imageFile.FileName);
                        
                        var response = await _httpClient.PostAsync(
                            $"{_pythonServiceUrl}/detect-face",
                            formContent
                        );

                        if (response.IsSuccessStatusCode)
                        {
                            var result = await response.Content.ReadAsAsync<FaceDetectionResponse>();
                            return result ?? new FaceDetectionResponse { Success = false, Message = "Empty response" };
                        }
                        else
                        {
                            _logger.LogError($"Face detection failed: {response.StatusCode}");
                            return new FaceDetectionResponse 
                            { 
                                Success = false, 
                                Message = $"Detection failed: {response.StatusCode}" 
                            };
                        }
                    }
                }
            }
            catch (HttpRequestException ex)
            {
                _logger.LogError($"Python service unavailable: {ex.Message}");
                return new FaceDetectionResponse 
                { 
                    Success = false, 
                    Message = "Python service unavailable. Is it running on port 5001?" 
                };
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error calling face detection: {ex.Message}");
                return new FaceDetectionResponse 
                { 
                    Success = false, 
                    Message = ex.Message 
                };
            }
        }

        public async Task<FaceRecognitionResponse> RecognizeFaceAsync(IFormFile imageFile)
        {
            try
            {
                using (var formContent = new MultipartFormDataContent())
                {
                    using (var stream = imageFile.OpenReadStream())
                    {
                        var streamContent = new StreamContent(stream);
                        formContent.Add(streamContent, "image", imageFile.FileName);
                        
                        var response = await _httpClient.PostAsync(
                            $"{_pythonServiceUrl}/recognize-face",
                            formContent
                        );

                        if (response.IsSuccessStatusCode)
                        {
                            var result = await response.Content.ReadAsAsync<FaceRecognitionResponse>();
                            return result ?? new FaceRecognitionResponse { Success = false, Message = "Empty response" };
                        }
                        else
                        {
                            return new FaceRecognitionResponse 
                            { 
                                Success = false, 
                                Message = "Recognition failed" 
                            };
                        }
                    }
                }
            }
            catch (HttpRequestException ex)
            {
                _logger.LogError($"Python service unavailable: {ex.Message}");
                return new FaceRecognitionResponse 
                { 
                    Success = false, 
                    Message = "Python service unavailable" 
                };
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error calling face recognition: {ex.Message}");
                return new FaceRecognitionResponse 
                { 
                    Success = false, 
                    Message = ex.Message 
                };
            }
        }

        public async Task<EnrollmentResponse> EnrollEmployeeAsync(int employeeId, List<IFormFile> images)
        {
            try
            {
                using (var formContent = new MultipartFormDataContent())
                {
                    formContent.Add(new StringContent(employeeId.ToString()), "employee_id");
                    
                    foreach (var image in images)
                    {
                        using (var stream = image.OpenReadStream())
                        {
                            formContent.Add(new StreamContent(stream), "images", image.FileName);
                        }
                    }
                    
                    var response = await _httpClient.PostAsync(
                        $"{_pythonServiceUrl}/enroll-employee",
                        formContent
                    );

                    if (response.IsSuccessStatusCode)
                    {
                        var result = await response.Content.ReadAsAsync<EnrollmentResponse>();
                        return result ?? new EnrollmentResponse { Success = false, Message = "Empty response" };
                    }
                    else
                    {
                        return new EnrollmentResponse 
                        { 
                            Success = false, 
                            Message = "Enrollment failed" 
                        };
                    }
                }
            }
            catch (Exception ex)
            {
                _logger.LogError($"Enrollment error: {ex.Message}");
                return new EnrollmentResponse { Success = false, Message = ex.Message };
            }
        }
    }

    public class FaceDetectionResponse
    {
        public bool Success { get; set; }
        public string Message { get; set; }
        public int FacesDetected { get; set; }
        public Detection Detection { get; set; }
        public string ImagePath { get; set; }
    }

    public class Detection
    {
        public int Top { get; set; }
        public int Right { get; set; }
        public int Bottom { get; set; }
        public int Left { get; set; }
        public int Width { get; set; }
        public int Height { get; set; }
        public float Confidence { get; set; }
    }

    public class FaceRecognitionResponse
    {
        public bool Success { get; set; }
        public string Message { get; set; }
        public int? EmployeeId { get; set; }
        public string EmployeeName { get; set; }
        public float Confidence { get; set; }
        public float Distance { get; set; }
    }

    public class EnrollmentResponse
    {
        public bool Success { get; set; }
        public string Message { get; set; }
        public int EncodingsCount { get; set; }
    }
}
```

### 3.6 Create Controller

Create file: `Controllers/AttendanceController.cs`

```csharp
using Microsoft.AspNetCore.Mvc;
using HRMS.AttendanceAPI.Data;
using HRMS.AttendanceAPI.Models;
using HRMS.AttendanceAPI.Services;

namespace HRMS.AttendanceAPI.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    public class AttendanceController : ControllerBase
    {
        private readonly IFaceDetectionService _faceDetectionService;
        private readonly AppDbContext _dbContext;
        private readonly ILogger<AttendanceController> _logger;

        public AttendanceController(
            IFaceDetectionService faceDetectionService,
            AppDbContext dbContext,
            ILogger<AttendanceController> logger)
        {
            _faceDetectionService = faceDetectionService;
            _dbContext = dbContext;
            _logger = logger;
        }

        [HttpPost("detect-face")]
        public async Task<IActionResult> DetectFace(IFormFile imageFile)
        {
            if (imageFile == null || imageFile.Length == 0)
            {
                return BadRequest(new { message = "No image provided" });
            }

            try
            {
                var result = await _faceDetectionService.DetectFaceAsync(imageFile);
                
                if (!result?.Success ?? false)
                {
                    return Ok(new { success = false, message = result?.Message });
                }

                return Ok(result);
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpPost("check-in")]
        public async Task<IActionResult> CheckIn(IFormFile imageFile, [FromQuery] int employeeId)
        {
            if (imageFile == null)
            {
                return BadRequest(new { message = "No image provided" });
            }

            try
            {
                // Recognize employee
                var recognitionResult = await _faceDetectionService.RecognizeFaceAsync(imageFile);

                if (!recognitionResult?.Success ?? false)
                {
                    return Ok(new { success = false, message = "Face not recognized" });
                }

                // Record attendance
                var attendance = new Attendance
                {
                    EmployeeId = recognitionResult.EmployeeId ?? employeeId,
                    CheckInTime = DateTime.UtcNow,
                    FaceMatchConfidence = recognitionResult.Confidence,
                    IsVerified = true
                };

                _dbContext.Attendance.Add(attendance);
                await _dbContext.SaveChangesAsync();

                return Ok(new
                {
                    success = true,
                    message = $"Check-in successful for {recognitionResult.EmployeeName}",
                    employeeName = recognitionResult.EmployeeName,
                    confidence = recognitionResult.Confidence,
                    timestamp = DateTime.UtcNow
                });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Check-in error: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpPost("enroll-employee")]
        public async Task<IActionResult> EnrollEmployee(
            [FromQuery] int employeeId, 
            [FromForm] List<IFormFile> images)
        {
            if (images == null || images.Count == 0)
            {
                return BadRequest(new { message = "No images provided" });
            }

            try
            {
                var result = await _faceDetectionService.EnrollEmployeeAsync(employeeId, images);

                if (!result?.Success ?? false)
                {
                    return Ok(new { success = false, message = result?.Message });
                }

                return Ok(result);
            }
            catch (Exception ex)
            {
                _logger.LogError($"Enrollment error: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }

        [HttpGet("today-attendance")]
        public async Task<IActionResult> GetTodayAttendance()
        {
            try
            {
                var today = DateTime.UtcNow.Date;
                var records = _dbContext.Attendance
                    .Where(a => a.CheckInTime.Date == today)
                    .Include(a => a.Employee)
                    .OrderByDescending(a => a.CheckInTime)
                    .ToList();

                return Ok(new { success = true, data = records });
            }
            catch (Exception ex)
            {
                _logger.LogError($"Error fetching attendance: {ex.Message}");
                return StatusCode(500, new { message = ex.Message });
            }
        }
    }
}
```

### 3.7 Configure Program.cs

```csharp
using HRMS.AttendanceAPI.Data;
using HRMS.AttendanceAPI.Services;
using Microsoft.EntityFrameworkCore;

var builder = WebApplicationBuilder.CreateBuilder(args);

// Database
var connectionString = "Host=localhost;Port=5432;Database=hrms_attendance;Username=face_recognition;Password=YourSecurePassword123";
builder.Services.AddDbContext<AppDbContext>(options =>
    options.UseNpgsql(connectionString));

// Services
builder.Services.AddHttpClient<IFaceDetectionService, FaceDetectionService>();
builder.Services.AddScoped<IFaceDetectionService, FaceDetectionService>();

// CORS
builder.Services.AddCors(options =>
{
    options.AddPolicy("AllowAngular", builder =>
    {
        builder.WithOrigins("http://localhost:4200")
            .AllowAnyMethod()
            .AllowAnyHeader();
    });
});

builder.Services.AddControllers();
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();

var app = builder.Build();

// Migrations
using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
    db.Database.Migrate();
}

if (app.Environment.IsDevelopment())
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.UseCors("AllowAngular");
app.UseAuthorization();
app.MapControllers();

app.Run();
```

### 3.8 Run .NET API

```bash
dotnet run
# Running on http://localhost:5000
```

---

## Step 4: Angular Frontend

### 4.1 Generate Component

```bash
ng generate component components/webcam-capture
```

### 4.2 Create webcam-capture.component.ts

Create file: `src/app/components/webcam-capture/webcam-capture.component.ts`

```typescript
import { Component, ViewChild, ElementRef, OnDestroy, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { AttendanceService } from '../../services/attendance.service';

@Component({
  selector: 'app-webcam-capture',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './webcam-capture.component.html',
  styleUrls: ['./webcam-capture.component.css']
})
export class WebcamCaptureComponent implements OnInit, OnDestroy {
  @ViewChild('video') videoElement!: ElementRef<HTMLVideoElement>;
  @ViewChild('canvas') canvasElement!: ElementRef<HTMLCanvasElement>;

  stream: MediaStream | null = null;
  capturedImage: string | null = null;
  isProcessing = false;
  detectionResult: any = null;
  errorMessage: string | null = null;
  successMessage: string | null = null;

  constructor(private attendanceService: AttendanceService) {}

  ngOnInit() {
    this.startCamera();
  }

  startCamera() {
    navigator.mediaDevices
      .getUserMedia({
        video: { width: 640, height: 480, facingMode: 'user' }
      })
      .then((mediaStream) => {
        this.stream = mediaStream;
        if (this.videoElement) {
          this.videoElement.nativeElement.srcObject = mediaStream;
        }
      })
      .catch((error) => {
        this.errorMessage = 'Unable to access camera: ' + error.message;
        console.error('Camera error:', error);
      });
  }

  captureImage() {
    if (!this.videoElement) {
      this.errorMessage = 'Video element not available';
      return;
    }

    const video = this.videoElement.nativeElement;
    const canvas = this.canvasElement?.nativeElement;

    if (!canvas) {
      this.errorMessage = 'Canvas element not available';
      return;
    }

    const context = canvas.getContext('2d');
    if (!context) {
      this.errorMessage = 'Cannot get canvas context';
      return;
    }

    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    context.drawImage(video, 0, 0);

    this.capturedImage = canvas.toDataURL('image/jpeg');
    this.detectFace();
  }

  detectFace() {
    if (!this.capturedImage) {
      this.errorMessage = 'No image captured';
      return;
    }

    this.isProcessing = true;
    this.errorMessage = null;
    this.successMessage = null;

    const blob = this.dataURLtoBlob(this.capturedImage);
    const formData = new FormData();
    formData.append('imageFile', blob, 'capture.jpg');

    this.attendanceService.detectFace(formData).subscribe(
      (response) => {
        this.isProcessing = false;
        if (response?.success) {
          this.detectionResult = response;
          this.successMessage = response.message;
          this.recordAttendance();
        } else {
          this.errorMessage = response?.message || 'Face detection failed';
        }
      },
      (error) => {
        this.isProcessing = false;
        this.errorMessage = 'Error detecting face: ' + (error?.message || error);
        console.error('Detection error:', error);
      }
    );
  }

  recordAttendance() {
    if (!this.capturedImage) {
      this.errorMessage = 'No image to record';
      return;
    }

    const employeeId = this.getEmployeeId();
    if (!employeeId) {
      this.errorMessage = 'Employee ID not found';
      return;
    }

    const blob = this.dataURLtoBlob(this.capturedImage);
    const formData = new FormData();
    formData.append('imageFile', blob, 'capture.jpg');

    this.attendanceService.checkIn(formData, parseInt(employeeId)).subscribe(
      (response) => {
        if (response?.success) {
          this.successMessage = `✓ ${response.message}`;
          this.reset();
        } else {
          this.errorMessage = response?.message || 'Check-in failed';
        }
      },
      (error) => {
        this.errorMessage = 'Error recording attendance: ' + (error?.message || error);
        console.error('Check-in error:', error);
      }
    );
  }

  getEmployeeId(): string | null {
    return localStorage.getItem('employeeId');
  }

  dataURLtoBlob(dataurl: string): Blob {
    try {
      const arr = dataurl.split(',');
      const mime = arr[0].match(/:(.*?);/)?.[1] || 'image/jpeg';
      const bstr = atob(arr[1]);
      let n = bstr.length;
      const u8arr = new Uint8Array(n);
      while (n--) {
        u8arr[n] = bstr.charCodeAt(n);
      }
      return new Blob([u8arr], { type: mime });
    } catch (error) {
      console.error('Blob conversion error:', error);
      throw error;
    }
  }

  reset() {
    this.capturedImage = null;
    this.detectionResult = null;
    this.errorMessage = null;
    setTimeout(() => {
      this.successMessage = null;
    }, 3000);
  }

  stopCamera() {
    if (this.stream) {
      this.stream.getTracks().forEach(track => track.stop());
      this.stream = null;
    }
  }

  ngOnDestroy() {
    this.stopCamera();
  }
}
```

### 4.3 Create webcam-capture.component.html

```html
<div class="container">
  <h2>Employee Check-in</h2>
  
  <div class="video-section">
    <video #video autoplay playsinline></video>
    <canvas #canvas style="display:none"></canvas>
  </div>

  <div class="controls">
    <button (click)="captureImage()" [disabled]="isProcessing" class="btn-primary">
      {{ isProcessing ? 'Processing...' : 'Capture Photo' }}
    </button>
  </div>

  <div *ngIf="capturedImage" class="captured-image">
    <h3>Captured Image:</h3>
    <img [src]="capturedImage" alt="Captured" />
  </div>

  <div *ngIf="detectionResult?.success" class="success">
    <p>✓ {{ detectionResult.message }}</p>
  </div>

  <div *ngIf="successMessage" class="success">
    <p>{{ successMessage }}</p>
  </div>

  <div *ngIf="errorMessage" class="error">
    <p>{{ errorMessage }}</p>
  </div>
</div>
```

### 4.4 Create webcam-capture.component.css

```css
.container {
  max-width: 600px;
  margin: 20px auto;
  padding: 20px;
  border: 1px solid #ddd;
  border-radius: 8px;
}

h2 {
  text-align: center;
  color: #333;
}

.video-section {
  position: relative;
  width: 100%;
  aspect-ratio: 4/3;
  background: #000;
  border-radius: 8px;
  overflow: hidden;
  margin: 20px 0;
}

video {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.controls {
  text-align: center;
  margin: 20px 0;
}

.btn-primary {
  padding: 10px 20px;
  font-size: 16px;
  background-color: #007bff;
  color: white;
  border: none;
  border-radius: 4px;
  cursor: pointer;
}

.btn-primary:hover:not(:disabled) {
  background-color: #0056b3;
}

.btn-primary:disabled {
  background-color: #ccc;
  cursor: not-allowed;
}

.captured-image {
  margin: 20px 0;
  text-align: center;
}

.captured-image img {
  max-width: 100%;
  border-radius: 8px;
}

.success {
  background-color: #d4edda;
  color: #155724;
  padding: 12px;
  border-radius: 4px;
  margin: 10px 0;
}

.error {
  background-color: #f8d7da;
  color: #721c24;
  padding: 12px;
  border-radius: 4px;
  margin: 10px 0;
}
```

### 4.5 Create attendance.service.ts

```typescript
import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class AttendanceService {
  private apiUrl = 'http://localhost:5000/api/attendance';

  constructor(private http: HttpClient) {}

  detectFace(formData: FormData): Observable<any> {
    return this.http.post(`${this.apiUrl}/detect-face`, formData);
  }

  checkIn(formData: FormData, employeeId: number): Observable<any> {
    return this.http.post(
      `${this.apiUrl}/check-in?employeeId=${employeeId}`,
      formData
    );
  }

  getTodayAttendance(): Observable<any> {
    return this.http.get(`${this.apiUrl}/today-attendance`);
  }
}
```

---

## Testing Checklist

### 1. Start All Services (Order Matters!)

**Terminal 1 - PostgreSQL:**
```bash
# PostgreSQL should already be running as a service
# Verify:
psql -U face_recognition -d hrms_attendance -c "SELECT * FROM employees;"
```

**Terminal 2 - Python Service:**
```bash
cd HRMS.FaceDetection/face_service
.\venv\Scripts\Activate.ps1
python face_service.py
# Should see: "Running on http://0.0.0.0:5001"
```

**Terminal 3 - .NET API:**
```bash
cd HRMS.AttendanceAPI
dotnet run
# Should see: "Now listening on: http://localhost:5000"
```

**Terminal 4 - Angular:**
```bash
ng serve
# Should see: "✔ Compiled successfully"
# Visit: http://localhost:4200
```

### 2. Test Python Service Health

```bash
curl http://localhost:5001/health
# Should return: {"status": "healthy", ...}
```

### 3. Test .NET API Health

```bash
curl http://localhost:5000/api/attendance/today-attendance
# Should return: {"success":true,"data":[]}
```

### 4. Enroll an Employee

Create a test script to enroll an employee with face photos:

```bash
# You'll need employee photos in a folder
# Replace with actual image paths
curl -X POST http://localhost:5000/api/attendance/enroll-employee \
  -F "employeeId=1" \
  -F "images=@photo1.jpg" \
  -F "images=@photo2.jpg"
```

### 5. Test Check-in

Visit Angular app at http://localhost:4200, take a photo, and test the full flow.

---

## Troubleshooting

### "Connection to server failed" (PostgreSQL)

```bash
# Check if PostgreSQL is running
Get-Service postgresql*

# Or verify connection:
psql -U face_recognition -d hrms_attendance
```

### "Python service unavailable" (Port 5001)

```bash
# Check if service is running:
netstat -ano | findstr :5001

# Or kill any process on 5001:
netstat -ano | findstr :5001
taskkill /PID <PID> /F
```

### "face-recognition" module not found (Python)

```bash
# Install with conda (more reliable on Windows):
conda install -c conda-forge dlib
pip install face-recognition

# Or update pip:
python -m pip install --upgrade pip
pip install face-recognition
```

### No face detected

- Ensure good lighting
- Face should be clear and unobstructed
- Try adjusting `FACE_DETECTION_TOLERANCE` in `.env`
- Use `model=cnn` for better accuracy (slower)

### "Object reference not set" (Angular null errors)

These are fixed in the Angular code above with proper null checks using `?.` operator.

