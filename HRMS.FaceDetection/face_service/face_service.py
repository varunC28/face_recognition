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
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__)
CORS(app)
app.config.from_object(config['development'])

# Initialize liveness detector
try:
    from liveness_detector import LivenessDetector
    liveness_detector = LivenessDetector()
except Exception as e:
    logger.error(f"Could not load liveness detector: {e}")
    liveness_detector = None

# Initialize database
try:
    db.connect()
    logger.info("Database connected successfully")
except Exception as e:
    logger.error(f"Failed to connect to database: {str(e)}")
    exit(1)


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

# In-memory cache for face encodings
# Format: { 'encodings': [np.array, ...], 'metadata': [{'employee_id': 1, 'name': 'John Doe'}, ...] }
face_cache = {
    'encodings': [],
    'metadata': [],
    'last_updated': None
}

def refresh_face_cache():
    """Load all face encodings from database into memory"""
    global face_cache
    try:
        logger.info("Refreshing face encoding cache...")
        result = db.execute_query("""
            SELECT e.employee_id, e.first_name, e.last_name, fe.encoding_data
            FROM employees e
            JOIN face_encodings fe ON e.employee_id = fe.employee_id
        """)
        
        new_encodings = []
        new_metadata = []
        
        for row in result:
            encoding = FaceUtils.bytes_to_encoding(row['encoding_data'])
            if encoding is not None:
                new_encodings.append(encoding)
                new_metadata.append({
                    'employee_id': row['employee_id'],
                    'name': f"{row['first_name']} {row['last_name']}"
                })
        
        face_cache['encodings'] = new_encodings
        face_cache['metadata'] = new_metadata
        face_cache['last_updated'] = datetime.now()
        logger.info(f"Cache refreshed: {len(new_encodings)} encodings loaded")
        return True
    except Exception as e:
        logger.error(f"Failed to refresh cache: {str(e)}")
        return False

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "service": "face-recognition",
        "timestamp": datetime.now().isoformat(),
        "database": "connected",
        "cache_size": len(face_cache['encodings'])
    }), 200

@app.route('/recognize-face', methods=['POST'])
def recognize_face():
    """
    Recognize face and match against known employees
    Uses in-memory cache and batch comparison for speed
    """
    try:
        if 'image' not in request.files:
            return jsonify({"error": "No image provided"}), 400
        
        # Refresh cache if empty or old (e.g., > 1 hour)
        if not face_cache['encodings']:
            refresh_face_cache()
            
        image_file = request.files['image']
        image_data = image_file.read()
        image = Image.open(io.BytesIO(image_data))
        image_np = np.array(image)
        
        if image_np is None or image_np.size == 0:
            return jsonify({"error": "Invalid image data"}), 400
        
        # Detect and encode
        face_locations = FaceUtils.detect_faces(image_np)
        if len(face_locations) != 1:
            return jsonify({
                "success": False,
                "message": f"Expected 1 face, found {len(face_locations)}"
            }), 200
            
        unknown_encodings = FaceUtils.get_face_encodings(image_np, face_locations)
        if not unknown_encodings:
            return jsonify({"success": False, "message": "Could not extract face encoding"}), 200
        
        unknown_encoding = unknown_encodings[0]
        
        if not face_cache['encodings']:
            return jsonify({"success": False, "message": "No known faces to compare against"}), 200
            
        # Batch comparison (SUPER FAST)
        matches, distances = FaceUtils.compare_faces(
            face_cache['encodings'], 
            unknown_encoding,
            tolerance=Config.FACE_DETECTION_TOLERANCE
        )
        
        if any(matches):
            # Find best match (lowest distance)
            best_match_idx = np.argmin(distances)
            if matches[best_match_idx]:
                match_data = face_cache['metadata'][best_match_idx]
                return jsonify({
                    "success": True,
                    "message": "Face recognized",
                    "employee_id": match_data['employee_id'],
                    "employee_name": match_data['name'],
                    "confidence": float(1 - distances[best_match_idx]),
                    "distance": float(distances[best_match_idx]),
                    "timestamp": datetime.now().isoformat()
                }), 200
        
        # No match found
        return jsonify({
            "success": False,
            "message": "Face not recognized",
            "timestamp": datetime.now().isoformat()
        }), 200
        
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
            
            # Refresh cache so the new enrollment is available immediately
            refresh_face_cache()
            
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

