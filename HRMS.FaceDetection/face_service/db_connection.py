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
        """
        Save face encoding to database.
        Note: encoding_data is stored as BYTEA (binary) which is more efficient 
        for 128-dimensional vector storage in PostgreSQL.
        """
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