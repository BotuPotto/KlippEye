"""
The AI services KlippEye can use (roadmap phase 6a, part 3, release 1.27.0).

Every service here speaks the OpenAI "chat completions" protocol (POST <base>/chat/completions, GET <base>/models), so one
way of calling covers them all; what differs is written in PROVIDERS (address, where to get a key, the models used when
none is chosen, a few quirks). "custom" is any other OpenAI-compatible server (a model on the home network, LM Studio,
Ollama...), with its own address and an optional key. 1.207.0: Google's Gemini Decision models do not chat: they answer
questions about a picture with probabilities (decide, decision_look), and only the monitor can use them.

Two uses, each with its own service and model:
    logs     the analysis of the system logs (text only);
    monitor  the AI print monitor (it must see pictures).

ai.json (data folder, mode 600: it holds passwords), version 2:
    {"version": 2, "keys": {"groq": "gsk_...", "gemini": "AIza..."},
     "logs": {"provider": "groq", "model": ""}, "monitor": {"provider": "gemini", "model": "gemini-3.8-flash"},
     "custom_base": "http://192.168.1.20:11434/v1"}
An empty model is the service's default. 1.104: "monitor_backups" [{"provider", "model"}] (3 at most): the services the
monitor asks, in order, when the one before cannot answer (its limit used up, down, a key refused); "second_opinion"
(default true): the second look before a stop asks another of these services, when there is one, for an independent view.
"""
import re
import time

import requests

from ai_verdict import decision_failing

PROVIDERS = {
    "groq": {"name": "Groq", "base": "https://api.groq.com/openai/v1", "key_url": "https://console.groq.com/keys", "prefix": "gsk_",
             "free": True, "free_looks": 100,   # 1.207.0: pictures a day the free plan allows with the monitor's default model (December 2026)
             "logs": "openai/gpt-oss-20b", "monitor": "qwen/qwen3.8-27b", "room": 0},   # its free plan counts the room asked
    "gemini": {"name": "Google Gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "key_url": "https://aistudio.google.com/apikey",
               "prefix": "AIza", "free": True, "free_looks": 10000, "logs": "gemini-3.8-flash", "monitor": "gemini-decision-2", "json_mode": False},
    "openai": {"name": "OpenAI", "base": "https://api.openai.com/v1", "key_url": "https://platform.openai.com/api-keys", "prefix": "sk-",
               "free": False, "logs": "gpt-6-luna", "monitor": "gpt-6-luna",
               "limit": "max_completion_tokens", "temperature": False},   # 1.201.4: its models refuse max_tokens and a temperature
    "anthropic": {"name": "Anthropic (Claude)", "base": "https://api.anthropic.com/v1", "key_url": "https://platform.claude.com/settings/keys",
                  "prefix": "sk-ant-", "free": False, "logs": "claude-haiku-5-5", "monitor": "claude-haiku-5-5",
                  "json_mode": False, "temperature": False},   # its OpenAI layer refuses json_object and a temperature below 1
    "mistral": {"name": "Mistral", "base": "https://api.mistral.ai/v1", "key_url": "https://console.mistral.ai/api-keys", "prefix": "",
                "free": False, "logs": "mistral-small-latest", "monitor": "mistral-small-latest"},   # 1.207.0: its free plan has no API any more
    "openrouter": {"name": "OpenRouter", "base": "https://openrouter.ai/api/v1", "key_url": "https://openrouter.ai/keys", "prefix": "sk-or-",
                   "free": True, "free_looks": 50, "logs": "meta-llama/llama-3.3-70b-instruct", "monitor": "google/gemma-4-31b-it:free",
                   "headers": {"HTTP-Referer": "https://klippeye.local", "X-Title": "KlippEye"}},
    "meta": {"name": "Meta", "base": "https://api.meta.ai/v1", "key_url": "https://dev.meta.ai", "prefix": "LLM_",
             "free": False, "logs": "muse-ember-1.1", "monitor": "muse-ember-1.1"},
    "together": {"name": "Together AI", "base": "https://api.together.xyz/v1", "key_url": "https://api.together.ai/settings/api-keys", "prefix": "",
                 "free": False, "logs": "Qwen/Qwen3.5-9B", "monitor": "Qwen/Qwen3.5-9B"},
    "fireworks": {"name": "Fireworks AI", "base": "https://api.fireworks.ai/inference/v1", "key_url": "https://app.fireworks.ai/settings/users/api-keys", "prefix": "fw_",
                  "free": False, "logs": "accounts/fireworks/models/glm-5p3-flash", "monitor": "accounts/fireworks/models/glm-5p3-flash",
                  "room": 2000},   # without a stream it refuses more than 4096 tokens: the logs ask 2000 + this
    "custom": {"name": "Other (OpenAI-compatible)", "base": "", "key_url": "", "prefix": "", "free": True, "logs": "", "monitor": "", "key_optional": True, "room": 0,
               # 1.207.0: a model on a home computer: without a graphics card it takes up to a minute a picture, and minutes if it thinks first
               "timeout": 120, "extra": {"reasoning_effort": "none"}},
}
DECISION_MODEL, DECISIONS_URL = "gemini-decision-2", "https://generativelanguage.googleapis.com/v1beta/decisions"
ORDER = ["groq", "gemini", "openai", "anthropic", "mistral", "openrouter", "meta", "together", "fireworks", "custom"]
ALIASES = {"llama": "meta", "llama.com": "meta", "google": "gemini", "claude": "anthropic"}
USES = ("logs", "monitor")
MAX_BACKUPS = 3
KEY_RE = re.compile(r"^[A-Za-z0-9._~+/=:\-]{8,300}$")
MODEL_RE = re.compile(r"^[A-Za-z0-9._:/@+\-]{1,120}$")
BASE_RE = re.compile(r"^https?://[A-Za-z0-9.\-\[\]:]+(/[A-Za-z0-9._~\-/]*)?$")
MODELS_TTL_S = 600
MODELS_TIMEOUT_S = 12