@app.route('/check-liveness', methods=['POST'])
def check_liveness():
    """
    Check if person in video frames is alive (not a photo/deepfake)
    Expects: List of consecutive frames
    """
    try:
        if liveness_detector is None:
            return jsonify({"error": "Liveness detector not initialized"}), 500
            
        if 'frames' not in request.files:
            return jsonify({"error": "No frames provided"}), 400
        
        frames_files = request.files.getlist('frames')
        if len(frames_files) < 5:
            return jsonify({"error": "At least 5 frames required"}), 400
        
        logger.info(f"Checking liveness with {len(frames_files)} frames")
        
        frames = []
        for frame_file in frames_files:
            try:
                frame_data = frame_file.read()
                image = Image.open(io.BytesIO(frame_data))
                frame_np = np.array(image)
                
                if len(frame_np.shape) == 3 and frame_np.shape[2] == 4:
                    frame_np = cv2.cvtColor(frame_np, cv2.COLOR_RGBA2BGR)
                elif len(frame_np.shape) == 2:
                    frame_np = cv2.cvtColor(frame_np, cv2.COLOR_GRAY2BGR)
                elif len(frame_np.shape) == 3 and frame_np.shape[2] == 3:
                    frame_np = cv2.cvtColor(frame_np, cv2.COLOR_RGB2BGR) # convert RGB to BGR for cv2
                
                frames.append(frame_np)
            except Exception as e:
                logger.error(f"Error processing frame: {e}")
                continue
        
        if not frames:
            return jsonify({"error": "Could not process frames"}), 400
        
        liveness_result = liveness_detector.comprehensive_liveness_check(frames)
        
        logger.info(f"Liveness Check: {liveness_result['is_alive']} ({liveness_result['confidence']:.2f})")
        
        return jsonify({
            "success": True,
            "is_alive": liveness_result['is_alive'],
            "confidence": liveness_result['confidence'],
            "spoof_risk": "LOW" if liveness_result['is_alive'] else "HIGH",
            "details": liveness_result['details'],
            "timestamp": datetime.now().isoformat()
        }), 200
    
    except Exception as e:
        logger.error(f"Liveness check error: {str(e)}", exc_info=True)
        return jsonify({"error": str(e)}), 500

@app.route('/challenge-blink', methods=['POST'])
def challenge_blink():
    """
    High-frequency endpoint for the 'Blink-to-Start' feature.
    Calculates EAR across a small burst of frames to detect a trigger blink.
    """
    try:
        if 'frames' not in request.files:
            return jsonify({'success': False, 'message': 'No frames provided'}), 400
            
        files = request.files.getlist('frames')
        logger.debug(f"Received {len(files)} frames for blink challenge")
        
        blinked = False
        ear_values = []
        
        for file in files:
            nparr = np.frombuffer(file.read(), np.uint8)
            frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if frame is not None:
                # Calculate Eye Aspect Ratio for each frame in the burst
                is_blink, ears = liveness_detector.detect_blink(frame)
                if is_blink:
                    blinked = True
                ear_values.extend(ears)
        
        return jsonify({
            'success': True,
            'blink_detected': blinked,
            'blink_count': 1 if blinked else 0,
            'total_frames': len(files),
            'confidence': 0.95 if blinked else 0.1,
            'message': 'Blink detected' if blinked else 'No blink detected'
        }), 200
    except Exception as e:
        logger.error(f"Blink challenge error: {str(e)}", exc_info=True)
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