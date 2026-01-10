"""
Auto-detection of local LLM services (Ollama, LM Studio, etc.)
"""

import requests
from typing import List, Dict, Optional, Tuple, Any

# Common local LLM endpoints
DEFAULT_ENDPOINTS = {
    "ollama": {
        "base_url": "http://localhost:11434",
        "openai_url": "http://localhost:11434/v1/chat/completions",
        "native_url": "http://localhost:11434/api/chat",
        "list_models_url": "http://localhost:11434/api/tags",
        "name": "Ollama"
    },
    "lm_studio": {
        "base_url": "http://localhost:1234",
        "openai_url": "http://localhost:1234/v1/chat/completions",
        "list_models_url": "http://localhost:1234/v1/models",
        "name": "LM Studio"
    }
}

# Common cloud LLM endpoints (predefined, not auto-detected)
CLOUD_SERVICES = {
    "openai": {
        "name": "OpenAI",
        "endpoint": "https://api.openai.com/v1/chat/completions",
        "requires_api_key": True,
        "models": [
            {"display": "gpt-4o-mini", "api_name": "gpt-4o-mini"},
            {"display": "gpt-4o", "api_name": "gpt-4o"},
            {"display": "gpt-4.1-mini", "api_name": "gpt-4.1-mini"}
        ]
    },
    "openrouter": {
        "name": "OpenRouter",
        "endpoint": "https://openrouter.ai/api/v1/chat/completions",
        "requires_api_key": True,
        "models": [
            {"display": "deepseek/deepseek-r1:free", "api_name": "deepseek/deepseek-r1:free"},
            {"display": "meta-llama/llama-3.1-8b-instruct", "api_name": "meta-llama/llama-3.1-8b-instruct"}
        ]
    }
}


def _build_option(
    *,
    service: str,
    display_model: str,
    api_model: str,
    endpoint: str,
    source: str,
    requires_api_key: bool = False,
    metadata: Optional[Dict[str, str]] = None
) -> Dict[str, Any]:
    """Helper to standardize option payloads"""
    metadata = metadata or {}
    option_id = f"{service}:{api_model}:{endpoint}"
    return {
        "id": option_id,
        "service": service,
        "display_model": display_model,
        "api_model": api_model,
        "endpoint": endpoint,
        "source": source,
        "requires_api_key": requires_api_key,
        "metadata": metadata,
    }


def detect_ollama_models() -> List[Dict[str, str]]:
    """Detect available Ollama models"""
    models = []
    try:
        response = requests.get(DEFAULT_ENDPOINTS["ollama"]["list_models_url"], timeout=3)
        if response.status_code == 200:
            data = response.json()
            if "models" in data:
                for model in data["models"]:
                    model_name = model.get("name", "")
                    # Keep full model name with tag (e.g., "llama3.2:3b") for API calls
                    # Ollama needs the full name including the tag
                    api_name = model_name  # Use full name, don't remove tag
                    models.append({
                        "name": model_name,
                        "api_name": api_name,
                        "size": model.get("size", 0),
                        "modified": model.get("modified_at", "")
                    })
    except Exception:
        pass
    return models


def detect_lm_studio_models() -> List[Dict[str, str]]:
    """Detect available LM Studio models"""
    models = []
    try:
        response = requests.get(DEFAULT_ENDPOINTS["lm_studio"]["list_models_url"], timeout=3)
        if response.status_code == 200:
            data = response.json()
            if "data" in data:
                for model in data["data"]:
                    model_id = model.get("id", "")
                    models.append({
                        "name": model_id,
                        "api_name": model_id,
                        "size": model.get("object", "")
                    })
    except Exception:
        pass
    return models