# the models list also has models that cannot chat: speech, embeddings, image making, moderation...
NOT_CHAT = re.compile(r"(whisper|tts|embed|guard|moderation|dall-e|imagen|image-|-image|audio|transcribe|realtime|rerank|playai|orpheus|"
                      r"veo|lyria|aqa|davinci|babbage|computer-use|omni-moderation|search-preview|sora|distil-whisper|prompt-guard)", re.I)
# models known to see pictures when the service does not say it
SEES = re.compile(r"(vision|[-/]vl\b|-vl-|gpt-4o|gpt-4\.1|gpt-5|\bo3\b|\bo4|gemini|claude|llama-4|llama4|scout|maverick|pixtral|"
                  r"mistral-(small|medium|large)|magistral|qwen[\w.-]*vl|qwen3\.[5-9]|qwen3\.8|gemma-3|gemma3|gemma-?4|llava|grok-4|grok-2-vision|"
                  r"minicpm-v|moondream|internvl|phi-4-multimodal|gpt-6|muse-|glm-5p3-flash|glm-5\.3-flash|kimi-k3)", re.I)

_models_cache = {}  # (provider, base, key end) -> (time, list)


class AiError(Exception):
    """A setting that cannot be used (no key for the chosen service, a bad address): .code says which."""

    def __init__(self, code, text):
        Exception.__init__(self, text)
        self.code = code


def provider_id(name):
    name = str(name or "").strip().lower()
    name = ALIASES.get(name, name)
    return name if name in PROVIDERS else ("openai" if not name else name)


def normalize(raw):
    """ai.json as it is on disk -> the version 2 shape. Never fails."""
    raw = raw if isinstance(raw, dict) else {}
    keys = {}
    if isinstance(raw.get("keys"), dict):
        for pid, key in raw["keys"].items():
            pid = provider_id(pid)
            if pid in PROVIDERS and isinstance(key, str) and key:
                keys[pid] = key
    out = {"version": 2, "keys": keys, "custom_base": str(raw.get("custom_base") or "").strip().rstrip("/")}
    for use in USES:
        one = raw.get(use) if isinstance(raw.get(use), dict) else {}
        provider = provider_id(one.get("provider")) if one.get("provider") else ""
        model = str(one.get("model") or "")
        out[use] = {"provider": provider if provider in PROVIDERS else "", "model": model if MODEL_RE.match(model) else ""}
    # a use without a service takes the first one with a key
    first = next((pid for pid in ORDER if pid in keys), "")
    for use in USES:
        if not out[use]["provider"]:
            out[use]["provider"] = first
    out["monitor_backups"] = _backups(raw.get("monitor_backups"))
    out["second_opinion"] = raw.get("second_opinion") is not False
    return out


def _backups(value):
    """The backup services of the monitor, cleaned: known services, valid models, no repeats, 3 at most."""
    out, seen = [], set()
    for one in value if isinstance(value, list) else []:
        if not isinstance(one, dict):
            continue
        provider = provider_id(one.get("provider"))
        model = str(one.get("model") or "").strip()
        if provider not in PROVIDERS or (model and not MODEL_RE.match(model)) or (provider, model) in seen:
            continue
        seen.add((provider, model))
        out.append({"provider": provider, "model": model})
        if len(out) >= MAX_BACKUPS:
            break
    return out


