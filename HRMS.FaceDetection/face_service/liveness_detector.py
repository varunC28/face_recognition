import cv2
import numpy as np
import dlib
from scipy.spatial import distance
import logging
import os

logger = logging.getLogger(__name__)

class LivenessDetector:
    """
    Multi-layer liveness detection to prevent face spoofing
    """
    
    def __init__(self):
        # Initialize dlib face detector and landmark predictor
        try:
            self.detector = dlib.get_frontal_face_detector()
            # Find the path to the model file
            model_path = os.path.join(os.path.dirname(__file__), "shape_predictor_68_face_landmarks.dat")
            if not os.path.exists(model_path):
                logger.warning(f"shape_predictor_68_face_landmarks.dat not found at {model_path}. Blink detection will fail until downloaded.")
                self.predictor = None
            else:
                self.predictor = dlib.shape_predictor(model_path)
                logger.info("Liveness detector initialized (dlib predictor loaded)")
        except Exception as e:
            logger.error(f"Failed to initialize liveness detector: {e}")
            self.predictor = None
            # Don't raise, just log error. It will fail gracefully later.
    
    def eye_aspect_ratio(self, eye):
        """
        Calculate eye aspect ratio (EAR) for blink detection.
        Formula: EAR = (||p2-p6|| + ||p3-p5||) / (2 * ||p1-p4||)
        Logic: p2,p6 and p3,p5 are vertical distances. p1,p4 is horizontal.
        A blink results in a significant drop in this ratio.
        """
        A = distance.euclidean(eye[1], eye[5])
        B = distance.euclidean(eye[2], eye[4])
        C = distance.euclidean(eye[0], eye[3])
        if C == 0:
            return 0.0
        ear = (A + B) / (2.0 * C)
        return ear
    
    def detect_blink(self, frame):
        """
        Detect if person blinks in the frame
        Returns: (blinked: bool, ear_values: list)
        """
        try:
            if self.predictor is None:
                return False, []
                
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.detector(gray, 1) # Upsample once to find smaller faces
            
            if not faces:
                logger.debug("Blink Detection: No faces found in frame")
                return False, []
            
            face = faces[0]
            landmarks = self.predictor(gray, face)
            
            # Extract left and right eyes
            left_eye = []
            right_eye = []
            
            for i in range(36, 42):  # Left eye landmarks
                left_eye.append((landmarks.part(i).x, landmarks.part(i).y))
            
            for i in range(42, 48):  # Right eye landmarks
                right_eye.append((landmarks.part(i).x, landmarks.part(i).y))
            
            left_ear = self.eye_aspect_ratio(np.array(left_eye))
            right_ear = self.eye_aspect_ratio(np.array(right_eye))
            
            ear = (left_ear + right_ear) / 2.0
            
            # If EAR < 0.22 (slightly more relaxed), eyes are closed (blink detected)
            blinked = ear < 0.22
            
            logger.debug(f"Blink Detection: EAR={ear:.4f}, Blinked={blinked}")
            return blinked, [ear]
        
        except Exception as e:
            logger.error(f"Blink detection error: {e}")
            return False, []
    
    def detect_texture_quality(self, frame):
        """
        Detect if image is a printed photo or screen (Anti-Spoofing).
        
        Uses Laplacian variance: The Laplacian operator highlights regions of rapid 
        intensity change (edges). A real 3D face has a naturally varied focus/depth, 
        whereas a 2D photo or digital screen has a 'flat' or artificial edge profile.
        """
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Calculate Laplacian variance: Low variance = Blurry/Flat (Spoof Risk)
            laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            
            # Histogram analysis: Real faces have a specific expected color distribution
            hist = cv2.calcHist([frame], [0, 1, 2], None, [32, 32, 32], 
                               [0, 256, 0, 256, 0, 256])
            hist = cv2.normalize(hist, hist).flatten()
            
            # Moire patterns: Looking for high-frequency grid noises common in photos/screens
            edges = cv2.Canny(gray, 50, 150)
            if edges.size > 0:
                moire_score = cv2.countNonZero(edges) / edges.size
            else:
                moire_score = 0
            
            # HRMS Medium Security Thresholds (Relaxed for standard webcams)
            LAPLACIAN_THRESHOLD = 40
            MOIRE_THRESHOLD = 0.25
            
            is_real = (laplacian_var > LAPLACIAN_THRESHOLD and 
                      moire_score < MOIRE_THRESHOLD)
            
            # Handle NaN / Inf by casting
            confidence = min(laplacian_var / 300.0, 1.0)  # Normalize to 0-1
            
            return is_real, float(confidence), {
                'laplacian_variance': float(laplacian_var),
                'moire_score': float(moire_score),
                'edge_density': float(moire_score)
            }
        
        except Exception as e:
            logger.error(f"Texture quality error: {e}")
            return False, 0.0, {}
    
    def detect_motion_consistency(self, frames):
        """
        Detect if face is moving naturally across multiple frames
        """
        try:
            if len(frames) < 3:
                return False, 0.0
            
            optical_flows = []
            
            for i in range(len(frames) - 1):
                frame1 = cv2.cvtColor(frames[i], cv2.COLOR_BGR2GRAY)
                frame2 = cv2.cvtColor(frames[i+1], cv2.COLOR_BGR2GRAY)
                
                # Calculate optical flow
                flow = cv2.calcOpticalFlowFarneback(
                    frame1, frame2, None, 0.5, 3, 15, 3, 5, 1.2, 0
                )
                
                # Calculate flow magnitude
                mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
                optical_flows.append(np.mean(mag))
            
            avg_flow = np.mean(optical_flows)
            flow_std = np.std(optical_flows)
            
            is_consistent = (avg_flow > 0.5 and flow_std < 5.0) or (avg_flow < 0.1)
            confidence = 1.0 - min(flow_std / 10.0, 1.0)
            
            return is_consistent, float(confidence)
        
        except Exception as e:
            logger.error(f"Motion consistency error: {e}")
            return False, 0.0
    
    def detect_color_space_consistency(self, frame):
        """
        Analyze color space for consistency
        Printed photos have poor color gamut
        """
        try:
            # Convert to HSV for color analysis
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            
            # Analyze saturation distribution
            saturation = hsv[:, :, 1]
            
            # Real faces have well-distributed saturation
            sat_mean = np.mean(saturation)
            sat_std = np.std(saturation)
            
            # Printed photos have low saturation variation
            # Relaxed for poor lighting environments
            is_real = (sat_std > 12 and sat_mean > 20)
            confidence = min((sat_std / 60.0), 1.0)
            
            return is_real, float(confidence)
        
        except Exception as e:
            logger.error(f"Color space error: {e}")
            return False, 0.0
    
    def comprehensive_liveness_check(self, frames, challenge_result=None):
        """
        Comprehensive liveness check combining multiple techniques
        """
        CONFIDENCE_REQUIRED = 0.65  # HRMS recommended threshold
        
        try:
            if not frames or len(frames) == 0:
                return {
                    'is_alive': False,
                    'confidence': 0.0,
                    'details': {
                        'reasons': ['No frames provided']
                    }
                }
            
            reasons = []
            scores = []
            
            # Check 1: Blink Detection
            blink_detected = False
            if challenge_result is not None:
                blink_detected = challenge_result.get('blinked', False)
            else:
                blink_count = 0
                for frame in frames:
                    blinked, _ = self.detect_blink(frame)
                    if blinked:
                        blink_count += 1
                
                blink_detected = blink_count > 0
            
            if blink_detected:
                scores.append(1.0)
                reasons.append("✓ Blink detected (strong liveness indicator)")
            else:
                scores.append(0.3)
                reasons.append("⚠ No blink detected (could be photo)")
            
            # Check 2: Texture Analysis (Average across frames)
            texture_scores = []
            for frame in frames:
                is_real, confidence, details = self.detect_texture_quality(frame)
                texture_scores.append(confidence)
            
            avg_texture_confidence = np.mean(texture_scores) if texture_scores else 0.0
            scores.append(avg_texture_confidence)
            
            if avg_texture_confidence > 0.7:
                reasons.append(f"✓ Texture quality good ({avg_texture_confidence:.2f})")
            else:
                reasons.append(f"⚠ Poor texture quality ({avg_texture_confidence:.2f}) - may be printed photo")
            
            # Check 3: Color Space Consistency
            color_scores = []
            for frame in frames:
                is_real, confidence = self.detect_color_space_consistency(frame)
                color_scores.append(confidence)
            
            avg_color_confidence = np.mean(color_scores) if color_scores else 0.0
            scores.append(avg_color_confidence)
            
            if avg_color_confidence > 0.6:
                reasons.append(f"✓ Color distribution natural ({avg_color_confidence:.2f})")
            else:
                reasons.append(f"⚠ Color distribution unnatural ({avg_color_confidence:.2f})")
            
            # Check 4: Motion Consistency
            is_consistent = None
            motion_confidence = 0.0
            if len(frames) >= 3:
                is_consistent, motion_confidence = self.detect_motion_consistency(frames)
                scores.append(motion_confidence)
                
                if is_consistent:
                    reasons.append(f"✓ Natural motion detected ({motion_confidence:.2f})")
                else:
                    reasons.append(f"⚠ Unnatural motion pattern")
            
            # Calculate overall confidence
            overall_confidence = np.mean(scores) if scores else 0.0
            
            is_alive = False
            if blink_detected and overall_confidence > 0.5:
                is_alive = True
            elif overall_confidence > CONFIDENCE_REQUIRED:
                is_alive = True
            
            return {
                'is_alive': bool(is_alive),
                'confidence': float(overall_confidence),
                'details': {
                    'blink_detected': bool(blink_detected),
                    'texture_confidence': float(avg_texture_confidence),
                    'color_confidence': float(avg_color_confidence),
                    'motion_consistency': bool(is_consistent) if is_consistent is not None else None,
                    'reasons': reasons,
                    'individual_scores': {
                        'blink': 1.0 if blink_detected else 0.3,
                        'texture': float(avg_texture_confidence),
                        'color': float(avg_color_confidence),
                        'motion': float(motion_confidence) if len(frames) >= 3 else None
                    }
                }
            }
        
        except Exception as e:
            logger.error(f"Comprehensive liveness check error: {e}")
            return {
                'is_alive': False,
                'confidence': 0.0,
                'details': {
                    'reasons': [f'Error during liveness check: {str(e)}']
                }
            }
