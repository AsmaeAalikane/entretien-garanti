"""Contrôle de conformité anti-hallucination sur les documents générés (rôle E6, Section 4).

Vérifie de manière 100 % déterministe (sans appel LLM) qu'une lettre de motivation
ou une adaptation de CV générée par l'IA ne contient aucune invention :
- traçabilité exacte des chemins ``source`` dans le profil candidat ;
- correspondance des faits/mots-clés cités avec le contenu réel du profil ;
- détection de compétences de l'offre absentes du profil mais affirmées dans le document ;
- détection de chiffres/pourcentages absents à la fois du profil et de l'offre ;
- détection de placeholders non résolus (``{{...}}``, ``[NOM]``, etc.) ;
- contrôle strict de ``competences_reordonnees`` (aucun ajout ni suppression).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, Field

from app.services.controles_profil import normaliser
from app.services.matching import cle_competence

_SEGMENT_RE = re.compile(r"^([a-zA-Z0-9_]+)(?:\[(\d+)\])?$")
_PLACEHOLDER_RE = re.compile(r"\{\{[^}]+\}\}|\[(?:NOM|PRENOM|EMAIL|TELEPHONE|VILLE|ENTREPRISE)\]")
_NOMBRE_RE = re.compile(r"\b\d+(?:[.,]\d+)?%?\b")
_NEGATION_PREFIXE_RE = re.compile(
    r"(?:bien que|sans|pas encore|a renforcer|en cours d'apprentissage|notions|decouvrir)\s+$"
)


class AnomalieConformite(BaseModel):
    """Anomalie détectée lors du contrôle anti-hallucination."""

    code: str = Field(..., description="Code normalisé de l'anomalie")
    gravite: str = Field(..., description="'BLOQUANT' | 'AVERTISSEMENT'")
    champ: str = Field(..., description="Champ ou section concernée")
    message: str = Field(..., description="Explication lisible de l'écart détecté")


class RapportConformite(BaseModel):
    """Résultat complet du contrôle de conformité d'un document."""

    conforme: bool = Field(..., description="True si aucune anomalie bloquante n'a été détectée")
    score_conformite: int = Field(..., ge=0, le=100, description="Score de fiabilité sur 100")
    anomalies: list[AnomalieConformite] = Field(default_factory=list)
    avertissements: list[str] = Field(default_factory=list)


def _to_dict(obj: Any) -> dict[str, Any]:
    """Convertit un modèle Pydantic, un dict ou un objet ORM en dictionnaire."""
    if obj is None:
        return {}
    if isinstance(obj, BaseModel):
        return obj.model_dump()
    if isinstance(obj, Mapping):
        return dict(obj)
    return {
        cle: getattr(obj, cle)
        for cle in dir(obj)
        if not cle.startswith("_") and not callable(getattr(obj, cle))
    }


def _extraire_profil_interne(profil: Any) -> dict[str, Any]:
    """Accepte un ProfilCV direct ou une enveloppe ParsedCVSchema/ORM contenant ``profil``."""
    data = _to_dict(profil)
    if "profil" in data and isinstance(data["profil"], (Mapping, BaseModel)):
        return _to_dict(data["profil"])
    return data


def _resoudre_chemin(data: Any, chemin: str) -> tuple[bool, Any]:
    """Résout un chemin pointé avec indexation (ex: ``experiences[0].missions[1]``)."""
    if not chemin or not isinstance(chemin, str):
        return False, None

    courant = data
    for segment in chemin.strip().split("."):
        match = _SEGMENT_RE.match(segment)
        if not match:
            return False, None
        cle, index_str = match.group(1), match.group(2)

        if not isinstance(courant, Mapping) or cle not in courant:
            return False, None
        courant = courant[cle]

        if index_str is not None:
            idx = int(index_str)
            if not isinstance(courant, list) or idx < 0 or idx >= len(courant):
                return False, None
            courant = courant[idx]

    return True, courant


def _aplatir_texte(valeur: Any) -> str:
    """Concatène récursivement toutes les valeurs scalaires d'une structure."""
    if valeur is None:
        return ""
    if isinstance(valeur, (str, int, float, bool)):
        return str(valeur)
    if isinstance(valeur, list):
        return " ".join(_aplatir_texte(v) for v in valeur)
    if isinstance(valeur, Mapping):
        return " ".join(_aplatir_texte(v) for v in valeur.values())
    return str(valeur)