def _target(cfg, provider, model, use):
    """-> the target of one service and model, or None when it cannot be used (no key, no address, no model)."""
    spec = PROVIDERS.get(provider)
    if not spec:
        return None
    key = cfg["keys"].get(provider, "")
    base = base_of(cfg, provider)
    model = model or spec[use]
    if (not key and not spec.get("key_optional")) or not base or not model:
        return None
    return {"provider": provider, "name": spec["name"], "base": base, "key": key, "model": model, "default_model": spec[use],
            "endpoint": base + "/chat/completions"}


def resolve_chain(cfg, use):
    """The services to ask, in order (1.104): the one chosen for the use, then the monitor's backups that can be used (a
    backup equal to one before it is left out). AiError when none can be used."""
    cfg = normalize(cfg)
    chain = []
    try:
        chain.append(resolve(cfg, use))
    except AiError as error:
        first_error = error
    else:
        first_error = None
    if use == "monitor":
        for one in cfg["monitor_backups"]:
            target = _target(cfg, one["provider"], one["model"], use)
            if target and not any(t["provider"] == target["provider"] and t["model"] == target["model"] for t in chain):
                chain.append(target)
    if not chain:
        raise first_error or AiError("no_key", "no AI key")
    return chain


def base_of(cfg, provider):
    return (cfg.get("custom_base") or "") if provider == "custom" else PROVIDERS[provider]["base"]


def resolve(cfg, use):
    """-> {provider, name, base, key, model, default_model} for one use. AiError when it cannot be used."""
    cfg = normalize(cfg)
    one = cfg[use]
    provider = one["provider"]
    if not provider:
        raise AiError("no_key", "no AI key")
    spec = PROVIDERS[provider]
    key = cfg["keys"].get(provider, "")
    if not key and not spec.get("key_optional"):
        raise AiError("no_key", "no key for %s" % spec["name"])
    base = base_of(cfg, provider)
    if not base:
        raise AiError("no_base", "no address for the OpenAI-compatible service")
    target = _target(cfg, provider, one["model"], use)
    if target is None:
        raise AiError("no_model", "choose a model for %s" % spec["name"])
    return target


def headers_for(provider, key):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if provider == "anthropic":
        headers["x-api-key"] = key
        headers["anthropic-version"] = "2023-06-01"
    headers.update(PROVIDERS[provider].get("headers") or {})
    return headers


def decides(target):
    """Whether the model of `target` answers with probabilities instead of words."""
    return target["provider"] == "gemini" and target["model"].startswith("gemini-decision")


def alarm_from(target):
    """From which probability (%) an answer of this service is a problem, when the person leaves the choice to KlippEye.
    1.207.0: measured on judged pictures (.claude/rules/ai-monitor.md); the same number does not mean the same for both."""
    return 90 if target and decides(target) else 70


def decide(target, picture, questions, timeout=40):
    """1.207.0: the questions about one picture (JPEG, base64) to a Gemini Decision model. -> the requests Response."""
    return requests.post(DECISIONS_URL, headers={"x-goog-api-key": target["key"]}, timeout=timeout, json={
        "model": target["model"], "questions": questions,
        "input": [{"type": "image", "data": picture, "mime_type": "image/jpeg", "resolution": "high"}]})


def decision_look(response, height=None):
    """The answer of decide() to ai_verdict.decision_questions(height) -> {"kind", "failing" (0-100), "seen": ""}, or None when it cannot be read."""
    try:
        answers = response.json()["answers"]
        kinds = (answers.get("kind") or {}).get("probabilities") or {"unclear": 1}
        failing = 100 * decision_failing(float(answers["failing"]["noul"]), kinds, height)
        return {"kind": max(kinds, key=kinds.get), "failing": failing, "seen": ""} if 0 <= failing <= 100 else None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def chat(target, messages, temperature=None, max_tokens=1000, json_mode=False, timeout=None):
    """One request to the service of `target` (from resolve). -> the requests Response. A service that refuses the JSON mode,
    the temperature or the name "max_tokens" (400) is asked once more in the plainest form. `max_tokens` is the room for the
    answer itself: a model that thinks first counts that in the same number, so it gets the service's "room" on top."""
    spec = PROVIDERS[target["provider"]]
    timeout = timeout or spec.get("timeout", 40)
    limit = spec.get("limit", "max_tokens")
    extras = dict(spec.get("extra", {}))   # what a service may refuse
    if temperature is not None and spec.get("temperature", True):
        extras["temperature"] = temperature
    if json_mode and spec.get("json_mode", True):
        extras["response_format"] = {"type": "json_object"}
    payload = dict(extras, **{"model": target["model"], "messages": messages, limit: max_tokens + spec.get("room", 3000)})
    headers = headers_for(target["provider"], target["key"])
    response = requests.post(target["endpoint"], headers=headers, json=payload, timeout=timeout)
    refused = (response.text or "").lower() if response.status_code == 400 else ""
    rename = "max_completion_tokens" in refused and "max_tokens" in payload
    if rename or (extras and any(word in refused for word in ("response_format", "json", "temperature", "reasoning"))):
        if rename:
            payload["max_completion_tokens"] = payload.pop("max_tokens")
        for name in extras:
            del payload[name]
        response = requests.post(target["endpoint"], headers=headers, json=payload, timeout=timeout)
    return response


