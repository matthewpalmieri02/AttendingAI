"""
Configuration management for AttendingAI
Provides a GUI for setting LLM endpoints and preferences
"""

import os
import json
from pathlib import Path
from aqt import mw
from aqt.qt import (
    QDialog,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QLabel,
    QComboBox,
    QHBoxLayout,
    QApplication,
    QWidget,
    QSpinBox,
    QDoubleSpinBox,
    QCheckBox,
)
from aqt.utils import showInfo, tooltip, showWarning
from .compat import get_echo_mode
from .llm_auto_detect import discover_llms

CONFIG_FILE = Path(__file__).parent / "config.json"

# Default configuration
DEFAULT_CONFIG = {
    "llm_url": "",
    "llm_model": "",
    "llm_display_name": "",
    "llm_service": "",
    "api_key": "",
    "save_to_field": "AI_Feedback",
    "auto_tag": False,
    "llm_temperature": 0.0,
    "llm_max_tokens": 1500,
    "rag_top_k": 5,
    "rag_max_chars": 15000,
    "rag_min_relevance": 0.25,
    "grading_profile": "balanced",
    # Multimodal defaults
    "enable_image_understanding": True,
    "use_vision_llm": False,
    "use_image_ocr": True,
    "caption_api_url": "",
    "caption_api_key": "",
    "tesseract_path": "",
    "force_mask_tag": "image_mask",
    # M10: LLM-assisted OCR correction
    "enable_ocr_correction": True,  # Auto-correct garbled OCR using LLM
    "ocr_correction_model": "",  # Empty = use main llm_model; can set lightweight like "llama3.2:3b"
    "ocr_quality_threshold": 0.5,  # Trigger correction if quality score below this
}

def load_config():
    """Load configuration from file or environment variables"""
    config = DEFAULT_CONFIG.copy()
    
    # Try to load from config file
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r') as f:
                saved_config = json.load(f)
                config.update(saved_config)
        except Exception:
            pass
    
    # Environment variables take precedence
    if os.environ.get("LLM_URL"):
        config["llm_url"] = os.environ.get("LLM_URL")
    if os.environ.get("LLM_MODEL"):
        config["llm_model"] = os.environ.get("LLM_MODEL")
    if os.environ.get("LLM_API_KEY"):
        config["api_key"] = os.environ.get("LLM_API_KEY")
    
    return config

def save_config(config):
    """
    Save configuration to file

    SECURITY WARNING: API keys are stored in plain text in config.json.
    For production use, consider using:
    - Anki's built-in secure storage (if available)
    - Python keyring library for OS-level credential storage
    - Environment variables for sensitive keys (avoid committing to version control)
    """
    try:
        # Ensure parent directory exists
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)

        # Write config file with restricted permissions (owner read/write only)
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)

        # Set restrictive file permissions (Unix/Linux/Mac only)
        # Windows: file permissions are handled differently
        try:
            import stat
            os.chmod(CONFIG_FILE, stat.S_IRUSR | stat.S_IWUSR)  # 0o600
            print(f"[Config] Set restrictive permissions on {CONFIG_FILE}")
        except (OSError, AttributeError) as e:
            # Windows or permission error - log but don't fail
            print(f"[Config] Could not set restrictive permissions: {e}")

        return True
    except Exception as e:
        showInfo(f"Failed to save config: {e}")
        return False

