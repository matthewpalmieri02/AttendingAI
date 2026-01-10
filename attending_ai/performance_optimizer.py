"""
Performance Optimization for AttendingAI
Adds database indexes, caching, and other speed improvements
"""

import sqlite3
from pathlib import Path
from functools import lru_cache
import hashlib
from .logging_config import get_logger, LOGGER_MAIN

logger = get_logger(LOGGER_MAIN)


def add_database_indexes():
    """Add indexes to analytics and materials databases for faster queries"""

    # Analytics database
    analytics_db = Path(__file__).parent / "analytics.db"
    if analytics_db.exists():
        try:
            conn = sqlite3.connect(str(analytics_db))
            cursor = conn.cursor()

            # Add indexes on frequently queried columns
            indexes = [
                ("idx_assessments_card_id", "CREATE INDEX IF NOT EXISTS idx_assessments_card_id ON assessments(card_id)"),
                ("idx_assessments_deck_id", "CREATE INDEX IF NOT EXISTS idx_assessments_deck_id ON assessments(deck_id)"),
                ("idx_assessments_timestamp", "CREATE INDEX IF NOT EXISTS idx_assessments_timestamp ON assessments(timestamp DESC)"),
                ("idx_assessments_card_timestamp", "CREATE INDEX IF NOT EXISTS idx_assessments_card_timestamp ON assessments(card_id, timestamp DESC)"),
                ("idx_concepts_deck_id", "CREATE INDEX IF NOT EXISTS idx_concepts_deck_id ON concepts(deck_id)"),
                ("idx_materials_deck_id", "CREATE INDEX IF NOT EXISTS idx_materials_deck_id ON materials(deck_id)"),
            ]

            for index_name, index_sql in indexes:
                try:
                    cursor.execute(index_sql)
                    logger.debug(f"Created/verified index: {index_name}")
                except sqlite3.OperationalError as e:
                    if "already exists" not in str(e).lower():
                        logger.warning(f"Could not create index {index_name}: {e}")

            conn.commit()
            conn.close()
            logger.info("Analytics database indexes optimized")

        except Exception as e:
            logger.error(f"Error adding analytics indexes: {e}")

    # Tutor conversations database
    tutor_db = Path(__file__).parent / "tutor_conversations.db"
    if tutor_db.exists():
        try:
            conn = sqlite3.connect(str(tutor_db))
            cursor = conn.cursor()

            indexes = [
                ("idx_tutor_card_id", "CREATE INDEX IF NOT EXISTS idx_tutor_card_id ON tutor_conversations(card_id)"),
                ("idx_tutor_deck_id", "CREATE INDEX IF NOT EXISTS idx_tutor_deck_id ON tutor_conversations(deck_id)"),
                ("idx_tutor_timestamp", "CREATE INDEX IF NOT EXISTS idx_tutor_timestamp ON tutor_conversations(timestamp DESC)"),
                ("idx_memory_deck_timestamp", "CREATE INDEX IF NOT EXISTS idx_memory_deck_timestamp ON tutor_memory(deck_id, timestamp DESC)"),
            ]

            for index_name, index_sql in indexes:
                try:
                    cursor.execute(index_sql)
                    logger.debug(f"Created/verified index: {index_name}")
                except sqlite3.OperationalError as e:
                    if "already exists" not in str(e).lower() and "no such table" not in str(e).lower():
                        logger.warning(f"Could not create index {index_name}: {e}")

            conn.commit()
            conn.close()
            logger.info("Tutor conversations database indexes optimized")

        except Exception as e:
            logger.error(f"Error adding tutor conversation indexes: {e}")


def optimize_database_connections():
    """Configure database connections for better performance"""
    # This function can be called to set PRAGMA settings for better performance
    # For now, it's a placeholder for future optimizations
    logger.debug("Database connection optimization (placeholder)")


# Caching for grading prompts
@lru_cache(maxsize=128)
def get_cached_rubric_template(question_type):
    """
    Cache rubric templates to avoid recomputing

    Args:
        question_type: Type of question

    Returns:
        Cached rubric template
    """
    try:
        from rubric_templates import get_rubric_for_type
        return get_rubric_for_type(question_type)
    except ImportError:
        return None


def generate_answer_hash(question, answer):
    """
    Generate a hash for question-answer pair for caching

    Args:
        question: Question text
        answer: Answer text

    Returns:
        str: Hash of question-answer pair
    """
    combined = f"{question}|||{answer}"
    return hashlib.md5(combined.encode()).hexdigest()


class GradingCache:
    """Simple in-memory cache for grading results"""

    def __init__(self, max_size=100):
        self._cache = {}
        self._max_size = max_size
        self._access_order = []

    def get(self, question, answer):
        """Get cached grading result"""
        cache_key = generate_answer_hash(question, answer)
        if cache_key in self._cache:
            # Move to end (LRU)
            self._access_order.remove(cache_key)
            self._access_order.append(cache_key)
            logger.debug(f"Cache hit for question hash: {cache_key[:8]}...")
            return self._cache[cache_key]
        logger.debug(f"Cache miss for question hash: {cache_key[:8]}...")
        return None

    def set(self, question, answer, result):
        """Cache a grading result"""
        cache_key = generate_answer_hash(question, answer)

        # Evict oldest if at max size
        if len(self._cache) >= self._max_size and cache_key not in self._cache:
            oldest = self._access_order.pop(0)
            del self._cache[oldest]
            logger.debug(f"Evicted cache entry: {oldest[:8]}...")

        self._cache[cache_key] = result
        if cache_key in self._access_order:
            self._access_order.remove(cache_key)
        self._access_order.append(cache_key)
        logger.debug(f"Cached result for question hash: {cache_key[:8]}...")

    def clear(self):
        """Clear the cache"""
        self._cache.clear()
        self._access_order.clear()
        logger.info("Grading cache cleared")

    def size(self):
        """Get current cache size"""
        return len(self._cache)


# Global grading cache instance
_grading_cache = GradingCache(max_size=100)


def get_grading_cache():
    """Get the global grading cache instance"""
    return _grading_cache


def optimize_performance():
    """Run all performance optimizations"""
    logger.info("Starting performance optimizations...")

    # Add database indexes
    add_database_indexes()

    # Optimize database connections
    optimize_database_connections()

    logger.info("Performance optimizations complete")


# Run optimizations on import (non-blocking)
try:
    optimize_performance()
except Exception as e:
    logger.warning(f"Could not run performance optimizations: {e}")
