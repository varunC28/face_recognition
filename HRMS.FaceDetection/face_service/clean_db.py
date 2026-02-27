from db_connection import db
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def clean_db():
    try:
        db.connect()
        logger.info("Truncating tables...")
        # Restricting to exact tables requested + cascaded dependencies
        count = db.execute_update("TRUNCATE TABLE employees, attendance, face_encodings RESTART IDENTITY CASCADE;")
        logger.info("Database cleaned successfully.")
    except Exception as e:
        logger.error(f"Failed to clean database: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    clean_db()
