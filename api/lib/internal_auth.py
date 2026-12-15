"""Authentification des appels internes FastAPI -> Django (en-tête X-Internal-Key)."""
from __future__ import annotations

import hmac
import os

# Valeur de développement, identique à .env.example. En production, définir
# FASTOBET_INTERNAL_KEY (orthographe historique du projet) dans l'environnement.
DEFAULT_INTERNAL_KEY = "fasobet-internal-2025"


def get_expected_internal_key() -> str:
    return (
        os.environ.get("FASTOBET_INTERNAL_KEY")
        or os.environ.get("FASOBET_INTERNAL_KEY")
        or DEFAULT_INTERNAL_KEY
    )


def validate_internal_key(provided: str | None) -> bool:
    """Compare en temps constant la clé reçue à la clé attendue."""
    if not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), get_expected_internal_key().encode("utf-8"))
