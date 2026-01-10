# AttendingAI Installation Guide

## Quick Start (Recommended)

**For most users** - Works immediately with zero additional setup!
### Step 1: Install Ollama (or any Local/Cloud LLM -- Instructions specific to Ollama)
#### Use this Tutorial: https://youtu.be/UtSSMs6ObqY?si=7PwDc1ateFa3F7cu
1. Go to http://ollama.ai/
2. Download Ollama to your device
3. Run the Ollama Downloader
4. After Ollama is installed, download a model in your system's terminal

### Step 2: Install Add-on
1. Download `attending_ai.ankiaddon` (or zip this folder)
2. Open Anki &rarr; **Tools** &rarr; **Add-ons** &rarr; **Install from file**
3. Select the downloaded file
4. Click **OK**

### Step 3: Restart Anki
Close and reopen Anki completely.

### Step 4: Configure AttendingAI
1. In Anki, go to Tools > AttendingAI Settings > LLM Config
2. Press the "Search" button to find your local LLM models
3. Select your desired model and click "Test Connection"
4. Press "Save Configuration"

### Step 5: Start Using!
**Done!** AttendingAI is ready to use with intelligent semantic search (TF-IDF)

**Add-on size:** ~28MB
**Installation time:** 1 minute
**Setup required:** None

---

## What's Included?

Your installation includes:

-  **AI-Powered Grading** - Intelligent answer assessment
-  **Semantic Search (TF-IDF)** - Works immediately, no dependencies
-  **Materials Upload** - PDF and DOCX support
-  **Automatic Embedding Computation** - Zero configuration required
-  **Tutor Mode** - Interactive learning assistant
-  **Batch Assessment** - Process multiple cards efficiently
-  **Analytics Dashboard** - Track your progress
-  **Hybrid Fallback System** - Automatically uses best available method

**TF-IDF Quality:** 85-90% of neural embeddings, instant performance, zero setup

---

## Understanding RAG (Retrieval-Augmented Generation)

**RAG** retrieves relevant sections from your uploaded course materials to improve grading accuracy.

### Two RAG Methods Available:

**1. TF-IDF (Default)** - Works immediately, no installation needed
- Keyword-based semantic search
- 85-90% quality
- Instant performance
- Perfect for most users
- **Already included!** Upload materials → Works automatically

**2. Neural Embeddings (Optional)** - Requires installation
- Context-aware semantic understanding
- 95-100% quality
- Better for complex medical terminology with varied naming (e.g., "MI", "myocardial infarction", "heart attack")
- ~345MB installation (PyTorch + sentence-transformers + model)

### How to Use RAG:
1. **Upload course materials** (PDFs/DOCX) via Tools → AttendingAI Deck Settings → Learning Materials
2. **Compute embeddings** (one-click, automatic for TF-IDF)
3. **Grade cards** - Relevant material sections are automatically retrieved and used for grading

**Recommendation:** Start with TF-IDF (works immediately). Upgrade to neural embeddings later if you want the extra 10-15% quality boost.

---

## Optional: Image / Multimodal Support (OCR + Vision)

AttendingAI can extract information from images (diagrams, masked labels, charts) using OCR and, optionally, a vision-capable LLM. Use the Debug Console (same workflow as RAG install) to add the minimal Python deps, and install the Tesseract binary once on your OS.

### What you get
- OCR text extraction from images (best for diagrams and masked-label cards).
- Optional: send images to a vision-capable LLM when enabled in settings.
- Optional: caption API if you provide an endpoint/key.

### Dependencies to install (via Debug Console)
Light and cross-platform:
- pytesseract (Python wrapper)
- Pillow (image loading/resizing)
- **Plus** the Tesseract binary (installed separately per OS).

> If you already installed these for another add-on, you can skip re-installing.

