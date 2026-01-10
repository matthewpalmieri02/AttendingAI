"""
Utility to compute embeddings for existing materials
Run this to enable RAG (semantic retrieval) for your uploaded materials
"""

import sys
import sqlite3
from pathlib import Path
from datetime import datetime

# Import user data directory function
# Note: This script may run standalone, so we handle import gracefully
try:
    from .analytics import get_user_data_dir
    DB_PATH = get_user_data_dir() / "analytics.db"
except (ImportError, AttributeError):
    # Fallback if running as standalone script
    print("[compute_embeddings] Warning: Running in standalone mode, using local directory")
    DB_PATH = Path(__file__).parent / "analytics.db"

def init_tables():
    """Initialize materials and embeddings tables"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

    # Create materials table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS materials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            deck_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            original_filename TEXT NOT NULL,
            content_text TEXT,
            upload_date TEXT NOT NULL,
            file_type TEXT NOT NULL,
            file_size INTEGER,
            page_count INTEGER,
            word_count INTEGER,
            UNIQUE(deck_id, original_filename)
        )
    """)

    # Create embeddings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS material_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            material_id INTEGER NOT NULL,
            chunk_id INTEGER NOT NULL,
            chunk_text TEXT NOT NULL,
            chunk_start_pos INTEGER,
            chunk_end_pos INTEGER,
            embedding_model TEXT NOT NULL DEFAULT 'all-MiniLM-L6-v2',
            embedding_vector BLOB NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(material_id, chunk_id),
            FOREIGN KEY (material_id) REFERENCES materials(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_material_embeddings_material_id
        ON material_embeddings(material_id)
    """)

    conn.commit()
    conn.close()

def chunk_text(text, chunk_size=500):
    """Chunk text into semantic units for RAG"""
    chunks = []
    paragraphs = text.split('\n\n')

    current_chunk = ""
    current_start = 0
    current_pos = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        if len(current_chunk) + len(para) + 2 <= chunk_size:
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para
                current_start = current_pos
        else:
            if current_chunk:
                chunks.append({
                    'text': current_chunk,
                    'start': current_start,
                    'end': current_pos
                })
            current_chunk = para
            current_start = current_pos

        current_pos += len(para) + 2

    if current_chunk:
        chunks.append({
            'text': current_chunk,
            'start': current_start,
            'end': current_pos
        })

    return chunks

def compute_tfidf_for_material(material_id):
    """Compute TF-IDF vectors for a material (no dependencies)"""
    try:
        import math
        import json

        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Get material content
        cursor.execute("SELECT content_text FROM materials WHERE id = ?", (material_id,))
        row = cursor.fetchone()
        if not row or not row[0]:
            conn.close()
            return False, 0

        content = row[0]

        # Delete existing TF-IDF embeddings
        cursor.execute("DELETE FROM material_embeddings WHERE material_id = ? AND embedding_model = 'tfidf'", (material_id,))

        # Chunk the text
        chunks = chunk_text(content, chunk_size=500)
        if not chunks:
            conn.close()
            return False, 0

        # Tokenize
        def tokenize(text):
            import re
            return re.findall(r'\b\w+\b', text.lower())

        chunk_tokens = [tokenize(chunk['text']) for chunk in chunks]

        # Build document frequency
        doc_freq = {}
        for tokens in chunk_tokens:
            for token in set(tokens):
                doc_freq[token] = doc_freq.get(token, 0) + 1

        # Compute IDF
        num_docs = len(chunks)
        idf = {word: math.log(num_docs / freq) for word, freq in doc_freq.items()}

        # Compute and store TF-IDF vectors
        for i, (chunk, tokens) in enumerate(zip(chunks, chunk_tokens)):
            # Term frequency
            tf = {}
            for token in tokens:
                tf[token] = tf.get(token, 0) + 1
            for token in tf:
                tf[token] /= len(tokens) if tokens else 1

            # TF-IDF vector
            tfidf_vector = {token: tf[token] * idf[token] for token in tf}
            vector_json = json.dumps(tfidf_vector)

            cursor.execute("""
                INSERT INTO material_embeddings
                (material_id, chunk_id, chunk_text, chunk_start_pos, chunk_end_pos,
                 embedding_model, embedding_vector, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                material_id, i, chunk['text'], chunk['start'], chunk['end'],
                'tfidf', vector_json.encode('utf-8'), datetime.now().isoformat()
            ))

        conn.commit()
        conn.close()
        return True, len(chunks)

    except Exception as e:
        print(f"Error: {e}")
        return False, 0