def _extraire_competences_profil(profil_dict: dict[str, Any]) -> list[str]:
    """Récupère toutes les compétences présentes dans le profil."""
    noms: list[str] = []
    comp = profil_dict.get("competences") or {}
    if isinstance(comp, Mapping):
        for cle in ("techniques", "outils", "transversales", "techniques_hard_skills", "outils_plateformes"):
            val = comp.get(cle)
            if isinstance(val, list):
                noms.extend(x for x in val if isinstance(x, str))

    for exp in profil_dict.get("experiences") or []:
        if isinstance(exp, Mapping):
            for cle in ("technologies", "technologies_utilisees"):
                val = exp.get(cle)
                if isinstance(val, list):
                    noms.extend(x for x in val if isinstance(x, str))

    for proj in profil_dict.get("projets") or []:
        if isinstance(proj, Mapping):
            val = proj.get("technologies")
            if isinstance(val, list):
                noms.extend(x for x in val if isinstance(x, str))

    return noms


def _extraire_competences_offre(offre_dict: dict[str, Any]) -> list[str]:
    """Récupère les compétences mentionnées dans l'offre (NormalizedOffer ou ORM Offre)."""
    noms: list[str] = []
    for cle in ("competences_exigees", "competences_demandees", "competences_souhaitees"):
        val = offre_dict.get(cle)
        if isinstance(val, list):
            noms.extend(x for x in val if isinstance(x, str))
        elif isinstance(val, Mapping):
            for sous_liste in val.values():
                if isinstance(sous_liste, list):
                    noms.extend(x for x in sous_liste if isinstance(x, str))
    return noms


def _verifier_sources_declarees(
    entrees: list[Any],
    profil_dict: dict[str, Any],
    cle_texte: str,
    champ_liste: str,
    anomalies: list[AnomalieConformite],
) -> None:
    """Vérifie que chaque fait ou mot-clé cité renvoie à une source valide du profil."""
    if not entrees:
        anomalies.append(AnomalieConformite(
            code="SOURCES_MANQUANTES",
            gravite="BLOQUANT",
            champ=champ_liste,
            message=f"Aucune source n'est déclarée dans '{champ_liste}'.",
        ))
        return

    for idx, item in enumerate(entrees):
        if not isinstance(item, Mapping):
            anomalies.append(AnomalieConformite(
                code="FORMAT_SOURCE_INVALIDE",
                gravite="BLOQUANT",
                champ=f"{champ_liste}[{idx}]",
                message="Chaque entrée doit être un objet contenant le fait et sa source.",
            ))
            continue

        source = item.get("source")
        valeur_citee = item.get(cle_texte)
        existe, valeur_reelle = _resoudre_chemin(profil_dict, source or "")
        if not existe or valeur_reelle is None:
            anomalies.append(AnomalieConformite(
                code="SOURCE_INTROUVABLE",
                gravite="BLOQUANT",
                champ=f"{champ_liste}[{idx}].source",
                message=f"La source '{source}' n'existe pas dans le profil du candidat.",
            ))
            continue

        texte_source_norm = normaliser(_aplatir_texte(valeur_reelle))
        texte_cite_norm = normaliser(str(valeur_citee or "")).strip()
        mots_cites = [m for m in texte_cite_norm.split() if len(m) >= 3]
        if texte_cite_norm and mots_cites:
            presents = sum(1 for m in mots_cites if f" {m} " in texte_source_norm)
            if presents == 0:
                anomalies.append(AnomalieConformite(
                    code="FAIT_NON_CORRESPONDANT",
                    gravite="BLOQUANT",
                    champ=f"{champ_liste}[{idx}]",
                    message=f"Le contenu cité ('{valeur_citee}') ne correspond pas au champ '{source}'.",
                ))


def _verifier_placeholders(texte: str, champ: str, anomalies: list[AnomalieConformite]) -> None:
    """Détecte les placeholders non substitués dans le texte généré."""
    for match in _PLACEHOLDER_RE.finditer(texte):
        anomalies.append(AnomalieConformite(
            code="PLACEHOLDER_NON_RESOLU",
            gravite="BLOQUANT",
            champ=champ,
            message=f"Placeholder non résolu détecté : '{match.group(0)}'.",
        ))


def _verifier_nombres(
    texte: str,
    texte_profil_et_offre: str,
    anomalies: list[AnomalieConformite],
) -> None:
    """Signale les nombres présents dans la lettre qui n'apparaissent ni dans le profil ni dans l'offre."""
    nombres_autorises = set(_NOMBRE_RE.findall(texte_profil_et_offre))
    for nombre in _NOMBRE_RE.findall(texte):
        if nombre.rstrip("%") in {n.rstrip("%") for n in nombres_autorises}:
            continue
        anomalies.append(AnomalieConformite(
            code="CHIFFRE_NON_SOURCE",
            gravite="AVERTISSEMENT",
            champ="corps",
            message=f"Le chiffre '{nombre}' n'apparaît ni dans le profil ni dans l'offre.",
        ))


def _calculer_score(anomalies: list[AnomalieConformite]) -> int:
    """Calcule un score de conformité sur 100 selon la gravité des anomalies."""
    penalite = sum(30 if a.gravite == "BLOQUANT" else 10 for a in anomalies)
    return max(0, 100 - penalite)