def test_model_endpoint(url: str, model: str, use_openai_format: bool = True) -> Tuple[bool, Optional[str]]:
    """Test if an endpoint works with a given model"""
    try:
        if use_openai_format:
            payload = {
                "model": model,
                "messages": [
                    {"role": "user", "content": "test"}
                ],
                "max_tokens": 5
            }
        else:
            # Ollama native format
            payload = {
                "model": model,
                "messages": [
                    {"role": "user", "content": "test"}
                ],
                "stream": False,
                "options": {"num_predict": 5}
            }
        
        response = requests.post(url, json=payload, timeout=5)
        if response.status_code == 200:
            return True, None
        else:
            return False, f"{response.status_code}: {response.text[:100]}"
    except requests.exceptions.ConnectionError:
        return False, "Connection refused (service not running?)"
    except Exception as e:
        return False, str(e)


def discover_llms(include_cloud: bool = True) -> List[Dict[str, Any]]:
    """
    Discover available LLMs (local + optional cloud presets)

    Returns:
        List of options with metadata (see _build_option)
    """
    options: List[Dict[str, any]] = []

    # Local: Ollama
    try:
        ollama_models = detect_ollama_models()
        if ollama_models:
            for model_info in ollama_models:
                endpoint = DEFAULT_ENDPOINTS["ollama"]["openai_url"]
                # Use full model name (with tag) as both display and api_model
                display = model_info["name"] or model_info["api_name"]
                full_model_name = model_info["name"] or model_info["api_name"]
                option = _build_option(
                    service="Ollama",
                    display_model=display,
                    api_model=full_model_name,  # Use full name with tag (e.g., "llama3.2:3b")
                    endpoint=endpoint,
                    source="local",
                    requires_api_key=False,
                    metadata={
                        "size": str(model_info.get("size", "")),
                        "modified": model_info.get("modified", "")
                    }
                )
                options.append(option)
    except Exception as e:
        print(f"[AutoDetect] Error detecting Ollama: {e}")

    # Local: LM Studio
    try:
        lm_models = detect_lm_studio_models()
        if lm_models:
            for model_info in lm_models:
                endpoint = DEFAULT_ENDPOINTS["lm_studio"]["openai_url"]
                display = model_info["name"] or model_info["api_name"]
                option = _build_option(
                    service="LM Studio",
                    display_model=display,
                    api_model=model_info["api_name"] or display,
                    endpoint=endpoint,
                    source="local",
                    requires_api_key=False
                )
                options.append(option)
    except Exception as e:
        print(f"[AutoDetect] Error detecting LM Studio: {e}")

    # Cloud presets
    if include_cloud:
        for service_key, config in CLOUD_SERVICES.items():
            service_name = config["name"]
            for model in config.get("models", []):
                option = _build_option(
                    service=service_name,
                    display_model=model["display"],
                    api_model=model["api_name"],
                    endpoint=config["endpoint"],
                    source="cloud",
                    requires_api_key=config.get("requires_api_key", False)
                )
                options.append(option)

    # Sort local first, alphabetically inside each
    options.sort(key=lambda opt: (0 if opt["source"] == "local" else 1, opt["service"], opt["display_model"]))
    return options


def auto_detect_local_llm() -> Optional[Dict[str, Any]]:
    """
    Auto-detect local LLM service and return best configuration
    """
    local_options = [opt for opt in discover_llms(include_cloud=False)]
    return local_options[0] if local_options else None


def get_all_available_services() -> Dict[str, any]:
    """Get all available services and their models (without testing)"""
    services = {}
    
    try:
        ollama_models = detect_ollama_models()
        if ollama_models:
            services["Ollama"] = {
                "base_url": DEFAULT_ENDPOINTS["ollama"]["base_url"],
                "openai_url": DEFAULT_ENDPOINTS["ollama"]["openai_url"],
                "models": ollama_models
            }
    except:
        pass
    
    try:
        lm_models = detect_lm_studio_models()
        if lm_models:
            services["LM Studio"] = {
                "base_url": DEFAULT_ENDPOINTS["lm_studio"]["base_url"],
                "openai_url": DEFAULT_ENDPOINTS["lm_studio"]["openai_url"],
                "models": lm_models
            }
    except:
        pass
    
    return services
