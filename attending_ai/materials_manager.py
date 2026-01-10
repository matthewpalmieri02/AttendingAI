"""
Materials Manager for AttendingAI
Handles upload, storage, and retrieval of learning materials (PDF/DOCX)
"""

import sqlite3
from datetime import datetime
from pathlib import Path
import shutil
import os

from .logging_config import get_logger, LOGGER_MATERIALS
from .analytics import get_user_data_dir

# Initialize logger
logger = get_logger(LOGGER_MATERIALS)

# Database path (same as analytics - stored in user data directory)
DB_PATH = get_user_data_dir() / "analytics.db"

# Directory to store uploaded files (also in user data directory)
MATERIALS_DIR = get_user_data_dir() / "materials"
MATERIALS_DIR.mkdir(exist_ok=True)

def init_materials_table():
    """Initialize materials table in analytics database"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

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

    conn.commit()
    conn.close()

def add_material(deck_id, filepath, content_text, metadata=None):
    """
    Add a material to the database and copy file to materials directory

    Args:
        deck_id: Anki deck ID
        filepath: Path to the uploaded file
        content_text: Extracted text content
        metadata: Dict with page_count, word_count, etc.

    Returns:
        tuple: (success: bool, material_id or error_message)
    """
    try:
        init_materials_table()

        filepath = Path(filepath)
        original_filename = filepath.name
        file_type = filepath.suffix.lower().replace('.', '')
        file_size = filepath.stat().st_size

        # Generate unique filename: deckID_timestamp_originalname
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stored_filename = f"{deck_id}_{timestamp}_{original_filename}"
        stored_path = MATERIALS_DIR / stored_filename

        # Copy file to materials directory
        shutil.copy2(filepath, stored_path)

        # Extract metadata
        metadata = metadata or {}
        page_count = metadata.get('page_count', None)
        word_count = metadata.get('word_count', None)

        # Insert into database
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO materials
            (deck_id, filename, original_filename, content_text, upload_date,
             file_type, file_size, page_count, word_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            deck_id,
            stored_filename,
            original_filename,
            content_text,
            datetime.now().isoformat(),
            file_type,
            file_size,
            page_count,
            word_count
        ))

        material_id = cursor.lastrowid
        conn.commit()
        conn.close()

        logger.info(f"Added material: {original_filename} (ID: {material_id})")
        return True, material_id

    except sqlite3.IntegrityError:
        return False, f"Material '{original_filename}' already exists for this deck"
    except Exception as e:
        logger.error(f"Error adding material: {e}")
        return False, str(e)

def get_deck_materials(deck_id, include_content=True):
    """
    Get all materials for a deck

    Args:
        deck_id: Anki deck ID
        include_content: Whether to include full content_text (can be large)

    Returns:
        list of dicts with material info
    """
    try:
        init_materials_table()
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row  # Enable dict-like access
        cursor = conn.cursor()

        if include_content:
            cursor.execute("""
                SELECT * FROM materials
                WHERE deck_id = ?
                ORDER BY upload_date DESC
            """, (deck_id,))
        else:
            cursor.execute("""
                SELECT id, deck_id, filename, original_filename, upload_date,
                       file_type, file_size, page_count, word_count
                FROM materials
                WHERE deck_id = ?
                ORDER BY upload_date DESC
            """, (deck_id,))

        materials = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return materials

    except Exception as e:
        logger.error(f"Error fetching materials: {e}")
        return []

def get_material_by_id(material_id):
    """Get a single material by ID"""
    try:
        init_materials_table()
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM materials WHERE id = ?", (material_id,))
        result = cursor.fetchone()
        conn.close()

        return dict(result) if result else None

    except Exception as e:
        logger.error(f"Error fetching material: {e}")
        return None

def delete_material(material_id):
    """
    Delete a material from database and filesystem

    Returns:
        tuple: (success: bool, error_message or None)
    """
    try:
        # Get material info first
        material = get_material_by_id(material_id)
        if not material:
            return False, "Material not found"

        # Delete file from filesystem
        file_path = MATERIALS_DIR / material['filename']
        if file_path.exists():
            file_path.unlink()

        # Delete from database
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        cursor.execute("DELETE FROM materials WHERE id = ?", (material_id,))
        conn.commit()
        conn.close()

        logger.info(f"Deleted material: {material['original_filename']} (ID: {material_id})")
        return True, None

    except Exception as e:
        logger.error(f"Error deleting material: {e}")
        return False, str(e)

def get_materials_content(deck_id, max_chars=50000):
    """
    Get concatenated text content from all materials for a deck

    Args:
        deck_id: Anki deck ID
        max_chars: Maximum characters to return (truncate if exceeded)

    Returns:
        tuple: (content: str, metadata: dict)
    """
    try:
        materials = get_deck_materials(deck_id, include_content=True)

        if not materials:
            return "", {"count": 0, "truncated": False}

        # Concatenate all content
        all_content = []
        total_chars = 0

        for mat in materials:
            content = mat.get('content_text', '')
            if not content:
                continue

            header = f"\n{'='*60}\nMATERIAL: {mat['original_filename']}\n{'='*60}\n\n"
            all_content.append(header)
            all_content.append(content)
            all_content.append("\n\n")

            total_chars += len(header) + len(content) + 2

        full_content = ''.join(all_content)

        # Truncate if necessary
        truncated = False
        if len(full_content) > max_chars:
            full_content = full_content[:max_chars]
            truncated = True
            full_content += f"\n\n[TRUNCATED: Showing first {max_chars:,} of {total_chars:,} characters]"

        metadata = {
            "count": len(materials),
            "truncated": truncated,
            "total_chars": total_chars,
            "files": [mat['original_filename'] for mat in materials]
        }

        return full_content, metadata

    except Exception as e:
        logger.error(f"Error getting materials content: {e}")
        return "", {"count": 0, "truncated": False, "error": str(e)}

def get_material_file_path(material_id):
    """Get the filesystem path for a material"""
    material = get_material_by_id(material_id)
    if material:
        return MATERIALS_DIR / material['filename']
    return None

# ============================================================================
# RAG (RETRIEVAL-AUGMENTED GENERATION) FUNCTIONS
# ============================================================================

def init_embeddings_table():
    """Initialize embeddings table for RAG semantic search"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()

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
    logger.info("Embeddings table initialized")

