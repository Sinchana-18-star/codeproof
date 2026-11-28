"""Optional AI similarity: CodeBERT embeddings for code that hashing can't match.

Needs requirements-ai.txt. Without it, or with CODEPROOF_AI=off, the rest of CodeProof
works normally and the report says the AI check did not run.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import threading

MODEL_NAME = "microsoft/codebert-base"
MAX_TOKENS = 512
BATCH_SIZE = 16

log = logging.getLogger(__name__)
_embedder = None
_failed = False
# The website handles requests in parallel. Without the lock, every check that
# arrives while the model is loading would load its own copy.
_load_lock = threading.Lock()


def _load(loader, name):
    """Uses the cached copy without asking Hugging Face first, so a slow or missing
    network can't stall a check. Downloads only when there is no cached copy."""
    try:
        return loader.from_pretrained(name, local_files_only=True)
    except OSError:
        return loader.from_pretrained(name)


class CodeBertEmbedder:
    def __init__(self) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._torch = torch
        self._tokenizer = _load(AutoTokenizer, MODEL_NAME)
        self._model = _load(AutoModel, MODEL_NAME)
        self._model.eval()
        self._run_lock = threading.Lock()

    def embed(self, sources: list[str]) -> list[list[float]]:
        with self._run_lock:
            return self._embed(sources)

    def _embed(self, sources: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(sources), BATCH_SIZE):
            batch = self._tokenizer(
                sources[start : start + BATCH_SIZE],
                padding=True, truncation=True, max_length=MAX_TOKENS, return_tensors="pt",
            )
            with self._torch.no_grad():
                hidden = self._model(**batch).last_hidden_state
            # Average the token vectors, ignoring padding.
            mask = batch["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(1) / mask.sum(1)
            normalized = self._torch.nn.functional.normalize(pooled, dim=1)
            vectors.extend(normalized.round(decimals=5).tolist())
        return vectors


def enabled() -> bool:
    if os.environ.get("CODEPROOF_AI", "auto").lower() == "off":
        return False
    return importlib.util.find_spec("transformers") is not None and importlib.util.find_spec("torch") is not None


def get_embedder():
    """The shared model, loaded once, or None if AI is unavailable."""
    global _embedder, _failed
    if _embedder is not None or _failed or not enabled():
        return _embedder
    with _load_lock:
        if _embedder is None and not _failed:
            try:
                _embedder = CodeBertEmbedder()
            except Exception:  # A missing model or failed download must not stop the check.
                log.exception("Could not load %s; AI similarity is off", MODEL_NAME)
                _failed = True
    return _embedder


def preload() -> None:
    """Starts loading the model in the background, so the first check isn't slow."""
    if enabled():
        threading.Thread(target=get_embedder, name="load-ai-model", daemon=True).start()


def add_embeddings(sections: list[dict]) -> bool:
    """Adds an embedding to each section. Returns whether the AI check ran."""
    embedder = get_embedder()
    if embedder is None or not sections:
        return False
    try:
        vectors = embedder.embed([section["source"] for section in sections])
    except Exception:
        log.exception("AI embedding failed; continuing without it")
        return False
    for section, vector in zip(sections, vectors):
        section["embedding"] = vector
    return True
