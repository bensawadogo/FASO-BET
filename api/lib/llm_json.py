"""Extraction robuste d'un objet JSON dans une réponse de LLM (texte autour, balises ```json)."""
from __future__ import annotations

import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _iter_json_objects(text: str):
    """Renvoie chaque bloc {...} équilibré du texte, en ignorant les accolades dans les chaînes."""
    depth = 0
    start = -1
    in_string = False
    escaped = False
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"' and depth > 0:
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start >= 0:
                yield text[start : i + 1]
                start = -1


def extract_json_object(text: str) -> dict:
    """Premier objet JSON valide trouvé dans `text`. Lève ValueError sinon."""
    if not text:
        raise ValueError("Aucun bloc JSON trouvé dans la réponse du LLM")

    candidates = [m.group(1) for m in _FENCE_RE.finditer(text)]
    candidates.extend(_iter_json_objects(text))

    for raw in candidates:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise ValueError("Aucun bloc JSON trouvé dans la réponse du LLM")


def parse_llm_json_payload(text: str, model: Type[T]) -> T:
    """Extrait le JSON de la réponse et le valide avec le modèle Pydantic donné."""
    return model.model_validate(extract_json_object(text))