# ============================================================================
# TF-IDF SEMANTIC SEARCH (NO DEPENDENCIES - DEFAULT FOR PUBLIC USERS)
# ============================================================================

def _tokenize(text):
    """Simple tokenization for TF-IDF"""
    import re
    # Convert to lowercase and split on non-alphanumeric
    tokens = re.findall(r'\b\w+\b', text.lower())
    return tokens

def compute_tfidf_for_material(material_id):
    """
    Compute TF-IDF vectors for a material's chunks (no external dependencies)

    Args:
        material_id: ID of material in materials table

    Returns:
        tuple: (success: bool, chunks_processed: int)
    """
    try:
        import math
        import json

        # Load material
        material = get_material_by_id(material_id)
        if not material:
            logger.error(f"Material {material_id} not found")
            return False, 0

        content = material.get('content_text', '')
        if not content:
            logger.info(f"Material {material_id} has no content")
            return True, 0

        logger.info(f"Computing TF-IDF for material {material_id}: {material['original_filename']}")

        # Chunk the content
        chunks = _chunk_text(content, chunk_size=500)
        logger.info(f"Created {len(chunks)} chunks from material")

        # Tokenize all chunks
        chunk_tokens = [_tokenize(chunk['text']) for chunk in chunks]

        # Build vocabulary and document frequency
        doc_freq = {}  # word -> number of chunks containing it
        for tokens in chunk_tokens:
            unique_tokens = set(tokens)
            for token in unique_tokens:
                doc_freq[token] = doc_freq.get(token, 0) + 1

        # Compute IDF
        num_docs = len(chunks)
        idf = {word: math.log(num_docs / freq) for word, freq in doc_freq.items()}

        # Compute TF-IDF vectors
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Delete existing TF-IDF embeddings for this material
        cursor.execute("DELETE FROM material_embeddings WHERE material_id = ? AND embedding_model = 'tfidf'", (material_id,))

        for i, (chunk, tokens) in enumerate(zip(chunks, chunk_tokens)):
            # Compute term frequency
            tf = {}
            for token in tokens:
                tf[token] = tf.get(token, 0) + 1

            # Normalize by chunk length
            for token in tf:
                tf[token] /= len(tokens) if tokens else 1

            # Compute TF-IDF vector (stored as JSON for simplicity)
            tfidf_vector = {token: tf[token] * idf[token] for token in tf}

            # Store as JSON string in embedding_vector (we'll use TEXT type)
            vector_json = json.dumps(tfidf_vector)

            cursor.execute("""
                INSERT INTO material_embeddings
                (material_id, chunk_id, chunk_text, chunk_start_pos, chunk_end_pos,
                 embedding_model, embedding_vector, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                material_id,
                i,
                chunk['text'],
                chunk.get('start_pos', 0),
                chunk.get('end_pos', len(chunk['text'])),
                'tfidf',
                vector_json.encode('utf-8'),  # Store as bytes
                datetime.now().isoformat()
            ))

        conn.commit()
        conn.close()

        logger.info(f"Computed TF-IDF for material {material_id}: {len(chunks)} chunks")
        return True, len(chunks)

    except Exception as e:
        logger.error(f"Error computing TF-IDF: {e}")
        return False, 0

def retrieve_tfidf(deck_id, query, top_k=10):
    """
    Retrieve relevant chunks using TF-IDF (no external dependencies)

    Args:
        deck_id: Anki deck ID
        query: Query text
        top_k: Number of chunks to retrieve

    Returns:
        tuple: (formatted_context: str, metadata: dict)
    """
    try:
        import math
        import json

        # Get all materials for this deck
        materials = get_deck_materials(deck_id, include_content=False)
        if not materials:
            return "", {"chunks_retrieved": 0, "materials_searched": 0, "method": "TF-IDF"}

        # Validate and sanitize material IDs (defense in depth)
        material_ids = []
        for m in materials:
            mid = m['id']
            if not isinstance(mid, int):
                try:
                    mid = int(mid)
                except (ValueError, TypeError):
                    logger.warning(f"Invalid material ID (skipping): {mid}")
                    continue
            material_ids.append(mid)

        if not material_ids:
            logger.warning(f"No valid material IDs found for deck {deck_id}")
            return "", {"chunks_retrieved": 0, "materials_searched": 0, "method": "TF-IDF"}

        # Load TF-IDF vectors from database
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Use parameterized query with dynamically generated placeholders
        # NOTE: placeholders variable only contains '?' characters (safe), not user data
        placeholders = ','.join('?' * len(material_ids))
        cursor.execute(
            f"""
            SELECT material_id, chunk_id, chunk_text, embedding_vector
            FROM material_embeddings
            WHERE material_id IN ({placeholders})
            AND embedding_model = 'tfidf'
            """,
            material_ids
        )

        rows = cursor.fetchall()
        conn.close()

        if not rows:
            # Auto-compute TF-IDF embeddings on-the-fly (zero-setup for users!)
            logger.info(f"No TF-IDF embeddings found for deck {deck_id}, computing now...")

            for material in materials:
                material_id = material['id']
                logger.info(f"Auto-computing TF-IDF for material {material_id}: {material['original_filename']}")
                success, chunks = compute_tfidf_for_material(material_id)
                if not success:
                    logger.warning(f"Failed to compute TF-IDF for material {material_id}")

            # Retry loading after computation
            conn = sqlite3.connect(str(DB_PATH))
            cursor = conn.cursor()
            cursor.execute(f"""
                SELECT material_id, chunk_id, chunk_text, embedding_vector
                FROM material_embeddings
                WHERE material_id IN ({placeholders})
                AND embedding_model = 'tfidf'
            """, material_ids)
            rows = cursor.fetchall()
            conn.close()

            if not rows:
                logger.error(f"Still no TF-IDF vectors after computation for deck {deck_id}")
                return "", {"error": "no_embeddings", "chunks_retrieved": 0, "materials_searched": len(materials), "method": "TF-IDF"}

        # Tokenize query
        query_tokens = _tokenize(query)
        query_tf = {}
        for token in query_tokens:
            query_tf[token] = query_tf.get(token, 0) + 1

        # Normalize by query length
        for token in query_tf:
            query_tf[token] /= len(query_tokens) if query_tokens else 1

        # Calculate similarities
        chunk_data = []
        similarities = []

        for material_id, chunk_id, chunk_text, vector_bytes in rows:
            # Parse TF-IDF vector
            vector_json = vector_bytes.decode('utf-8')
            chunk_tfidf = json.loads(vector_json)

            # Compute cosine similarity
            dot_product = sum(query_tf.get(token, 0) * chunk_tfidf.get(token, 0) for token in set(query_tf) | set(chunk_tfidf))

            query_norm = math.sqrt(sum(v**2 for v in query_tf.values())) if query_tf else 1
            chunk_norm = math.sqrt(sum(v**2 for v in chunk_tfidf.values())) if chunk_tfidf else 1

            similarity = dot_product / (query_norm * chunk_norm) if (query_norm * chunk_norm) > 0 else 0
            similarities.append(similarity)

            # Get material filename
            material = next((m for m in materials if m['id'] == material_id), None)
            filename = material['original_filename'] if material else 'Unknown'

            chunk_data.append({
                'material_id': material_id,
                'chunk_id': chunk_id,
                'text': chunk_text,
                'filename': filename
            })

        # Get top-k
        top_indices = sorted(range(len(similarities)), key=lambda i: similarities[i], reverse=True)[:top_k]

        # Format context
        context_parts = []
        sources_used = set()

        for idx in top_indices:
            chunk = chunk_data[idx]
            score = similarities[idx]

            sources_used.add(chunk['filename'])
            context_parts.append(f"\n[SOURCE: {chunk['filename']}] (relevance: {score:.3f})\n{chunk['text']}\n")

        context = ''.join(context_parts)

        metadata = {
            "method": "TF-IDF",
            "chunks_retrieved": len(top_indices),
            "materials_searched": len(materials),
            "sources_used": list(sources_used),
            "avg_relevance": sum(similarities[idx] for idx in top_indices) / len(top_indices) if top_indices else 0,
            "total_chars": len(context)
        }

        logger.info(f"TF-IDF retrieved {len(top_indices)} chunks ({len(context)} chars) from {len(materials)} materials")
        return context, metadata

    except Exception as e:
        logger.error(f"Error in TF-IDF retrieval: {e}")
        return "", {"error": str(e), "chunks_retrieved": 0, "method": "TF-IDF"}

# ============================================================================
# NEURAL EMBEDDINGS (OPTIONAL - REQUIRES sentence-transformers)
# ============================================================================

def _chunk_text(text, chunk_size=500):
    """
    Chunk text into semantic units for RAG

    Args:
        text: Full text content
        chunk_size: Target chunk size in characters

    Returns:
        List of chunk dicts with 'text', 'start_pos', 'end_pos'
    """
    chunks = []
    paragraphs = text.split('\n\n')

    current_chunk = []
    current_size = 0
    current_start_pos = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        para_size = len(para)

        # If paragraph alone exceeds chunk_size, hard-split it
        if para_size > chunk_size * 1.5:  # 750 chars
            # Save current chunk first if exists
            if current_chunk:
                chunk_text = '\n\n'.join(current_chunk)
                chunks.append({
                    'text': chunk_text,
                    'start_pos': current_start_pos,
                    'end_pos': current_start_pos + len(chunk_text)
                })
                current_start_pos += len(chunk_text) + 2
                current_chunk = []
                current_size = 0

            # Split long paragraph into sentences
            import re
            sentences = re.split(r'([.!?]+\s+)', para)
            current_para_chunk = ""

            for i in range(0, len(sentences), 2):
                sentence = sentences[i]
                separator = sentences[i+1] if i+1 < len(sentences) else ""
                full_sentence = sentence + separator

                if len(current_para_chunk) + len(full_sentence) > chunk_size and current_para_chunk:
                    # Save this chunk
                    chunks.append({
                        'text': current_para_chunk.strip(),
                        'start_pos': current_start_pos,
                        'end_pos': current_start_pos + len(current_para_chunk)
                    })
                    current_start_pos += len(current_para_chunk) + 2
                    current_para_chunk = full_sentence
                else:
                    current_para_chunk += full_sentence

            # Add remaining
            if current_para_chunk:
                chunks.append({
                    'text': current_para_chunk.strip(),
                    'start_pos': current_start_pos,
                    'end_pos': current_start_pos + len(current_para_chunk)
                })
                current_start_pos += len(current_para_chunk) + 2

        elif current_size + para_size > chunk_size and current_chunk:
            # Save current chunk
            chunk_text = '\n\n'.join(current_chunk)
            chunks.append({
                'text': chunk_text,
                'start_pos': current_start_pos,
                'end_pos': current_start_pos + len(chunk_text)
            })
            current_start_pos += len(chunk_text) + 2
            current_chunk = [para]
            current_size = para_size
        else:
            current_chunk.append(para)
            current_size += para_size

    # Add final chunk
    if current_chunk:
        chunk_text = '\n\n'.join(current_chunk)
        chunks.append({
            'text': chunk_text,
            'start_pos': current_start_pos,
            'end_pos': current_start_pos + len(chunk_text)
        })

    return chunks

def compute_embeddings_for_material(material_id, model_name='BAAI/bge-small-en-v1.5'):
    """
    Compute embeddings for a material's chunks using sentence-transformers (PyTorch backend)

    Args:
        material_id: ID of material in materials table
        model_name: FastEmbed model name

    Returns:
        tuple: (success: bool, chunks_processed: int)
    """
    try:
        # Import dependencies (sentence-transformers uses PyTorch backend)
        from sentence_transformers import SentenceTransformer
        import numpy as np

        # Load material
        material = get_material_by_id(material_id)
        if not material:
            logger.error(f"Material {material_id} not found")
            return False, 0

        content = material.get('content_text', '')
        if not content:
            logger.info(f"Material {material_id} has no content")
            return True, 0  # No content to embed

        logger.info(f"Computing embeddings for material {material_id}: {material['original_filename']}")

        # Initialize embedding model
        model = SentenceTransformer(model_name)

        # Chunk the content
        chunks = _chunk_text(content, chunk_size=500)
        logger.info(f"Created {len(chunks)} chunks from material")

        # Generate embeddings
        chunk_texts = [c['text'] for c in chunks]
        # Disable tqdm to avoid noisy console/progress output inside Anki dialog
        embeddings = model.encode(
            chunk_texts,
            convert_to_numpy=True,
            normalize_embeddings=False,
            show_progress_bar=False
        )
        embeddings = embeddings.astype(np.float32)  # ensure consistent type for storage

        # Store in database
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Delete existing embeddings for this material
        cursor.execute("DELETE FROM material_embeddings WHERE material_id = ?", (material_id,))

        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
            embedding_bytes = embedding.astype(np.float32).tobytes()

            cursor.execute("""
                INSERT INTO material_embeddings
                (material_id, chunk_id, chunk_text, chunk_start_pos, chunk_end_pos,
                 embedding_model, embedding_vector, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                material_id,
                i,
                chunk['text'],
                chunk.get('start_pos', 0),
                chunk.get('end_pos', len(chunk['text'])),
                model_name,
                embedding_bytes,
                datetime.now().isoformat()
            ))

        conn.commit()
        conn.close()

        logger.info(f"Computed embeddings for material {material_id}: {len(chunks)} chunks")
        return True, len(chunks)

    except ImportError as e:
        logger.error(f"RAG dependencies not installed: {e}")
        return False, 0
    except Exception as e:
        logger.error(f"Error computing embeddings: {e}")
        return False, 0