def verifier_lettre_motivation(
    lettre: dict[str, Any] | BaseModel,
    profil: Any,
    offre: Any = None,
) -> RapportConformite:
    """Contrôle la conformité anti-hallucination d'une lettre de motivation générée."""
    lettre_dict = _to_dict(lettre)
    profil_dict = _extraire_profil_interne(profil)
    offre_dict = _to_dict(offre)
    anomalies: list[AnomalieConformite] = []

    # 1. Vérification des faits sourcés
    faits = lettre_dict.get("faits_utilises") or []
    _verifier_sources_declarees(faits, profil_dict, "fait", "faits_utilises", anomalies)

    # 2. Assemblage du texte de la lettre
    corps = lettre_dict.get("corps") or []
    corps_str = "\n".join(str(p) for p in corps) if isinstance(corps, list) else str(corps)
    texte_complet = "\n".join([
        str(lettre_dict.get("objet") or ""),
        str(lettre_dict.get("salutation") or ""),
        corps_str,
        str(lettre_dict.get("formule_politesse") or ""),
    ])

    _verifier_placeholders(texte_complet, "lettre", anomalies)

    # 3. Détection de compétences de l'offre absentes du profil mais affirmées dans la lettre
    comp_profil_cles = {cle_competence(c) for c in _extraire_competences_profil(profil_dict)}
    texte_profil_norm = normaliser(_aplatir_texte(profil_dict))
    texte_lettre_norm = normaliser(texte_complet)

    for comp_offre in _extraire_competences_offre(offre_dict):
        cle = cle_competence(comp_offre)
        comp_norm = normaliser(comp_offre).strip()
        if not cle or not comp_norm:
            continue
        est_dans_profil = (cle in comp_profil_cles) or (f" {comp_norm} " in texte_profil_norm)
        if est_dans_profil:
            continue

        motif = re.compile(rf"\b{re.escape(comp_norm)}\b")
        for match in motif.finditer(texte_lettre_norm):
            prefixe = texte_lettre_norm[max(0, match.start() - 40):match.start()]
            if _NEGATION_PREFIXE_RE.search(prefixe):
                continue
            anomalies.append(AnomalieConformite(
                code="COMPETENCE_NON_PRESENTE_DANS_PROFIL",
                gravite="BLOQUANT",
                champ="corps",
                message=f"La compétence '{comp_offre}' est absente du profil mais mentionnée dans la lettre.",
            ))
            break

    # 4. Vérification des chiffres/pourcentages
    corpus_reference = f"{_aplatir_texte(profil_dict)} {json.dumps(offre_dict, ensure_ascii=False, default=str)}"
    _verifier_nombres(texte_complet, corpus_reference, anomalies)

    avertissements = [a.message for a in anomalies if a.gravite == "AVERTISSEMENT"]
    est_conforme = not any(a.gravite == "BLOQUANT" for a in anomalies)
    return RapportConformite(
        conforme=est_conforme,
        score_conformite=_calculer_score(anomalies),
        anomalies=anomalies,
        avertissements=avertissements,
    )


def verifier_adaptation_cv(
    adaptation: dict[str, Any] | BaseModel,
    profil: Any,
) -> RapportConformite:
    """Contrôle la conformité anti-hallucination d'une adaptation de CV (mots-clés réordonnés)."""
    adapt_dict = _to_dict(adaptation)
    profil_dict = _extraire_profil_interne(profil)
    anomalies: list[AnomalieConformite] = []

    # 1. Vérification des sources des mots-clés mis en avant
    mots_cles = adapt_dict.get("mots_cles_mis_en_avant") or []
    _verifier_sources_declarees(
        mots_cles, profil_dict, "mot_cle", "mots_cles_mis_en_avant", anomalies
    )

    # 2. Vérification stricte : competences_reordonnees ne doit rien ajouter ni inventer
    comp_profil = _extraire_competences_profil(profil_dict)
    cles_profil = {cle_competence(c) for c in comp_profil if cle_competence(c)}

    reordonnees = adapt_dict.get("competences_reordonnees") or []
    cles_reordonnees = {cle_competence(c) for c in reordonnees if isinstance(c, str) and cle_competence(c)}

    ajouts = cles_reordonnees - cles_profil
    if ajouts:
        anomalies.append(AnomalieConformite(
            code="COMPETENCE_INVENTEE",
            gravite="BLOQUANT",
            champ="competences_reordonnees",
            message=f"Compétence(s) ajoutée(s) absente(s) du profil original : {', '.join(sorted(ajouts))}.",
        ))

    avertissements = [a.message for a in anomalies if a.gravite == "AVERTISSEMENT"]
    est_conforme = not any(a.gravite == "BLOQUANT" for a in anomalies)
    return RapportConformite(
        conforme=est_conforme,
        score_conformite=_calculer_score(anomalies),
        anomalies=anomalies,
        avertissements=avertissements,
    )