class LLMConfigForm(QWidget):
    """Reusable LLM configuration form."""

    CUSTOM_OPTION_ID = "__custom__"

    def __init__(self, initial_config: dict | None = None):
        super().__init__()
        self.initial_config = initial_config or {}
        self.available_llms = discover_llms()
        self._build_ui()
        self._apply_initial_config(self.initial_config)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Apply dark theme styling to match AttendingAI Settings
        self.setStyleSheet("color: white;")

        info_label = QLabel(
            "Use Search to discover local LLMs (Ollama, LM Studio) or enter details manually.\n"
            "Manual entry is available for custom endpoints."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #aaa;")
        layout.addWidget(info_label)

        form = QFormLayout()

        # Basic settings
        model_label = QLabel("Model:")
        model_label.setStyleSheet("color: white;")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("http://localhost:11434/v1/chat/completions")

        self.model_combo = QComboBox()
        self.model_combo.setEditable(False)
        self.model_combo.setMinimumWidth(280)
        self.model_combo.setStyleSheet("""
            QComboBox {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                padding: 4px;
                font-size: 10pt;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid white;
            }
        """)

        self.search_btn = QPushButton("Search")
        self.search_btn.setToolTip("Scan your device for local LLM servers and refresh the list.")
        self.search_btn.clicked.connect(self._run_search)

        model_row = QHBoxLayout()
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.search_btn)
        form.addRow(model_label, model_row)

        # Hint moved to main area
        self.model_hint_label = QLabel("")
        self.model_hint_label.setStyleSheet("color: #aaa; font-size: 11px;")
        self.model_hint_label.setWordWrap(True)
        current_model_label = QLabel("Current Model:")
        current_model_label.setStyleSheet("color: white;")
        form.addRow(current_model_label, self.model_hint_label)

        layout.addLayout(form)

        # M3: Multimodal advanced settings only (core toggles moved to Features Tab)
        image_form = QFormLayout()
        image_header = QLabel("Image / Multimodal (Advanced Settings)")
        image_header.setStyleSheet("color: white; font-weight: bold;")
        image_form.addRow(image_header, QLabel(""))

        self.tesseract_path_input = QLineEdit()
        self.tesseract_path_input.setPlaceholderText("Optional: path to Tesseract executable")
        self.tesseract_path_input.setToolTip("Optional. Set if Tesseract is not in PATH.")
        image_form.addRow(QLabel("Tesseract path:"), self.tesseract_path_input)

        self.caption_api_url_input = QLineEdit()
        self.caption_api_url_input.setPlaceholderText("Optional: caption API endpoint")
        self.caption_api_url_input.setToolTip("Optional vision caption API endpoint. Leave blank to skip cloud captioning.")
        image_form.addRow(QLabel("Caption API URL:"), self.caption_api_url_input)

        self.caption_api_key_input = QLineEdit()
        self.caption_api_key_input.setEchoMode(get_echo_mode())
        self.caption_api_key_input.setPlaceholderText("Optional")
        self.caption_api_key_input.setToolTip("Optional API key for caption endpoint.")
        image_form.addRow(QLabel("Caption API Key:"), self.caption_api_key_input)

        self.mask_tag_input = QLineEdit()
        self.mask_tag_input.setPlaceholderText("image_mask")
        self.mask_tag_input.setToolTip("Tag to force masked-label mode for image cards.")
        image_form.addRow(QLabel("Mask tag:"), self.mask_tag_input)

        layout.addLayout(image_form)

        # Advanced expander
        self.advanced_btn = QPushButton("▶ Advanced")
        self.advanced_btn.setFlat(True)
        self.advanced_btn.setStyleSheet("""
            QPushButton { text-align: left; padding: 4px; color: #3498db; border: none; }
            QPushButton:hover { color: #2980b9; }
        """)
        layout.addWidget(self.advanced_btn)

        self.advanced_widget = QWidget()
        adv_form = QFormLayout(self.advanced_widget)
        adv_form.setContentsMargins(12, 0, 0, 0)

        self.custom_model_input = QLineEdit()
        self.custom_model_input.setPlaceholderText("Enter custom Model ID")
        self.custom_model_input.setVisible(False)
        self.custom_model_label = QLabel("Custom model:")
        self.custom_model_label.setVisible(False)
        self.custom_model_label.setStyleSheet("color: white;")
        custom_note = QLabel("Enter custom Model ID")
        custom_note.setStyleSheet("color: #aaa; font-size: 10px;")
        custom_note.setWordWrap(True)
        custom_note.setVisible(False)
        self.custom_hint_label = custom_note
        adv_form.addRow(self.custom_model_label, self.custom_model_input)
        adv_form.addRow("", self.custom_hint_label)

        # Helper function to add labeled controls with tooltips (no buttons)
        def _add_labeled_control(label_text, control, tooltip_text):
            label = QLabel(label_text)
            label.setStyleSheet("color: white;")
            control.setToolTip(tooltip_text)
            adv_form.addRow(label, control)

        self.url_input.setToolTip("Endpoint for chat/completions API (OpenAI/Ollama/LM Studio, etc).")
        _add_labeled_control("LLM Endpoint URL:", self.url_input, "Endpoint for chat/completions API (OpenAI/Ollama/LM Studio, etc).")

        self.key_input = QLineEdit()
        self.key_input.setEchoMode(get_echo_mode())
        self.key_input.setPlaceholderText("Leave empty for local models")
        self.key_input.setToolTip("API key for cloud endpoints; leave blank for local servers.")
        _add_labeled_control("API Key (optional):", self.key_input, "API key for cloud endpoints; leave blank for local servers.")

        # LLM parameters
        self.temp_input = QDoubleSpinBox()
        self.temp_input.setRange(0.0, 1.0)
        self.temp_input.setSingleStep(0.05)
        self.temp_input.setDecimals(2)
        self.temp_input.setToolTip("Higher = more varied responses; 0 = deterministic. Controls randomness in LLM responses.")
        _add_labeled_control("Temperature:", self.temp_input, "Higher = more varied responses; 0 = deterministic. Controls randomness in LLM responses.")

        self.max_tokens_input = QSpinBox()
        self.max_tokens_input.setRange(200, 4000)
        self.max_tokens_input.setSingleStep(100)
        self.max_tokens_input.setToolTip("Upper bound on response length (tokens) for grading JSON. Limits how long the LLM response can be.")
        _add_labeled_control("Max tokens:", self.max_tokens_input, "Upper bound on response length (tokens) for grading JSON. Limits how long the LLM response can be.")

        # RAG settings
        self.rag_top_k_input = QSpinBox()
        self.rag_top_k_input.setRange(1, 10)
        self.rag_top_k_input.setToolTip("Number of top relevant material chunks to include. More chunks = more context but larger prompts.")
        _add_labeled_control("RAG top_k:", self.rag_top_k_input, "Number of top relevant material chunks to include. More chunks = more context but larger prompts.")

        self.rag_max_chars_input = QSpinBox()
        self.rag_max_chars_input.setRange(1000, 80000)
        self.rag_max_chars_input.setSingleStep(1000)
        self.rag_max_chars_input.setToolTip("Max characters from materials if embeddings are missing. Fallback limit when RAG embeddings aren't available.")
        _add_labeled_control("RAG fallback chars:", self.rag_max_chars_input, "Max characters from materials if embeddings are missing. Fallback limit when RAG embeddings aren't available.")

        self.rag_min_relevance_input = QDoubleSpinBox()
        self.rag_min_relevance_input.setRange(0.0, 1.0)
        self.rag_min_relevance_input.setSingleStep(0.05)
        self.rag_min_relevance_input.setDecimals(2)
        self.rag_min_relevance_input.setToolTip("Minimum cosine similarity for a chunk to be kept. Higher = stricter relevance filtering.")
        _add_labeled_control("RAG min relevance:", self.rag_min_relevance_input, "Minimum cosine similarity for a chunk to be kept. Higher = stricter relevance filtering.")

        self.field_input = QLineEdit()
        self.field_input.setToolTip("Note field where feedback will be saved. Choose which note field will store AI feedback (e.g., AI_Feedback, Extra, Feedback).")
        _add_labeled_control("Feedback Field Name:", self.field_input, "Note field where feedback will be saved. Choose which note field will store AI feedback (e.g., AI_Feedback, Extra, Feedback).")

        self.advanced_widget.setVisible(False)
        layout.addWidget(self.advanced_widget)

        def toggle_advanced():
            vis = self.advanced_widget.isVisible()
            self.advanced_widget.setVisible(not vis)
            self.advanced_btn.setText("▼ Advanced" if not vis else "▶ Advanced")

        self.advanced_btn.clicked.connect(toggle_advanced)

        # Preset grading profiles
        profile_row = QHBoxLayout()
        profile_label = QLabel("Grading profile:")
        profile_label.setStyleSheet("color: white;")
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(["Balanced (default)", "Strict", "Soft"])
        self.profile_combo.setStyleSheet("""
            QComboBox {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                padding: 4px;
                font-size: 10pt;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid white;
            }
        """)
        self.profile_combo.setToolTip(
            "Grading profiles automatically adjust LLM parameters (temperature, RAG settings, etc.) to optimize grading behavior."
        )
        # Connect profile combo to auto-apply when changed
        self.profile_combo.currentIndexChanged.connect(lambda _: self._apply_profile())
        profile_row.addWidget(profile_label)
        profile_row.addWidget(self.profile_combo, 1)
        layout.addLayout(profile_row)
        self.profile_hint = QLabel("")
        self.profile_hint.setStyleSheet("color: #aaa; font-size: 10px;")
        self.profile_hint.setWordWrap(True)
        self.profile_hint.setVisible(False)
        layout.addWidget(self.profile_hint)

        self.model_combo.currentIndexChanged.connect(lambda _: self._update_hint())

    def _apply_initial_config(self, config):
        self.url_input.setText(config.get("llm_url", "").strip())
        self.key_input.setText(config.get("api_key", "").strip())
        self.field_input.setText(config.get("save_to_field", "AI_Feedback").strip())
        preferred_model = config.get("llm_model", "").strip()
        self._populate_combo(self.available_llms, preferred_model)
        self._update_hint(apply_endpoint=False)
        if not self._current_model_data() and preferred_model:
            self.model_combo.setCurrentIndex(self.model_combo.count() - 1)
            self.custom_model_input.setVisible(True)
            self.custom_model_input.setText(preferred_model)
        # Advanced defaults
        self.temp_input.setValue(float(self.initial_config.get("llm_temperature", 0.0)))
        self.max_tokens_input.setValue(int(self.initial_config.get("llm_max_tokens", 1500)))
        self.rag_top_k_input.setValue(int(self.initial_config.get("rag_top_k", 5)))
        self.rag_max_chars_input.setValue(int(self.initial_config.get("rag_max_chars", 15000)))
        self.rag_min_relevance_input.setValue(float(self.initial_config.get("rag_min_relevance", 0.25)))
        # M3: Multimodal advanced settings only (core toggles moved to Features Tab)
        self.caption_api_url_input.setText(self.initial_config.get("caption_api_url", ""))
        self.caption_api_key_input.setText(self.initial_config.get("caption_api_key", ""))
        self.tesseract_path_input.setText(self.initial_config.get("tesseract_path", ""))
        self.mask_tag_input.setText(self.initial_config.get("force_mask_tag", "image_mask"))
        # Profile selection
        prof = (self.initial_config.get("grading_profile") or "balanced").lower()
        if "strict" in prof:
            self.profile_combo.setCurrentText("Strict")
            self.profile_hint.setText(
                "Strict: Reduces temperature to zero for deterministic responses, decreases RAG context size and top_k chunks, "
                "and raises minimum relevance threshold for material filtering. "
                "This profile provides precise, consistent grading with minimal variability. "
                "Best for high-stakes assessments where accuracy and reproducibility are critical. "
                "Expect stricter scoring with less tolerance for partial answers or alternative phrasings."
            )
            self.profile_hint.setVisible(True)
        elif "soft" in prof:
            self.profile_combo.setCurrentText("Soft")
            self.profile_hint.setText(
                "Soft: Increases temperature slightly for more varied responses, expands RAG context size and top_k chunks, "
                "and lowers minimum relevance threshold to include more material context. "
                "This profile provides more forgiving grading with greater flexibility in interpretation. "
                "Best for learning-focused assessments where understanding concepts is prioritized over exact wording. "
                "Expect more generous scoring with better recognition of semantically equivalent answers."
            )
            self.profile_hint.setVisible(True)
        else:
            self.profile_combo.setCurrentText("Balanced (default)")
            self.profile_hint.setText(
                "Balanced: Uses deterministic temperature, moderate RAG context size and top_k chunks, "
                "and standard minimum relevance threshold for material filtering. "
                "This profile provides consistent, reliable grading that balances precision with flexibility. "
                "Best for general use where you want predictable results without being overly strict or lenient. "
                "Expect fair scoring that recognizes correct answers while maintaining reasonable standards."
            )
            self.profile_hint.setVisible(True)

    def _populate_combo(self, options, preferred_model=None):
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for opt in options:
            self.model_combo.addItem(self._option_label(opt), opt)
        self.model_combo.addItem("Custom / Manual entry…", {"id": self.CUSTOM_OPTION_ID, "custom": True})
        self.model_combo.blockSignals(False)
        if preferred_model:
            if not self._select_model(preferred_model):
                self.model_combo.setCurrentIndex(self.model_combo.count() - 1)
                self.custom_model_input.setVisible(True)
                self.custom_model_input.setText(preferred_model)
        else:
            self.model_combo.setCurrentIndex(0 if self.model_combo.count() > 0 else -1)

    def _option_label(self, option: dict) -> str:
        origin = "local" if option["source"] == "local" else "cloud"
        api_hint = " • API key" if option.get("requires_api_key") else ""
        return f"{option['service']} • {option['display_model']} ({origin}{api_hint})"

    def _select_model(self, api_model: str) -> bool:
        if not api_model:
            return False
        for idx in range(self.model_combo.count()):
            data = self.model_combo.itemData(idx)
            if data and not data.get("custom") and data.get("api_model") == api_model:
                self.model_combo.setCurrentIndex(idx)
                return True
        return False

    def _current_model_data(self):
        data = self.model_combo.currentData()
        if data and data.get("custom"):
            return None
        return data

    def resolve_model_value(self):
        data = self._current_model_data()
        if data:
            return data["api_model"], data
        return self.custom_model_input.text().strip(), None

    def _run_search(self):
        self.search_btn.setEnabled(False)
        original_text = self.search_btn.text()
        self.search_btn.setText("Searching…")
        QApplication.processEvents()
        try:
            new_options = discover_llms()
            if new_options:
                self.available_llms = new_options
                previous_value, _ = self.resolve_model_value()
                self._populate_combo(self.available_llms, previous_value)
                self._update_hint()
                showInfo(f"Found {len(new_options)} LLM option(s). List updated.")
            else:
                showWarning("No LLM services detected.\nEnsure Ollama/LM Studio is running or use Quick Presets/Manual mode.")
        except Exception as e:
            showWarning(f"Search failed: {e}")
        finally:
            self.search_btn.setEnabled(True)
            self.search_btn.setText(original_text)

    def _update_hint(self, apply_endpoint=True):
        data = self._current_model_data()
        if data:
            self.custom_model_input.setVisible(False)
            hint = f"{data['service']} via {data['endpoint']}"
            if data.get("requires_api_key"):
                hint += " • API key required"
            self.model_hint_label.setText(hint)
            if apply_endpoint and data.get("endpoint"):
                self.url_input.setText(data["endpoint"])
        else:
            self.custom_model_input.setVisible(True)
            self.model_hint_label.setText("Enter a custom Model ID to pair with the LLM Endpoint URL below.")

    def build_config_payload(self):
        model_value, model_data = self.resolve_model_value()
        if not model_value:
            return None, "Please choose or enter an LLM model before saving."
        payload = {
            "llm_url": self.url_input.text().strip(),
            "llm_model": model_value,
            "llm_display_name": model_data["display_model"] if model_data else model_value,
            "llm_service": model_data["service"] if model_data else "custom",
            "api_key": self.key_input.text().strip(),
            "save_to_field": self.field_input.text().strip() or "AI_Feedback",
            "llm_temperature": float(self.temp_input.value()),
            "llm_max_tokens": int(self.max_tokens_input.value()),
            "rag_top_k": int(self.rag_top_k_input.value()),
            "rag_max_chars": int(self.rag_max_chars_input.value()),
            "rag_min_relevance": float(self.rag_min_relevance_input.value()),
            "grading_profile": self.profile_combo.currentText().split()[0].lower(),
            # M3: Core multimodal toggles moved to Features Tab, only advanced settings remain here
            "caption_api_url": self.caption_api_url_input.text().strip(),
            "caption_api_key": self.caption_api_key_input.text().strip(),
            "tesseract_path": self.tesseract_path_input.text().strip(),
            "force_mask_tag": self.mask_tag_input.text().strip() or "image_mask",
        }
        if not payload["llm_url"]:
            return None, "Please enter an LLM endpoint URL."
        return payload, None

    def build_test_env(self):
        model_value, _ = self.resolve_model_value()
        if not model_value:
            return None, "Please select a model before testing the connection."
        env = {
            "LLM_URL": self.url_input.text().strip(),
            "LLM_MODEL": model_value
        }
        api_key = self.key_input.text().strip()
        if api_key:
            env["LLM_API_KEY"] = api_key
        return env, None

    def _apply_profile(self):
        profile = self.profile_combo.currentText()
        if "Strict" in profile:
            self.temp_input.setValue(0.0)
            self.max_tokens_input.setValue(1400)
            self.rag_top_k_input.setValue(3)
            self.rag_max_chars_input.setValue(12000)
            self.rag_min_relevance_input.setValue(0.35)
            self.profile_hint.setText(
                "Strict: Reduces temperature to zero for deterministic responses, decreases RAG context size and top_k chunks, "
                "and raises minimum relevance threshold for material filtering. "
                "This profile provides precise, consistent grading with minimal variability. "
                "Best for high-stakes assessments where accuracy and reproducibility are critical. "
                "Expect stricter scoring with less tolerance for partial answers or alternative phrasings."
            )
            self.profile_hint.setVisible(True)
        elif "Soft" in profile:
            self.temp_input.setValue(0.2)
            self.max_tokens_input.setValue(1700)
            self.rag_top_k_input.setValue(4)
            self.rag_max_chars_input.setValue(15000)
            self.rag_min_relevance_input.setValue(0.2)
            self.profile_hint.setText(
                "Soft: Increases temperature slightly for more varied responses, expands RAG context size and top_k chunks, "
                "and lowers minimum relevance threshold to include more material context. "
                "This profile provides more forgiving grading with greater flexibility in interpretation. "
                "Best for learning-focused assessments where understanding concepts is prioritized over exact wording. "
                "Expect more generous scoring with better recognition of semantically equivalent answers."
            )
            self.profile_hint.setVisible(True)
        else:  # Balanced default
            self.temp_input.setValue(0.0)
            self.max_tokens_input.setValue(1500)
            self.rag_top_k_input.setValue(3)
            self.rag_max_chars_input.setValue(15000)
            self.rag_min_relevance_input.setValue(0.25)
            self.profile_hint.setText(
                "Balanced: Uses deterministic temperature, moderate RAG context size and top_k chunks, "
                "and standard minimum relevance threshold for material filtering. "
                "This profile provides consistent, reliable grading that balances precision with flexibility. "
                "Best for general use where you want predictable results without being overly strict or lenient. "
                "Expect fair scoring that recognizes correct answers while maintaining reasonable standards."
            )
            self.profile_hint.setVisible(True)