def retrieve_relevant_materials(deck_id, query, top_k=10, model_name='BAAI/bge-small-en-v1.5', min_similarity=0.0):
    """
    Retrieve relevant material chunks using RAG semantic search

    HYBRID APPROACH (cascading fallback):
    1. Try neural embeddings (FastEmbed) - best quality
    2. If unavailable, use TF-IDF - good quality, no dependencies
    3. If no embeddings, fall back to current approach (caller handles this)

    Args:
        deck_id: Anki deck ID
        query: Query text (e.g., question + user answer)
        top_k: Number of chunks to retrieve
        model_name: FastEmbed model name

    Returns:
        tuple: (formatted_context: str, metadata: dict)
    """
    # Try neural embeddings first (best quality if available)
    try:
        from sentence_transformers import SentenceTransformer
        import numpy as np

        # Initialize model
        # Using sentence-transformers (bundled with Anki 25.x)
        model = SentenceTransformer(model_name)

        # Get all materials for this deck
        materials = get_deck_materials(deck_id, include_content=False)
        if not materials:
            return "", {"chunks_retrieved": 0, "materials_searched": 0, "method": "RAG"}

        # Validate and sanitize material IDs (defense in depth)
        material_ids = []
        for m in materials:
            mid = m['id']
            if not isinstance(mid, int):
                try:
                    mid = int(mid)
                except (ValueError, TypeError):
                    logger.warning(f"Invalid material ID (skipping): {mid}")
                    continue
            material_ids.append(mid)

        if not material_ids:
            logger.warning(f"No valid material IDs found for deck {deck_id}")
            return "", {"chunks_retrieved": 0, "materials_searched": 0, "method": "RAG"}

        # Load embeddings from database
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Use parameterized query with dynamically generated placeholders
        # NOTE: placeholders variable only contains '?' characters (safe), not user data
        placeholders = ','.join('?' * len(material_ids))
        cursor.execute(
            f"""
            SELECT material_id, chunk_id, chunk_text, embedding_vector
            FROM material_embeddings
            WHERE material_id IN ({placeholders})
            AND embedding_model = ?
            """,
            material_ids + [model_name]
        )

        rows = cursor.fetchall()
        conn.close()

        if not rows:
            # No embeddings computed yet - return empty with flag
            logger.warning(f"No embeddings found for deck {deck_id}. Embeddings need to be computed.")
            return "", {"error": "no_embeddings", "chunks_retrieved": 0, "materials_searched": len(materials), "method": "RAG"}

        # Embed query (suppress progress bar inside Anki UI)
        query_embedding = model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=False,
            show_progress_bar=False
        )[0]

        # Calculate similarities
        chunk_embeddings = []
        chunk_data = []

        for material_id, chunk_id, chunk_text, embedding_bytes in rows:
            embedding = np.frombuffer(embedding_bytes, dtype=np.float32)
            chunk_embeddings.append(embedding)

            # Get material filename
            material = next((m for m in materials if m['id'] == material_id), None)
            filename = material['original_filename'] if material else 'Unknown'

            chunk_data.append({
                'material_id': material_id,
                'chunk_id': chunk_id,
                'text': chunk_text,
                'filename': filename
            })

        # Compute cosine similarities
        chunk_embeddings = np.array(chunk_embeddings)
        query_norm = query_embedding / np.linalg.norm(query_embedding)
        chunk_norms = chunk_embeddings / np.linalg.norm(chunk_embeddings, axis=1, keepdims=True)
        similarities = np.dot(chunk_norms, query_norm)

        # Get top-k
        # Apply similarity cutoff
        valid_indices = [i for i, sim in enumerate(similarities) if sim >= min_similarity]
        if not valid_indices:
            return "", {"error": "no_relevant_chunks", "method": "RAG"}

        # Sort valid by similarity
        valid_indices_sorted = sorted(valid_indices, key=lambda i: similarities[i], reverse=True)
        top_indices = valid_indices_sorted[:top_k]

        # Format context
        context_parts = []
        sources_used = set()

        for idx in top_indices:
            chunk = chunk_data[idx]
            score = similarities[idx]

            sources_used.add(chunk['filename'])
            context_parts.append(f"\n[SOURCE: {chunk['filename']}] (relevance: {score:.3f})\n{chunk['text']}\n")

        context = ''.join(context_parts)

        metadata = {
            "method": "RAG",
            "chunks_retrieved": len(top_indices),
            "materials_searched": len(materials),
            "sources_used": list(sources_used),
            "avg_relevance": float(np.mean([similarities[idx] for idx in top_indices])),
            "total_chars": len(context)
        }

        logger.info(f"Neural RAG retrieved {len(top_indices)} chunks ({len(context)} chars) from {len(materials)} materials")
        return context, metadata

    except ImportError as e:
        # Neural embeddings not available, fall back to TF-IDF
        logger.info(f"Neural embeddings not available ({e}), falling back to TF-IDF")
        return retrieve_tfidf(deck_id, query, top_k)

    except Exception as e:
        # Neural retrieval failed, try TF-IDF fallback
        logger.warning(f"Neural RAG failed ({e}), falling back to TF-IDF")
        return retrieve_tfidf(deck_id, query, top_k)

# Initialize tables on import
init_materials_table()
init_embeddings_table()
