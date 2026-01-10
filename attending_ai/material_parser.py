"""
Material Parser for AttendingAI
Extracts text content from PDF and DOCX files
"""

import sys
import os
from pathlib import Path
from .logging_config import get_logger, LOGGER_MATERIALS

# Initialize logger
logger = get_logger(LOGGER_MATERIALS)

# Ensure vendor directory is in path
vendor_dir = os.path.join(os.path.dirname(__file__), 'vendor')
if vendor_dir not in sys.path:
    sys.path.insert(0, vendor_dir)

def parse_pdf(filepath):
    """
    Extract text from PDF file

    Args:
        filepath: Path to PDF file

    Returns:
        tuple: (success: bool, content: str or error_message, metadata: dict)
    """
    try:
        import PyPDF2

        filepath = Path(filepath)
        if not filepath.exists():
            return False, f"File not found: {filepath}", {}

        with open(filepath, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            num_pages = len(pdf_reader.pages)

            # Extract text from all pages
            text_content = []
            for page_num in range(num_pages):
                try:
                    page = pdf_reader.pages[page_num]
                    page_text = page.extract_text()
                    if page_text.strip():
                        text_content.append(f"--- Page {page_num + 1} ---\n{page_text}")
                except Exception as e:
                    logger.warning(f"Could not extract page {page_num + 1}: {e}")
                    text_content.append(f"--- Page {page_num + 1} ---\n[Error extracting page content]")

            full_text = "\n\n".join(text_content)
            word_count = len(full_text.split())

            metadata = {
                'page_count': num_pages,
                'word_count': word_count,
                'file_type': 'pdf'
            }

            logger.info(f"Parsed PDF: {filepath.name} ({num_pages} pages, {word_count} words)")
            return True, full_text, metadata

    except ImportError:
        error_msg = "PyPDF2 library not found. Please ensure vendor libraries are installed."
        logger.error(error_msg)
        return False, error_msg, {}
    except Exception as e:
        error_msg = f"Error parsing PDF: {str(e)}"
        logger.error(error_msg)
        return False, error_msg, {}

def parse_docx(filepath):
    """
    Extract text from DOCX file

    Args:
        filepath: Path to DOCX file

    Returns:
        tuple: (success: bool, content: str or error_message, metadata: dict)
    """
    try:
        import docx

        filepath = Path(filepath)
        if not filepath.exists():
            return False, f"File not found: {filepath}", {}

        doc = docx.Document(filepath)

        # Extract text from paragraphs
        text_content = []
        for para in doc.paragraphs:
            if para.text.strip():
                text_content.append(para.text)

        # Extract text from tables
        for table in doc.tables:
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    if cell.text.strip():
                        row_text.append(cell.text)
                if row_text:
                    text_content.append(" | ".join(row_text))

        full_text = "\n\n".join(text_content)
        word_count = len(full_text.split())
        para_count = len(doc.paragraphs)

        metadata = {
            'page_count': para_count,  # Using paragraph count as proxy for pages
            'word_count': word_count,
            'file_type': 'docx'
        }

        logger.info(f"Parsed DOCX: {filepath.name} ({para_count} paragraphs, {word_count} words)")
        return True, full_text, metadata

    except ImportError:
        error_msg = "python-docx library not found. Please ensure vendor libraries are installed."
        logger.error(error_msg)
        return False, error_msg, {}
    except Exception as e:
        error_msg = f"Error parsing DOCX: {str(e)}"
        logger.error(error_msg)
        return False, error_msg, {}

def parse_material(filepath):
    """
    Parse a material file (auto-detect type)

    Args:
        filepath: Path to file (PDF or DOCX)

    Returns:
        tuple: (success: bool, content: str or error_message, metadata: dict)
    """
    filepath = Path(filepath)
    extension = filepath.suffix.lower()

    if extension == '.pdf':
        return parse_pdf(filepath)
    elif extension in ['.docx', '.doc']:
        if extension == '.doc':
            # Old .doc format not supported, only .docx
            return False, "Legacy .doc format not supported. Please convert to .docx", {}
        return parse_docx(filepath)
    else:
        return False, f"Unsupported file type: {extension}. Only PDF and DOCX files are supported.", {}

def get_preview_text(content, max_chars=500):
    """
    Get a preview of the content (first N characters)

    Args:
        content: Full text content
        max_chars: Maximum characters to return

    Returns:
        str: Preview text
    """
    if not content:
        return "[Empty content]"

    preview = content[:max_chars]
    if len(content) > max_chars:
        preview += "..."

    return preview

# Test function for debugging
def test_parser():
    """Test the parser with sample files (if available)"""
    import sys

    if len(sys.argv) < 2:
        print("Usage: python material_parser.py <filepath>")
        return

    filepath = sys.argv[1]
    success, content, metadata = parse_material(filepath)

    if success:
        print(f"\nSuccess! Metadata: {metadata}")
        print(f"\nPreview:\n{get_preview_text(content, 500)}")
    else:
        print(f"\nFailed: {content}")

if __name__ == "__main__":
    test_parser()