def compute_neural_for_material(material_id, model_name='BAAI/bge-small-en-v1.5'):
    """Compute neural embeddings for a material (requires sentence-transformers)"""
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np

        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Get material content
        cursor.execute("SELECT content_text FROM materials WHERE id = ?", (material_id,))
        row = cursor.fetchone()
        if not row or not row[0]:
            conn.close()
            return False, 0

        content = row[0]

        # Delete existing neural embeddings
        cursor.execute("DELETE FROM material_embeddings WHERE material_id = ? AND embedding_model = ?", (material_id, model_name))

        # Chunk the text
        chunks = chunk_text(content, chunk_size=500)
        if not chunks:
            conn.close()
            return False, 0

        # Load model and compute embeddings
        # Using sentence-transformers (bundled with Anki 25.x)
        model = SentenceTransformer(model_name)
        chunk_texts = [c['text'] for c in chunks]

        # Encode all chunks in one batch
        embeddings = model.encode(chunk_texts)
        embeddings = np.array(embeddings)

        # Store embeddings
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            embedding_blob = embedding.astype(np.float32).tobytes()
            cursor.execute("""
                INSERT INTO material_embeddings
                (material_id, chunk_id, chunk_text, chunk_start_pos, chunk_end_pos,
                 embedding_model, embedding_vector, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                material_id, i, chunk['text'], chunk['start'], chunk['end'],
                model_name, embedding_blob, datetime.now().isoformat()
            ))

        conn.commit()
        conn.close()
        return True, len(chunks)

    except ImportError:
        return False, 0
    except Exception as e:
        print(f"Error: {e}")
        return False, 0

def compute_embeddings_for_material(material_id):
    """
    Compute embeddings for a material using hybrid approach:
    1. Try neural embeddings (best quality)
    2. Fall back to TF-IDF (good quality, no dependencies)
    """
    # Try neural first
    success, chunks = compute_neural_for_material(material_id)
    if success:
        return True, chunks, "neural"

    # Fall back to TF-IDF
    success, chunks = compute_tfidf_for_material(material_id)
    if success:
        return True, chunks, "TF-IDF"

    return False, 0, "none"

def get_deck_materials(deck_id):
    """Get materials for a deck"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, original_filename
        FROM materials
        WHERE deck_id = ?
        ORDER BY upload_date DESC
    """, (deck_id,))

    materials = []
    for row in cursor.fetchall():
        materials.append({
            'id': row[0],
            'original_filename': row[1]
        })

    conn.close()
    return materials

def compute_all_embeddings(deck_id=None):
    """Compute embeddings for all materials (or specific deck)"""

    print("="*60)
    print("AttendingAI - RAG Embedding Generator")
    print("="*60)
    print()

    try:
        # Initialize tables
        init_tables()

        if deck_id:
            print(f"Computing embeddings for deck {deck_id}...")
            materials = get_deck_materials(deck_id)
        else:
            print("Computing embeddings for ALL materials...")
            conn = sqlite3.connect(str(DB_PATH))
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT deck_id FROM materials")
            deck_ids = [row[0] for row in cursor.fetchall()]
            conn.close()

            materials = []
            for did in deck_ids:
                materials.extend(get_deck_materials(did))

        if not materials:
            print("No materials found!")
            return

        print(f"Found {len(materials)} material(s) to process")
        print()

        successful = 0
        failed = 0

        for i, material in enumerate(materials, 1):
            filename = material['original_filename']
            material_id = material['id']

            print(f"[{i}/{len(materials)}] Processing: {filename}...", end=" ")

            success, chunks, method = compute_embeddings_for_material(material_id)

            if success:
                print(f"OK ({chunks} chunks, {method})")
                successful += 1
            else:
                print("FAILED")
                failed += 1

        print()
        print("="*60)
        print(f"Summary: {successful} successful, {failed} failed")
        print("="*60)

        if successful > 0:
            print()
            print("SUCCESS! Semantic search is now enabled.")
            print("Your materials will be intelligently searched during grading.")
            print()
            print("Method: TF-IDF (keyword-based, works out-of-the-box)")
            print()
            print("Expected improvements:")
            print("  - Context reduced from ~28K to ~4K chars")
            print("  - Only relevant sections retrieved")
            print("  - Better LLM instruction following")
            print("  - More accurate grading")
            print()
            print("Optional: For even better quality, install sentence-transformers")
            print("  pip install sentence-transformers")
            print("  (Neural embeddings understand medical terminology better)")

    except Exception as e:
        print()
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Compute embeddings for AttendingAI materials')
    parser.add_argument('--deck-id', type=int, help='Deck ID (optional, computes for all decks if omitted)')

    args = parser.parse_args()

    compute_all_embeddings(deck_id=args.deck_id)