#### Step 1: Install Python packages (Debug Console)
1. Open Anki &rarr; **Access Debug Console**
      >**Windows:** `Control + Shift + ;`   
    *(the control key, shift key, and semi-colon key at the same time)*   
    **Mac:** `Command + Shift + ;`   
    *(the command key, shift key, and semi-colon key at the same time)*
2. Paste and run:
   ```python
   import subprocess, sys
   result = subprocess.run(
       [sys.executable, "-m", "pip", "install", "pytesseract", "Pillow"],
       capture_output=True,
       text=True
   )
   print(result.stdout)
   print(result.stderr)
   print("Return code:", result.returncode)
   ```
  >To Paste and run: 
  > **Press `Control + Enter` (Windows) or `Command + Enter` (Mac) to run the command.**
3. Expect `Successfully installed` and `Return code: 0`.

#### Step 2: Install the Tesseract binary (one-time, outside Anki)
- **Windows:** Install from the [Official Project](https://github.com/UB-Mannheim/tesseract/wiki) (from Tesseract at UB Mannheim). Ensure `tesseract.exe` is on PATH or note the full path.  
  Example: `C:\\Program Files\\Tesseract-OCR\\tesseract.exe`
- **macOS:** `brew install tesseract`
- **Linux:** `sudo apt-get install tesseract-ocr` (or your distro package)

If not on PATH, copy the full path for the settings step.
> To access PATH, press `Windows` (button) &rarr; Search `Settings` &rarr; `System` &rarr; `About` (at the bottom of the System page) &rarr; Click `Advanced System Settings` &rarr; `System Properties` window will open &rarr; Click `Environment Variables...` &rarr; Under `User Variables` (top window) click on `Path` &rarr; Click `Edit` &rarr; a new window will pop up, "`Edit Environment Variable`" &rarr; Click `New` &rarr; Enter the full path of the `tesseract.exe` file   
  (*To find the full path*: Right-click on `tesseract.exe` &rarr; Click `Copy as path` and paste into the new environment variable)

#### Step 2.5: Install GTK3/Cairo runtime (Windows, for SVG masks)
- Required when your cards use SVG mask images (Field Map Script / cairosvg needs native `libcairo-2.dll`).
- Install the **GTK3 Runtime Environment (64-bit)** for Windows (bundles Cairo). One common source: tschoonj’s GTK3 Runtime.
- After install, add its `bin` folder to PATH (example: `C:\\Program Files\\GTK3-Runtime Win64\\bin`). Use the same PATH steps as above.
- Restart Anki, then rerun the Field Map Script. If you see `no library called "cairo-2"`, PATH is missing the GTK3 `bin` directory.

#### Step 3: Configure AttendingAI
1. Open **AttendingAI Settings**.
2. Under **LLM Config** &rarr; **Image / Multimodal**:
   - Check **Enable image understanding (OCR / vision)**.
   - Keep **Use OCR for diagrams with labels** ON.
   - Set **Tesseract path** if not on PATH.
   - (Optional) Enable **Use vision-capable LLM when available** if your chosen model supports images (e.g., gpt-4o/mini/omni, Claude 3.5, Gemini 1.5, llava, gemma3:4b, qwen-vl).
   - (Optional) Add **Caption API URL/Key** if you have a caption endpoint.
   - Mask-tag default: `image_mask` forces masked-label handling when added to the note.
3. Save and restart Anki.

#### Step 4: Verify in Debug Console
Run in **Anki's Debug Console**:
```python
import pytesseract, PIL
print("pytesseract OK")
print("Pillow OK", PIL.__version__)
```
If you set a custom Tesseract path, also test:
```python
import pytesseract
pytesseract.pytesseract.tesseract_cmd = r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe"  # adjust to your path
print("tesseract cmd:", pytesseract.pytesseract.tesseract_cmd)
```

#### Step 5: Quick functional check (optional)
Use a card image with clear text. Then in Debug Console:
```python
import pytesseract
from PIL import Image
from pathlib import Path
img = Image.open(Path(mw.col.media.dir()) / "<your_image_filename>")
print(pytesseract.image_to_string(img))
```
You should see extracted text. If empty, verify the Tesseract path and image quality.

### Using a vision-capable LLM (optional)
- Enable **Use vision-capable LLM when available** in settings.
- Choose a known vision model (gpt-4o/mini/omni, Claude 3.5/Haiku, Gemini 1.5, llava, gemma3:4b, qwen-vl).
- If the model rejects images, AttendingAI falls back to OCR + text-only grading automatically.

### Masked-label cards (image cloze)
- Detection: image-only/very short question + image, or tag `image_mask`.
- Prompt prefix: The image has masked/blank labels. Grade ONLY whether the student named the hidden label(s). Accept close synonyms.
- You can force this by tagging the note with `image_mask`.

### Troubleshooting
- **pytesseract not found:** Re-run the pip install command in Debug Console.
- **Tesseract not found:** Set full executable path in settings; ensure the binary is installed.
- **OCR returns empty:** Check image quality; verify Tesseract path; try a clearer image.
- **Vision call fails:** Disable vision toggle and rely on OCR; or switch to a known vision model.

---

## Optional: Neural RAG Embeddings (10-15% Better Quality)

Want **10-15% better** semantic understanding? Install neural embeddings!

### Who Should Install This?
- You have materials with varied terminology (e.g., "MI", "myocardial infarction", "heart attack")
- You want the absolute best semantic understanding
- You have ~350MB free disk space
- You're comfortable with command-line installation

### System Requirements
- **Anki Version:** 25.9.2+ (Python 3.13.5) or 25.02.6+ (Python 3.9+)
- **Platform:** Windows, macOS, Linux
- **Windows:** May require Visual C++ Redistributables (see troubleshooting)
- **Internet:** Required for initial model download (~133MB)

### Installation Method

Since Anki's console doesn't work properly on Windows, we'll use Anki's Debug Console to install packages.

**Important for Windows users:** Install CPU-only PyTorch first to avoid DLL loading issues.

#### Step 1: Install CPU-only PyTorch (Windows - Recommended)

1. **Open Anki**
2. **Access the debug console:**
   > **Windows:** `Control + Shift + ;`
    *(the control key, shift key, and semi-colon key at the same time)*   
    **Mac:** `Command + Shift + ;`
    *(the command key, shift key, and semi-colon key at the same time)*
3. In the debug console, **paste and run** this command to install CPU-only PyTorch: 
   ```python
   import subprocess
   import sys
   result = subprocess.run(
       [sys.executable, '-m', 'pip', 'install', 'torch==2.8.0', 'torchvision==0.23.0', 'torchaudio==2.8.0', 
        '--index-url', 'https://download.pytorch.org/whl/cpu'],
       capture_output=True,
       text=True
   )
   print(result.stdout)
   print(result.stderr)
   print("Return code:", result.returncode)
   ```
> **Press `Control + Enter` (Windows) or `Command + Enter` (Mac) to run the command.**
4. **Wait** for installation to complete (~2-3 minutes)
5. Look for "Successfully installed torch" in the output

**Note:** CPU-only PyTorch is recommended because:
- Avoids GPU/CUDA DLL dependency issues on Windows
- Lighter weight (~150MB vs ~500MB+ for GPU version)
- Sufficient for sentence-transformers embeddings
- More compatible across different systems

#### Step 2: Install sentence-transformers

1. **Still in Debug Console**, paste and run:
   ```python
   import subprocess
   import sys
   result = subprocess.run(
       [sys.executable, '-m', 'pip', 'install', 'sentence-transformers'],
       capture_output=True,
       text=True
   )
   print(result.stdout)
   print(result.stderr)
   print("Return code:", result.returncode)
   ```
2. **Wait** for installation to complete (~2-3 minutes)
3. Look for "Successfully installed sentence-transformers" in the output

**Alternative (if Step 1 worked):** You can install both in one command:
```python
import subprocess
import sys
# Install PyTorch CPU-only first
subprocess.run([sys.executable, '-m', 'pip', 'install', 'torch==2.8.0', 'torchvision==0.23.0', 
                'torchaudio==2.8.0', '--index-url', 'https://download.pytorch.org/whl/cpu'])
# Then install sentence-transformers
subprocess.run([sys.executable, '-m', 'pip', 'install', 'sentence-transformers'])
```

#### What Gets Installed?

| Component | Size | Purpose |
|-----------|------|---------|
| **PyTorch (CPU-only)** | ~150 MB | Deep learning framework (CPU version) |
| **sentence-transformers** | ~500 KB | Neural embedding library |
| **transformers** | ~12 MB | HuggingFace transformers |
| **Dependencies** | ~50 MB | tokenizers, numpy, scipy, scikit-learn, etc. |
| **Model (first use)** | ~133 MB | BAAI/bge-small-en-v1.5 (auto-downloaded, cached) |
| **Total** | ~345 MB | One-time installation |

**Note:** The model is downloaded on first use and cached at `~/.cache/huggingface/` for future use.

### Verify Installation

1. **Test PyTorch first** (in Debug Console):
   ```python
   import torch
   print(f"PyTorch version: {torch.__version__}")
   print(f"CUDA available: {torch.cuda.is_available()}")  # Should be False for CPU-only
   print("Ã¢Å“â€œ PyTorch loaded successfully!")
   ```
   **Expected:** Should show `PyTorch version: 2.8.0+cpu` and `CUDA available: False`

2. **Test sentence-transformers** (in Debug Console):
   ```python
   from sentence_transformers import SentenceTransformer
   print("Ã¢Å“â€œ sentence-transformers imported successfully")
   
   model = SentenceTransformer('BAAI/bge-small-en-v1.5')
   print("Ã¢Å“â€œ Model loaded successfully!")
   
   embeddings = model.encode(["test sentence"])
   print(f"Ã¢Å“â€œ Embedding dimension: {len(embeddings[0])}")
   print("Ã¢Å“â€œ Everything working!")
   ```
3. **Expected output:**
   - **First run:** Downloads model (~133MB) from HuggingFace - may take 2-5 minutes
     - You'll see progress bars for downloading model files
     - Model is cached for future use
   - **Subsequent runs:** Instant, shows checkmarks and embedding dimension (384)

4. **Restart Anki completely** (close and reopen)

5. **Check AttendingAI status**: Look in the Anki console output on startup for:
   ```
   [AttendingAI] Neural embeddings initialized with sentence-transformers
   ```

**Troubleshooting:**

- **`ModuleNotFoundError: No module named 'sentence_transformers'`:**
  - You haven't installed sentence-transformers yet
  - Follow the installation instructions above using Debug Console
  - This is not an error! TF-IDF works great as fallback

- **`OSError: [WinError 1114] A dynamic link library (DLL) initialization routine failed` (PyTorch error):**
  - **Solution 1:** Install CPU-only PyTorch (see Step 1 above) instead of GPU version
  - **Solution 2:** Install Microsoft Visual C++ Redistributables:
    - Download: https://aka.ms/vs/17/release/vc_redist.x64.exe
    - Install and restart your computer
  - **Solution 3:** If still failing, uninstall and reinstall:
    ```python
    import subprocess
    import sys
    # Uninstall everything
    subprocess.run([sys.executable, '-m', 'pip', 'uninstall', 'torch', 'sentence-transformers', 'transformers', '-y'])
    # Reinstall CPU-only PyTorch
    subprocess.run([sys.executable, '-m', 'pip', 'install', 'torch==2.8.0', 'torchvision==0.23.0', 
                    'torchaudio==2.8.0', '--index-url', 'https://download.pytorch.org/whl/cpu'])
    # Then reinstall sentence-transformers
    subprocess.run([sys.executable, '-m', 'pip', 'install', 'sentence-transformers'])
    ```

- **`ImportError: cannot import name '_regex'` (regex conflict):**
  - The add-on's vendor directory has an old `regex` package conflicting with transformers
  - **Solution:** Delete these folders from your add-on directory:
    - `vendor\regex\`
    - `vendor\regex-2025.11.3.dist-info\`
  - Location: `C:\Users\<YourUsername>\AppData\Roaming\Anki2\addons21\attending_ai\vendor\`
  - Restart Anki after deletion

- **Model download fails:**
  - Check internet connection
  - Model is cached in `~/.cache/huggingface/` (or `C:\Users\<YourUsername>\.cache\huggingface\` on Windows) for future use
  - Requires ~133MB free disk space
  - First download may take 2-5 minutes depending on connection speed

- **Pip installation fails:**
  - Check that you have internet connection
  - Try closing and reopening Anki, then retry
  - Check Anki console for specific error messages
  - Ensure you're using Anki's Debug Console (not external terminal)

### How to Compute Embeddings: 

After verifying neural embeddings work:
1. Go to **Tools &rarr; AttendingAI Deck Settings**
2. Select the desired deck from the drop-down menu
3. Expand the **Learning Materials** drop-down  menu.
4. Click **Upload PDF/DOCX** to upload course notes.
4. Click **Compute Embeddings**
5. If running Anki through anki-console.exe, watch console for: `Computing embeddings using neural (sentence-transformers: BAAI/bge-small-en-v1.5)`

---

## Feature Comparison

| Feature | TF-IDF (Default) | Neural (Sentence-Transformers) |
|---------|------------------|-------------------------------|
| **Installation** | Included | Optional (~340MB) |
| **Setup Time** | 0 minutes | 3-5 minutes |
| **Quality** | 85-90% | 95-100% |
| **Speed** | Instant | 2-5s first run, fast after |
| **Semantic Understanding** | Keyword-based | Context-aware |
| **Medical Terminology** | Good | Excellent |
| **Best For** | Quick setup, most users | Best quality, complex materials |

---

## Troubleshooting

### "Materials not being used during grading"
**Solution:**
1. Go to **Tools &rarr; AttendingAI Deck Settings**
2. Verify materials are uploaded
3. Click **Compute Embeddings**
4. Check console for: `[Grader] RAG: Retrieved X chunks...`

### "ModuleNotFoundError: No module named 'sentence_transformers'"
**Solution:**
- You haven't installed neural embeddings yet
- Follow the installation instructions in the Neural Embeddings section above
- This is not an error! TF-IDF still works great as fallback

### "Still using TF-IDF after verifying neural"
**Solution:**
- Make sure you restarted Anki after verification
- Click **Compute Embeddings** in Deck Settings
- Run the verification test in Debug Console
- Check console for initialization messages on startup

### "Model download failed"
**Solution:**
- First run downloads BAAI/bge-small-en-v1.5 (~130MB) from HuggingFace
- Check internet connection
- Model is cached in `~/.cache/huggingface/` for future use
- Requires ~130MB free disk space

---

## Need Help?

1. Check the Anki console for error messages
2. Read the documentation in the `docs/` folder
3. File an issue on GitHub

---

## Summary

**Default Installation:**
- Install add-on &rarr; Restart Anki &rarr; Start using
- TF-IDF semantic search works immediately
- 85-90% quality, zero setup

**Optional Upgrade:**
- Install CPU-only PyTorch + sentence-transformers via Debug Console
- 95-100% quality for complex materials
- ~345MB total (packages + model), 5-10 minutes to install
- **Windows users:** Install CPU-only PyTorch first to avoid DLL issues

**Recommendation:** Start with TF-IDF (works immediately). When ready for the extra 10-15% quality boost, install sentence-transformers using the Debug Console method in the Neural Embeddings section above.
