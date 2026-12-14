"""The backend's texts in 13 languages, from the dashboard's dictionaries (frontend/src/i18n/<lang>.json).
Moved out of klippeye_backend.py (1.196.3); LANG_COOKIE and _lang() stay there (they need Flask's request)."""
import json
import os

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANGUAGES = ("en", "it", "es", "de", "fr", "pt", "pl", "zh", "ru", "uk", "nl", "cs", "ja", "tr")
LANGUAGE_NAMES = {"en": "English", "it": "Italian", "es": "Spanish", "de": "German", "fr": "French", "pt": "Portuguese", "pl": "Polish", "zh": "Simplified Chinese", "ru": "Russian", "uk": "Ukrainian", "nl": "Dutch", "cs": "Czech", "ja": "Japanese", "tr": "Turkish"}


# Texts for people come in English and are translated with the dashboard's own dictionaries
# (frontend/src/i18n/<lang>.json): one translation for both. frontend/tools/i18n.py check requires every bt() text.
I18N_DIR = os.path.join(REPO_DIR, "frontend", "src", "i18n")
_I18N = {}


def _dictionary(lang):
    if lang not in _I18N:
        try:
            with open(os.path.join(I18N_DIR, lang + ".json"), encoding="utf-8") as handle:
                _I18N[lang] = json.load(handle)
        except (OSError, ValueError):
            _I18N[lang] = {}
    return _I18N[lang]


def btn(text):
    """Marks an English text for the dictionaries without translating it now (bt() translates it later)."""
    return text


def bt(text, lang="en", **values):
    """`text` (English) in `lang`, with {placeholders} filled in."""
    translated = _dictionary(lang).get(text, text) if lang != "en" else text
    for name, value in values.items():
        translated = translated.replace("{" + name + "}", str(value))
    return translated
