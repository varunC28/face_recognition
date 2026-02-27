from db_connection import db
import logging
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def inspect_and_reset():
    try:
        db.connect()
        logger.info(f"Connected to {Config.DB_NAME} as {Config.DB_USER}")
        
        # Check current data
        logger.info("--- Data Check ---")
        tables = ['employees', 'attendance', 'face_encodings']
        for table in tables:
            count = db.execute_query(f"SELECT COUNT(*) FROM {table}")
            logger.info(f"Table {table} has {count[0]['count']} rows")
            
        # Reset sequences more aggressively
        logger.info("--- Resetting Sequences ---")
        
        # TRUNCATE ... RESTART IDENTITY ensures all Serial IDs start from 1
        # CASCADE ensures child tables (attendance/encodings) are cleaned too
        db.execute_update("TRUNCATE TABLE employees, attendance, face_encodings RESTART IDENTITY CASCADE;")
        
        # Verify sequence reset
        logger.info("--- Sequence Verification ---")
        # We'll try to find sequence names
        try:
            seqs = db.execute_query("SELECT relname FROM pg_class WHERE relkind = 'S';")
            for seq in seqs:
                name = seq['relname']
                db.execute_update(f"ALTER SEQUENCE {name} RESTART WITH 1;")
                logger.info(f"Reset sequence: {name}")
        except Exception as seq_err:
             logger.warning(f"Could not reset sequences manually: {seq_err}")

        logger.info("Cleanup final verification complete.")
    except Exception as e:
        logger.error(f"Failed: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    inspect_and_reset()