def show_config_dialog():
    """Show configuration dialog"""
    config = load_config()
    dlg = QDialog(mw)
    dlg.setWindowTitle("AttendingAI Configuration")
    dlg.setMinimumWidth(520)
    
    layout = QVBoxLayout(dlg)
    form_widget = LLMConfigForm(config)
    layout.addWidget(form_widget)
    
    button_layout = QVBoxLayout()
    save_btn = QPushButton("Save Configuration")
    test_btn = QPushButton("Test Connection")
    close_btn = QPushButton("Close")
    
    def save_and_close():
        new_config, error = form_widget.build_config_payload()
        if error:
            showInfo(error)
            return
        if save_config(new_config):
            tooltip("Configuration saved!")
            dlg.accept()
        else:
            showInfo("Failed to save configuration")
    
    def test_connection():
        """
        Test LLM connection without polluting os.environ

        SECURITY: Temporarily saves config to file instead of using os.environ
        to avoid exposing API keys to all code in the process.
        """
        from .grader import call_llm

        env, error = form_widget.build_test_env()
        if error:
            showInfo(error)
            return

        # SECURITY FIX: Don't expose API keys in os.environ
        # Instead, temporarily save the config and let load_config() read it
        test_config, config_error = form_widget.build_config_payload()
        if config_error:
            showInfo(config_error)
            return

        # Save current config for restoration
        original_config = load_config()

        # Temporarily save test config
        save_config(test_config)

        try:
            test_messages = [
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "Respond with just the word 'success' and nothing else."}
            ]
            response = call_llm(test_messages)
            showInfo(f"Connection successful!\n\nResponse: {response[:100]}")
        except Exception as e:
            showInfo(f"Connection failed!\n\nError: {str(e)}")
        finally:
            # Restore original config
            save_config(original_config)
    
    save_btn.clicked.connect(save_and_close)
    test_btn.clicked.connect(test_connection)
    close_btn.clicked.connect(dlg.reject)
    
    button_layout.addWidget(save_btn)
    button_layout.addWidget(test_btn)
    button_layout.addWidget(close_btn)
    layout.addLayout(button_layout)
    
    dlg.exec()

