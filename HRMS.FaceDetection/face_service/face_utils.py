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