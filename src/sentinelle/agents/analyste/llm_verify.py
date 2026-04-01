"""LLM-based verification of extracted entities and CIDOC-CRM relations."""

import json
import logging
from typing import Optional

from sentinelle.core.llm import LocalLLM
from sentinelle.core.models import (
    CIDOCTriple, ENTITY_TO_CIDOC, EntityType, NamedEntity,
)

logger = logging.getLogger(__name__)


def verify_entities_with_llm(
    llm: LocalLLM, entities: list[NamedEntity], text: str
) -> list[NamedEntity]:
    """Use LLM to verify ALL entities in one batch call."""
    if not entities:
        return entities

    entity_list = "\n".join(
        f'  {i+1}. "{e.text}" -> {e.type.value}'
        for i, e in enumerate(entities)
    )

    messages = [
        {"role": "system", "content": "Tu es un expert en patrimoine culturel et archivistique."},
        {"role": "user", "content": f"""Voici des entites extraites automatiquement d'une description de lot d'encheres.
Certaines sont correctes, d'autres sont du bruit (mots communs, fragments).

Texte source (extrait): "{text[:500]}"

Entites detectees:
{entity_list}

Pour chaque entite, reponds UNIQUEMENT avec un JSON array. Chaque element:
{{"id": numero, "keep": true/false, "type": "PERSON|PLACE|ORG|ARTIFACT|EVENT|DATE", "confidence": 0.0-1.0}}

Supprime les faux positifs (mots communs, fragments de phrase, articles).
Corrige le type si necessaire (ex: un nom de ville classe comme PERSON -> PLACE)."""},
    ]

    response = llm.chat(messages, max_tokens=300)
    if not response:
        return entities

    try:
        start = response.find("[")
        end = response.rfind("]") + 1
        if start >= 0 and end > start:
            corrections = json.loads(response[start:end])
        else:
            return entities
    except (json.JSONDecodeError, ValueError):
        return entities

    verified: list[NamedEntity] = []
    correction_map = {c.get("id", 0): c for c in corrections if isinstance(c, dict)}

    for i, entity in enumerate(entities):
        c = correction_map.get(i + 1)
        if c is None:
            verified.append(entity)
            continue

        if not c.get("keep", True):
            continue

        new_type_str = c.get("type", entity.type.value)
        try:
            new_type = EntityType(new_type_str)
            entity.type = new_type
            entity.cidoc_class = ENTITY_TO_CIDOC.get(new_type.value, entity.cidoc_class)
        except ValueError:
            pass

        entity.verified_by_llm = True
        entity.confidence = c.get("confidence", 0.9)
        verified.append(entity)

    logger.info("LLM batch verified: %d/%d entities kept", len(verified), len(entities))
    return verified


def validate_relations_with_llm(
    llm: LocalLLM, triples: list[CIDOCTriple], text: str
) -> list[CIDOCTriple]:
    """Use LLM to validate/correct inferred CIDOC-CRM relations."""
    if not triples:
        return triples

    relation_list = "\n".join(
        f"{i+1}. {t.subject} --[{t.predicate}]--> {t.object}"
        for i, t in enumerate(triples)
    )

    messages = [
        {"role": "system", "content": "Tu es expert en ontologie CIDOC-CRM pour le patrimoine culturel."},
        {"role": "user", "content": f"""Voici des relations extraites d'une description de lot d'enchères. Valide chacune.

Texte: "{text[:500]}"

Relations à valider:
{relation_list}

Pour chaque relation, réponds en JSON array:
[{{"id": 1, "valid": true/false, "predicate": "P53_has_...", "reason": "..."}}]

Prédicats CIDOC-CRM valides:
- P74_has_current_or_former_residence (personne → lieu)
- P53_has_former_or_current_location (objet → lieu)
- P108i_was_produced_by (personne → objet créé)
- P4_has_time-span (entité → date/période)
- P7_took_place_at (événement → lieu)
- P11_had_participant (événement → personne)
- P51_has_former_or_current_owner (objet → personne/org)"""},
    ]

    response = llm.chat(messages, max_tokens=400)
    if not response:
        return triples

    try:
        start = response.find("[")
        end = response.rfind("]") + 1
        if start >= 0 and end > start:
            validations = json.loads(response[start:end])
        else:
            return triples
    except (json.JSONDecodeError, ValueError):
        return triples

    validation_map = {v.get("id", 0): v for v in validations if isinstance(v, dict)}
    validated: list[CIDOCTriple] = []

    for i, triple in enumerate(triples):
        v = validation_map.get(i + 1)
        if v is None:
            validated.append(triple)
            continue

        if not v.get("valid", True):
            continue

        new_predicate = v.get("predicate")
        if new_predicate and new_predicate != triple.predicate:
            triple.predicate = new_predicate

        validated.append(triple)

    logger.info("LLM relation validation: %d/%d relations kept", len(validated), len(triples))
    return validated