def show_tone_selector():
    """Show tone selection dialog"""
    from .tones import load_tone_preference, save_tone_preference, get_tone_names, get_tone_descriptions
    
    dlg = QDialog(mw)
    dlg.setWindowTitle("AttendingAI - Select Feedback Tone")
    dlg.setMinimumWidth(400)
    
    layout = QVBoxLayout(dlg)
    
    # Instructions
    info_label = QLabel("Choose your preferred feedback tone. This affects how AttendingAI delivers its assessments.")
    info_label.setWordWrap(True)
    layout.addWidget(info_label)
    
    # Tone selector
    tone_names = get_tone_names()
    tone_descriptions = get_tone_descriptions()
    current_tone = load_tone_preference()
    
    layout.addWidget(QLabel("Feedback Tone:"))
    
    tone_combo = QComboBox()
    for tone_key, tone_name in tone_names.items():
        tone_combo.addItem(tone_name, tone_key)
        # Set current tone as selected
        if tone_key == current_tone:
            tone_combo.setCurrentText(tone_name)
    
    layout.addWidget(tone_combo)
    
    # Description label
    desc_label = QLabel()
    desc_label.setWordWrap(True)
    desc_label.setStyleSheet("color: #666; font-style: italic; padding-top: 8px;")
    
    def update_description():
        tone_key = tone_combo.currentData()
        desc = tone_descriptions.get(tone_key, "")
        desc_label.setText(desc)
    
    tone_combo.currentIndexChanged.connect(update_description)
    update_description()
    layout.addWidget(desc_label)
    
    # Button row
    btn_layout = QHBoxLayout()
    
    save_btn = QPushButton("Save")
    save_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 6px 16px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
    """)
    
    close_btn = QPushButton("Cancel")
    close_btn.setStyleSheet("""
        QPushButton {
            background-color: #ecf0f1;
            color: #333;
            border: 1px solid #bdc3c7;
            padding: 6px 16px;
        }
        QPushButton:hover {
            background-color: #d5dbdb;
        }
    """)
    
    def save_tone():
        tone_key = tone_combo.currentData()
        if save_tone_preference(tone_key):
            tooltip("Tone preference saved!")
            dlg.accept()
        else:
            showInfo("Failed to save tone preference")
    
    save_btn.clicked.connect(save_tone)
    close_btn.clicked.connect(dlg.reject)
    
    btn_layout.addStretch()
    btn_layout.addWidget(save_btn)
    btn_layout.addWidget(close_btn)
    layout.addLayout(btn_layout)
    
    layout.addStretch()
    dlg.exec()

def init_config_menu():
    """Add configuration menu items to Anki (called once at startup)"""
    from aqt.qt import QAction, qconnect
    
    config_action = QAction("AttendingAI Config...", mw)
    qconnect(config_action.triggered, show_config_dialog)
    mw.form.menuTools.addAction(config_action)
    
    tone_action = QAction("AttendingAI Tone...", mw)
    qconnect(tone_action.triggered, show_tone_selector)
    mw.form.menuTools.addAction(tone_action)
