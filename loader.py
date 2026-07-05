from pathlib import Path
from pypdf import PdfReader
from docx import Document

def load_text_file(path):
    """Load a .txt or .md file and return its content as a string."""
    file_path = Path(path)
    text = file_path.read_text(encoding="utf-8")
    return text

def load_pdf_file(path):
    """Load a .pdf file and return its content as a string."""
    reader = PdfReader(path)
    text_parts = []
    for page in reader.pages:
        page_text = page.extract_text()
        text_parts.append(page_text)
    full_text = "\n".join(text_parts)
    return full_text

def load_docx_file(path):
    """Load a .docx file and return its content as a string."""
    doc = Document(path)
    text_parts = []
    for paragraph in doc.paragraphs:
        text_parts.append(paragraph.text)
    full_text = "\n".join(text_parts)
    return full_text

def load_pptx_file(path):
    """Load a PowerPoint file. Returns the extracted text from all slides + notes."""
    from pptx import Presentation
    
    prs = Presentation(path)
    parts = []
    
    for slide_num, slide in enumerate(prs.slides, start=1):
        slide_text = []
        
        # Extract text from all shapes (titles, bullets, text boxes)
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        slide_text.append(text)
        
        # Extract speaker notes
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                slide_text.append(f"[Speaker notes: {notes}]")
        
        if slide_text:
            parts.append(f"--- Slide {slide_num} ---\n" + "\n".join(slide_text))
    
    return "\n\n".join(parts)


def load_xlsx_file(path):
    """Load an Excel file. Returns the extracted text from all sheets, cell by cell."""
    from openpyxl import load_workbook
    
    wb = load_workbook(path, data_only=True)
    parts = []
    
    for sheet_name in wb.sheetnames:
        sheet = wb[sheet_name]
        sheet_text = [f"--- Sheet: {sheet_name} ---"]
        
        for row in sheet.iter_rows(values_only=True):
            # Skip rows where every cell is empty
            row_values = [str(cell).strip() if cell is not None else "" for cell in row]
            if any(row_values):
                sheet_text.append(" | ".join(row_values))
        
        if len(sheet_text) > 1:  # has actual content beyond the header line
            parts.append("\n".join(sheet_text))
    
    return "\n\n".join(parts)

def load_document(path):
    """
    Load any supported document type and return a structured dict.
    
    Returns:
        {
            "text": <the document content as a string>,
            "metadata": {
                "source_path": <full path to file>,
                "file_name": <just the filename>,
                "file_type": <extension without the dot>,
            }
        }
    
    Raises ValueError if the file type isn't supported.
    """
    file_path = Path(path)
    extension = file_path.suffix.lower().lstrip(".")
    
    if extension in ("txt", "md"):
        text = load_text_file(file_path)
    elif extension == "pdf":
        text = load_pdf_file(file_path)
    elif extension == "docx":
        text = load_docx_file(file_path)
    elif extension == "pptx":
        text = load_pptx_file(file_path)
    elif extension == "xlsx":
        text = load_xlsx_file(file_path)
    else:
        raise ValueError(f"Unsupported file type: .{extension}")
    
    return {
        "text": text,
        "metadata": {
            "source_path": str(file_path),
            "file_name": file_path.name,
            "file_type": extension,
        }
    }


SUPPORTED_EXTENSIONS = {'txt', 'md', 'pdf', 'docx', 'pptx', 'xlsx'}


def load_folder(folder_path):
    """
    Recursively load all supported documents from a folder.
    
    Returns:
        A list of document dicts (same shape as load_document returns).
        Unsupported files are skipped silently.
        Files that fail to load are skipped with a warning printed.
    """
    folder = Path(folder_path)
    
    if not folder.exists():
        raise FileNotFoundError(f"Folder does not exist: {folder_path}")
    
    if not folder.is_dir():
        raise NotADirectoryError(f"Path is not a folder: {folder_path}")
    
    documents = []
    
    # rglob("*") walks every file recursively
    for file_path in folder.rglob("*"):
        # Skip directories themselves
        if file_path.is_dir():
            continue
        
        # Skip hidden files (start with a dot)
        if file_path.name.startswith("."):
            continue
        
        # Check if extension is supported
        extension = file_path.suffix.lower().lstrip(".")
        if extension not in SUPPORTED_EXTENSIONS:
            continue
        
        # Try to load the file
        try:
            doc = load_document(file_path)
            documents.append(doc)
        except Exception as e:
            print(f"⚠️  Failed to load {file_path.name}: {e}")
            continue
    
    return documents
    
if __name__ == "__main__":
    folder_path = "./sample_documents/"
    
    print(f"Loading all documents from: {folder_path}\n")
    documents = load_folder(folder_path)
    
    print(f"✅ Loaded {len(documents)} documents\n")
    
    for doc in documents:
        meta = doc["metadata"]
        print(f"  - {meta['file_name']:35} ({meta['file_type']:5}) {len(doc['text']):>6} chars")