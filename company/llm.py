"""
Language-model clients (Strategy pattern).

Every agent holds one LLMClient. The agent does not know or care which
provider is behind it: it just calls `client.complete(system, user)`.
Swapping Gemini for Groq (or the offline demo client) changes the
strategy, not the agent.
"""
from __future__ import annotations

import os
import time
from abc import ABC, abstractmethod

import requests


class LLMError(RuntimeError):
    """Raised when a provider call fails after all retries."""


class LLMClient(ABC):
    """Abstract base class: the common interface for every provider."""

    provider_name: str = "abstract"

    def __init__(self, model: str, temperature: float = 0.4):
        self.model = model
        self.temperature = temperature

    @abstractmethod
    def complete(self, system_prompt: str, user_message: str) -> str:
        """Send one system prompt + one user message, return plain text."""

    def describe(self) -> str:
        return f"{self.provider_name}:{self.model}"

    def prepare(self) -> None:
        """Check the model name before the run, so logs show the real model."""
        resolve = getattr(self, "_resolve_model", None)
        if resolve:
            resolve()

    # Shared retry helper (free tiers often answer 429 / 503).
    def _post_with_retry(self, url, *, headers=None, params=None, json=None,
                         retries: int = 4) -> dict:
        wait = 4
        last_error = ""
        for attempt in range(1, retries + 1):
            try:
                r = requests.post(url, headers=headers, params=params,
                                  json=json, timeout=90)
            except requests.RequestException as exc:
                last_error = str(exc)
            else:
                if r.status_code == 200:
                    return r.json()
                last_error = f"HTTP {r.status_code}: {r.text[:300]}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break  # not worth retrying (bad key, bad model name ...)
            if attempt < retries:
                time.sleep(wait)
                wait *= 2
        raise LLMError(f"{self.provider_name} call failed: {last_error}")


class GeminiClient(LLMClient):
    """Google Gemini via the public REST API (free tier works)."""

    provider_name = "gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, model: str, temperature: float = 0.4):
        super().__init__(model, temperature)
        # Encapsulation: the key is private and never printed or logged.
        self.__api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not self.__api_key:
            raise LLMError("GEMINI_API_KEY is missing from .env")
        self._resolved = False

    def _resolve_model(self) -> None:
        """If the configured model does not exist, pick an available Flash model."""
        if self._resolved:
            return
        self._resolved = True
        try:
            r = requests.get(f"{self.BASE}/models",
                             params={"key": self.__api_key}, timeout=30)
            names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
        except Exception:
            return
        if self.model in names or not names:
            return
        flash = [n for n in names if "flash" in n and "lite" not in n
                 and "preview" not in n and "exp" not in n
                 and "image" not in n and "tts" not in n and "audio" not in n]
        if flash:
            print(f"  [bilgi] '{self.model}' bulunamadı, '{flash[-1]}' kullanılıyor.")
            self.model = flash[-1]

    def complete(self, system_prompt: str, user_message: str) -> str:
        self._resolve_model()
        body = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_message}]}],
            "generationConfig": {"temperature": self.temperature,
                                 "maxOutputTokens": 4096},
        }
        data = self._post_with_retry(
            f"{self.BASE}/models/{self.model}:generateContent",
            params={"key": self.__api_key}, json=body)
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError):
            raise LLMError(f"Unexpected Gemini response: {str(data)[:300]}")
        return "".join(p.get("text", "") for p in parts
                       if not p.get("thought")).strip()


class GroqClient(LLMClient):
    """Groq (OpenAI-compatible chat API, free tier, very fast open models)."""

    provider_name = "groq"
    BASE = "https://api.groq.com/openai/v1"

    def __init__(self, model: str, temperature: float = 0.4):
        super().__init__(model, temperature)
        self.__api_key = os.getenv("GROQ_API_KEY", "").strip()
        if not self.__api_key:
            raise LLMError("GROQ_API_KEY is missing from .env")
        self._resolved = False

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.__api_key}",
                "Content-Type": "application/json"}

    def _resolve_model(self) -> None:
        """Groq retires models often: fall back to an active Llama / GPT-OSS model."""
        if self._resolved:
            return
        self._resolved = True
        try:
            r = requests.get(f"{self.BASE}/models", headers=self._headers(), timeout=30)
            names = [m["id"] for m in r.json().get("data", []) if m.get("active", True)]
        except Exception:
            return
        if self.model in names or not names:
            return
        for wanted in ("llama-3.3-70b", "gpt-oss-120b", "llama", "gpt-oss"):
            match = [n for n in names if wanted in n and "guard" not in n]
            if match:
                print(f"  [bilgi] '{self.model}' bulunamadı, '{match[0]}' kullanılıyor.")
                self.model = match[0]
                return

    def complete(self, system_prompt: str, user_message: str) -> str:
        self._resolve_model()
        body = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": 2048,
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_message}],
        }
        data = self._post_with_retry(f"{self.BASE}/chat/completions",
                                     headers=self._headers(), json=body)
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError):
            raise LLMError(f"Unexpected Groq response: {str(data)[:300]}")


class OfflineClient(LLMClient):
    """
    No-network demo client. It lets you test the whole pipeline without
    API keys. Its answers are canned and clearly marked: do NOT submit an
    offline log as your real run.
    """

    provider_name = "offline"

    def complete(self, system_prompt: str, user_message: str) -> str:
        first_line = system_prompt.strip().splitlines()[0].lstrip("# ").strip()
        if '"gorevler"' in user_message:  # the CEO is asked for a JSON plan
            return ('{"ozet": "[ÇEVRİMDIŞI DEMO] Sis nedeniyle pist kapanışı; '
                    'standart kriz planı uygulanıyor.", "gorevler": {}}')
        return (f"[ÇEVRİMDIŞI DEMO - gerçek model çağrılmadı]\n"
                f"Rol: {first_line}\n"
                f"Görev alındı ({len(user_message)} karakterlik bağlam). "
                f"Gerçek yanıt için .env dosyasına API anahtarlarını ekleyip "
                f"--offline olmadan çalıştırın.")


def build_client(provider: str, offline: bool = False) -> LLMClient:
    """Factory: builds the right client from .env settings."""
    if offline:
        return OfflineClient(model="demo")
    provider = provider.lower()
    if provider == "gemini":
        return GeminiClient(os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    if provider == "groq":
        return GroqClient(os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"))
    raise ValueError(f"Unknown provider: {provider}")