def answer_text(response):
    data = response.json()
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return str(data)[:2000]
    if isinstance(content, list):   # some services answer with parts
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return content or ""


def sees_pictures(model_id, info=None):
    """True / False when the service says it, else True when the name is of a model known to see pictures, else None."""
    info = info if isinstance(info, dict) else {}
    arch = info.get("architecture") if isinstance(info.get("architecture"), dict) else {}
    modalities = arch.get("input_modalities") or info.get("input_modalities")
    if isinstance(modalities, list):
        return "image" in modalities
    caps = info.get("capabilities") if isinstance(info.get("capabilities"), dict) else {}
    if "vision" in caps:
        return bool(caps.get("vision"))
    return True if SEES.search(model_id) else None


def list_models(cfg, provider, now=None):
    """The models of a service, read from it with the saved key: [{id, vision}] (vision: True, False or None = not known),
    chat models only, sorted. Kept 10 minutes. AiError when there is no key; requests errors pass through."""
    cfg = normalize(cfg)
    provider = provider_id(provider)
    if provider not in PROVIDERS:
        raise AiError("unknown", "unknown service")
    key = cfg["keys"].get(provider, "")
    if not key and not PROVIDERS[provider].get("key_optional"):
        raise AiError("no_key", "no key for %s" % PROVIDERS[provider]["name"])
    base = base_of(cfg, provider)
    if not base:
        raise AiError("no_base", "no address for the OpenAI-compatible service")
    now = time.time() if now is None else now
    cache_key = (provider, base, key[-6:])
    cached = _models_cache.get(cache_key)
    if cached and now - cached[0] < MODELS_TTL_S:
        return cached[1]
    response = requests.get(base + "/models", headers=headers_for(provider, key), timeout=MODELS_TIMEOUT_S)
    if not response.ok:
        raise AiError("http_%d" % response.status_code, error_detail(response) or ("HTTP %d" % response.status_code))
    data = response.json()
    rows = data.get("data") if isinstance(data, dict) else data
    if not isinstance(rows, list) and isinstance(data, dict):
        rows = data.get("models")
    models = {}
    for row in rows or []:
        info = row if isinstance(row, dict) else {"id": str(row)}
        model_id = str(info.get("id") or info.get("name") or "")
        if model_id.startswith("models/"):
            model_id = model_id[len("models/"):]
        if not model_id or not MODEL_RE.match(model_id) or NOT_CHAT.search(model_id):
            continue
        if info.get("active") is False:
            continue
        models[model_id] = {"id": model_id, "vision": sees_pictures(model_id, info)}
    if provider == "gemini":   # 1.207.0: this list is of the models that chat; `monitor_only`: it cannot read the logs
        models[DECISION_MODEL] = {"id": DECISION_MODEL, "vision": True, "monitor_only": True}
    result = sorted(models.values(), key=lambda m: m["id"].lower())
    _models_cache[cache_key] = (now, result)
    return result


def error_detail(response):
    """The service's own words about an error, without account ids."""
    text = ""
    try:
        data = response.json()
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(error, list) and error:
            error = error[0]
        text = error.get("message", "") if isinstance(error, dict) else str(error or (data.get("message", "") if isinstance(data, dict) else ""))
    except ValueError:
        text = response.text or ""
    text = re.sub(r"\b(org|user|proj)_[A-Za-z0-9]+", r"\1_…", str(text))
    return re.sub(r"\s+", " ", text).strip()[:300]


def summary(cfg):
    """What the dashboard may see: the services (with whether a key is saved and its last 4 characters, never the key),
    the two uses with their default models."""
    cfg = normalize(cfg)
    services = []
    for pid in ORDER:
        spec = PROVIDERS[pid]
        key = cfg["keys"].get(pid, "")
        services.append({"id": pid, "name": spec["name"], "key_set": bool(key), "key_preview": ("…" + key[-4:]) if key else "",
                         "key_url": spec["key_url"], "free": spec["free"], "free_looks": spec.get("free_looks", 0), "key_optional": bool(spec.get("key_optional")),
                         "defaults": {"logs": spec["logs"], "monitor": spec["monitor"]}})
    uses = {}
    for use in USES:
        one = cfg[use]
        spec = PROVIDERS.get(one["provider"]) if one["provider"] else None
        usable = bool(one["provider"]) and (bool(cfg["keys"].get(one["provider"])) or bool(spec and spec.get("key_optional")))
        uses[use] = {"provider": one["provider"], "model": one["model"], "default_model": spec[use] if spec else "", "usable": usable}
    uses["monitor"]["alarm_from"] = alarm_from({"provider": cfg["monitor"]["provider"], "model": cfg["monitor"]["model"] or uses["monitor"]["default_model"]})
    backups = []
    for one in cfg["monitor_backups"]:
        spec = PROVIDERS[one["provider"]]
        backups.append({"provider": one["provider"], "model": one["model"], "default_model": spec["monitor"],
                        "usable": bool(cfg["keys"].get(one["provider"])) or bool(spec.get("key_optional"))})
    return {"version": 2, "services": services, "logs": uses["logs"], "monitor": uses["monitor"], "custom_base": cfg["custom_base"],
            "monitor_backups": backups, "second_opinion": cfg["second_opinion"], "max_backups": MAX_BACKUPS}


def apply(cfg, body):
    """A change from the dashboard -> (new cfg, None) or (None, error code). The body may carry:
        {"key": {"provider": "gemini", "api_key": "AIza..."}}      save a key (or {"provider", "delete": true})
        {"logs": {"provider": "groq", "model": ""}}                  the service and model of a use ("" = its default)
        {"monitor": {...}}, {"custom_base": "http://..."}
    """
    cfg = normalize(cfg)
    if isinstance(body.get("key"), dict):
        one = body["key"]
        provider = provider_id(one.get("provider"))
        if provider not in PROVIDERS:
            return None, "unknown"
        if one.get("delete") is True:
            cfg["keys"].pop(provider, None)
            for use in USES:   # a use left without its key goes to another service with a key, if there is one
                if cfg[use]["provider"] == provider and not PROVIDERS[provider].get("key_optional"):
                    others = [pid for pid in ORDER if pid in cfg["keys"]]
                    cfg[use] = {"provider": others[0] if others else "", "model": ""}
        else:
            key = str(one.get("api_key") or "").strip()
            if len(key) < 8 or not KEY_RE.match(key):
                return None, "key_short"
            cfg["keys"][provider] = key
            for use in USES:   # the first key saved is used for what has none
                if not cfg[use]["provider"] or (not cfg["keys"].get(cfg[use]["provider"]) and not PROVIDERS[cfg[use]["provider"]].get("key_optional")):
                    cfg[use] = {"provider": provider, "model": ""}
    if "custom_base" in body:
        base = str(body.get("custom_base") or "").strip().rstrip("/")
        if base and not BASE_RE.match(base):
            return None, "bad_base"
        cfg["custom_base"] = base
    if "monitor_backups" in body:
        if not isinstance(body["monitor_backups"], list) or len(body["monitor_backups"]) > MAX_BACKUPS:
            return None, "bad_backups"
        for one in body["monitor_backups"]:
            if not isinstance(one, dict) or provider_id(one.get("provider")) not in PROVIDERS:
                return None, "unknown"
            if str(one.get("model") or "").strip() and not MODEL_RE.match(str(one.get("model")).strip()):
                return None, "bad_model"
        cfg["monitor_backups"] = _backups(body["monitor_backups"])
    if "second_opinion" in body:
        cfg["second_opinion"] = bool(body["second_opinion"])
    for use in USES:
        if isinstance(body.get(use), dict):
            one = body[use]
            provider = provider_id(one.get("provider")) if one.get("provider") else cfg[use]["provider"]
            if provider and provider not in PROVIDERS:
                return None, "unknown"
            model = str(one.get("model") or "").strip()
            if model and not MODEL_RE.match(model):
                return None, "bad_model"
            if provider != cfg[use]["provider"] and "model" not in one:
                model = ""   # another service: its default, unless a model is given
            elif "model" not in one:
                model = cfg[use]["model"]
            cfg[use] = {"provider": provider, "model": model}
    return cfg, None
