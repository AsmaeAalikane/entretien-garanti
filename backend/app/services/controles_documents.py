"""Contrôles déterministes anti-hallucination pour les documents générés (E4 - Section 4).

Responsabilité E4 :
- prévention et validation interne des sorties LLM (`LettreMotivationGeneree`, `AdaptationCV`) ;
- résolution sûre des chemins `source` (sans `eval`, sans accès arbitraire aux attributs) ;
- conservation stricte des catégories, valeurs et cardinalités de `ProfilCV.competences` ;
- calcul conservateur des années d'expérience (fusion des chevauchements, pas d'hypothèse
  `en_cours` sans confirmation) ;
- détection d'inventions (compétences exigées/souhaitées manquantes ou hors offre,
  entreprises, certifications, années d'expérience, projets académiques présentés comme
  expériences pro, chiffres/pourcentages, diplômes, niveaux linguistiques par langue) ;
- corrections déterministes uniquement lorsqu'elles sont sûres et traçables ;
- rejet explicite (`ErreurHallucinationDocument`) si une hallucination persiste.

Les messages d'erreur sémantiques sont structurés et ne recopient pas les valeurs
brutes non fiables produites par le LLM ni les données personnelles.
"""

from __future__ import annotations

import copy
import re
from collections import Counter
from collections.abc import Mapping
from datetime import date
from typing import Any, Optional

from app.schemas.cv import ProfilCV
from app.schemas.documents import (
    AdaptationCV,
    CompetencesReordonnees,
    FaitUtilise,
    LettreMotivationGeneree,
    MotCleMisEnAvant,
)
from app.services.controles_profil import normaliser
from app.services.matching import _cles_texte, cle_competence


class ErreurHallucinationDocument(Exception):
    """Levée lorsqu'une génération contient une hallucination non corrigeable sûrement."""

    def __init__(
        self,
        message: str,
        raisons: Optional[list[str]] = None,
        details_diagnostic: Optional[list[dict[str, Any]]] = None,
    ):
        super().__init__(message)
        self.raisons = raisons or [message]
        self.details_diagnostic = details_diagnostic


# Chemins autorisés dans ProfilCV (identite.* est strictement exclu).
_CHAMPS_PROFIL_RACINE = frozenset({
    "langue_cv",
    "titre_profil",
    "resume",
    "competences",
    "experiences",
    "formations",
    "projets",
    "certifications",
    "langues",
    "informations_pratiques",
    "centres_interet",
})

_SOUS_CHAMPS_PROFIL: dict[str, frozenset[str]] = {
    "competences": frozenset({"techniques", "outils", "transversales"}),
    "experiences": frozenset({
        "poste", "entreprise", "lieu", "type_contrat",
        "date_debut", "date_fin", "en_cours",
        "missions", "realisations", "technologies",
    }),
    "formations": frozenset({
        "diplome", "niveau", "etablissement", "domaine", "lieu",
        "date_debut", "date_fin", "en_cours", "mention",
    }),
    "projets": frozenset({"nom", "description", "technologies", "lien", "date"}),
    "certifications": frozenset({"nom", "organisme", "date"}),
    "langues": frozenset({"langue", "niveau"}),
    "informations_pratiques": frozenset({"permis_conduire", "mobilite", "disponibilite"}),
}

# Chemins autorisés spécifiquement pour AdaptationCV.mots_cles_mis_en_avant
_RE_SOURCE_ADAPTATION_AUTORISEE = re.compile(
    r"^(?:competences\.(?:techniques|outils|transversales)\[\d+\]|"
    r"(?:experiences|projets)\[\d+\]\.technologies\[\d+\])$"
)

_CHAMPS_OFFRE_AUTORISES = frozenset({
    "titre_poste",
    "nom_entreprise",
    "secteur",
    "ville",
    "mode_travail",
    "type_contrat",
    "description_texte",
    "competences_exigees",
    "competences_souhaitees",
    "niveau_experience",
    "annees_experience_min",
    "formation_demandee",
    "langues_exigees",
})

_SEGMENT_RE = re.compile(r"^([a-z_]+)(?:\[(\d+)\])?$")

# Équivalences sûres (abréviations exactes / variantes orthographiques), sans élargissement sémantique.
_GROUPES_ALIAS_SURS: tuple[frozenset[str], ...] = (
    frozenset({"js", "javascript"}),
    frozenset({"ts", "typescript"}),
    frozenset({"sklearn", "scikit learn", "scikitlearn"}),
    frozenset({"postgres", "postgresql"}),
    frozenset({"k8s", "kubernetes"}),
    frozenset({"ms excel", "microsoft excel", "excel"}),
    frozenset({"ml", "machine learning"}),
    frozenset({"nlp", "natural language processing", "traitement du langage naturel"}),
    frozenset({"go", "golang"}),
    frozenset({"c++", "cpp"}),
    frozenset({"c#", "csharp"}),
    frozenset({".net", "dotnet"}),
    frozenset({"power bi", "powerbi"}),
    frozenset({"spark", "apache spark"}),
    frozenset({"airflow", "apache airflow"}),
    frozenset({"kafka", "apache kafka"}),
    frozenset({"hadoop", "apache hadoop"}),
)

# Référentiel de compétences techniques courantes pour détecter des inventions hors offre.
_COMPETENCES_TECH_CONNUES = frozenset({
    "python", "java", "javascript", "typescript", "c++", "c#", "rust", "golang", "php", "ruby",
    "swift", "kotlin", "scala", "sql", "postgresql", "mysql", "oracle", "mongodb", "redis",
    "elasticsearch", "pandas", "numpy", "scikit-learn", "tensorflow", "keras", "pytorch", "spacy",
    "fastapi", "flask", "django", "spring", "react", "angular", "vue", "node.js", "graphql",
    "docker", "kubernetes", "terraform", "ansible", "jenkins", "aws", "azure", "gcp", "linux",
    "git", "power bi", "tableau", "looker", "excel", "airflow", "dbt", "snowflake", "bigquery",
    "spark", "hadoop", "kafka", "machine learning", "deep learning", "nlp", "blockchain",
})

_MOTS_VIDES = frozenset({
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "et", "ou", "en", "a", "au", "aux",
    "pour", "par", "avec", "sans", "dans", "sur", "sous", "chez", "mon", "ma", "mes", "votre", "vos",
    "the", "a", "an", "and", "or", "in", "on", "at", "for", "by", "with", "of", "to", "est", "sont",
    "qui", "que", "ce", "cette", "ces", "son", "sa", "ses", "leur", "leurs", "is", "are", "was",
})

_LANGUES_CONNUES: dict[str, str] = {
    "francais": "francais", "french": "francais",
    "anglais": "anglais", "english": "anglais",
    "arabe": "arabe", "arabic": "arabe",
    "espagnol": "espagnol", "spanish": "espagnol",
    "allemand": "allemand", "german": "allemand",
    "italien": "italien", "italian": "italien",
    "portugais": "portugais", "portuguese": "portugais",
}

_RE_ANNEES_EXP = re.compile(
    r"\b(\d+)\s*(?:\+\s*)?(?:ans?|ann[eé]es?|years?)\s*(?:d['’]exp[eé]rience|of\s+experience)",
    re.IGNORECASE,
)
_RE_POURCENTAGE = re.compile(
    r"\b(\d+(?:[.,]\d+)?)\s*(?:%|(?:percent|pour\s*cent)\b)",
    re.IGNORECASE,
)
_RE_LIEN_CAUSAL = re.compile(
    r"\b(?:"
    r"gr[aâ]ce\s+(?:[àa]|au|aux)|[àa]\s+l['’]aide\s+d[e'’]|"
    r"en\s+(?:utilisant|mobilisant|exploitant|s['’]appuyant\s+sur)|"
    r"au\s+moyen\s+d[e'’]|par\s+le\s+biais\s+d[e'’]|par\s+l['’]utilisation\s+d[e'’]|"
    r"permettant\s+d[e'’]|via|avec|"
    r"using|utilizing|utilising|leveraging|employing|applying|"
    r"by\s+using|through|thanks\s+to|powered\s+by|driven\s+by|enabled\s+by|"
    r"allowing|resulting\s+from|with"
    r")\b",
    re.IGNORECASE,
)
_RE_MAITRISE_GENERALE_OFFRE = re.compile(
    r"\b(?:"
    r"ma[iî]trise\s+(?:parfaite\s+)?(?:des|de\s+tous\s+les)\s+(?:outils|comp[eé]tences|technologies)\s+"
    r"(?:[^\n.!?]{0,40}\s+)?(?:requis|exig[eé]s|demand[eé]s)|"
    r"toutes?\s+les\s+comp[eé]tences\s+(?:requis|exig[eé]|demand[eé])es?|"
    r"l['’]ensemble\s+des\s+(?:comp[eé]tences|outils|technologies)\s+(?:requis|exig[eé]|demand[eé])es?|"
    r"parfaitement\s+adapt[eé]e?\s+[àa]\s+toutes?\s+vos\s+exigences|"
    r"all\s+(?:the\s+)?required\s+(?:skills|tools|technologies)|"
    r"every\s+requirement|"
    r"mastery\s+of\s+all\s+(?:the\s+)?(?:skills|tools|technologies)\s+required"
    r")\b",
    re.IGNORECASE,
)
_RE_EXPRESSION_EXP_PRO = re.compile(
    r"\b(?:exp[eé]rience\s+professionnelle|en\s+entreprise|en\s+tant\s+que\s+salari[eé]|"
    r"professional\s+experience|work\s+experience)\b",
    re.IGNORECASE,
)
_RE_NIVEAU_DIPLOME = re.compile(
    r"\b(doctorat|ph\.?\s?d|bac\s*\+\s*5|master(?:'s)?|ing[eé]nieur|engineering\s+degree|"
    r"bac\s*\+\s*3|licence|bachelor(?:'s)?|bac\s*\+\s*2|bts|dut)\b",
    re.IGNORECASE,
)
_RE_NIVEAU_LANGUE_FORT = re.compile(
    r"\b(bilingue|langue\s+maternelle|natif|native|c2|c1)\b",
    re.IGNORECASE,
)
_RE_CONTEXTE_APPRENTISSAGE = re.compile(
    r"\b(?:apprendre|d[eé]couvrir|souhaite|objectif|monter\s+en\s+comp[eé]tence|learn|willing\s+to\s+learn)\b",
    re.IGNORECASE,
)
_RE_VERBE_MAITRISE = re.compile(
    r"\b(?:ma[iî]trise|ma[iî]triser|exp[eé]riment[eé]|utilise|utilis[eé]|comp[eé]tence|expert|proficient|skilled|fluent)\b",
    re.IGNORECASE,
)
_RE_ACTION_CANDIDAT = re.compile(
    r"\b(?:j['’]ai|mon|ma|mes|permis|r[eé]duit|augment[eé]|am[eé]lior[eé]|r[eé]alis[eé]|i\s+have|my|achieved|reduced|increased)\b",
    re.IGNORECASE,
)
_RE_MENTION_ENTREPRISE = re.compile(
    r"\b(?:chez|au\s+sein\s+de|pour\s+l['’]entreprise|at)\s+([A-Z][A-Za-zÀ-ÿ0-9&._-]+(?:\s+[A-Z][A-Za-zÀ-ÿ0-9&._-]+){0,3})"
)
_RE_MENTION_CERTIF = re.compile(
    r"\b(?:certifi[eé]e?|certification|certified(?:\s+in)?)\s+([A-Za-zÀ-ÿ0-9+.#_-]+(?:\s+[A-Za-zÀ-ÿ0-9+.#_-]+){0,3})",
    re.IGNORECASE,
)


def competence_equivalente(a: str, b: str) -> bool:
    """Vrai si `a` et `b` désignent exactement la même compétence (ou un alias sûr vérifié)."""
    na = normaliser(a).strip()
    nb = normaliser(b).strip()
    if not na or not nb:
        return False
    if na == nb:
        return True
    sa = a.strip().lower()
    sb = b.strip().lower()
    for groupe in _GROUPES_ALIAS_SURS:
        if (na in groupe or sa in groupe) and (nb in groupe or sb in groupe):
            return True
    return False


def _resoudre_chemin(
    racine: Mapping[str, Any],
    chemin: str,
    racines_autorisees: frozenset[str],
    sous_champs_autorises: Optional[dict[str, frozenset[str]]] = None,
) -> tuple[bool, Any]:
    """Résout un chemin `a.b[0].c` de façon sûre sur un dictionnaire validé."""
    if not chemin or not isinstance(chemin, str) or ".." in chemin or " " in chemin:
        return False, None
    segments = chemin.split(".")
    courant: Any = racine
    bloc_racine = ""

    for idx_seg, seg in enumerate(segments):
        m = _SEGMENT_RE.fullmatch(seg)
        if not m:
            return False, None
        cle, idx_str = m.group(1), m.group(2)
        if cle.startswith("_"):
            return False, None
        if idx_seg == 0:
            if cle not in racines_autorisees:
                return False, None
            bloc_racine = cle
        elif sous_champs_autorises is not None:
            autorises = sous_champs_autorises.get(bloc_racine)
            if autorises is not None and cle not in autorises:
                return False, None

        if not isinstance(courant, Mapping) or cle not in courant:
            return False, None
        courant = courant[cle]

        if idx_str is not None:
            indice = int(idx_str)
            if not isinstance(courant, list) or indice < 0 or indice >= len(courant):
                return False, None
            courant = courant[indice]

    if courant is None or courant == "" or courant == []:
        return False, None
    return True, courant


def resoudre_source_profil(profil: ProfilCV, source: str) -> tuple[bool, Any]:
    """Résout un chemin `source` dans `ProfilCV` en refusant `identite` et tout chemin invalide."""
    return _resoudre_chemin(
        profil.model_dump(),
        source,
        _CHAMPS_PROFIL_RACINE,
        _SOUS_CHAMPS_PROFIL,
    )


def resoudre_source_offre(offre_norm: Mapping[str, Any], source: str) -> tuple[bool, Any]:
    """Résout un chemin `source` dans une offre normalisée."""
    return _resoudre_chemin(offre_norm, source, _CHAMPS_OFFRE_AUTORISES, None)


def _valeur_en_texte(valeur: Any) -> str:
    if isinstance(valeur, str):
        return valeur
    if isinstance(valeur, (int, float, bool)):
        return str(valeur)
    if isinstance(valeur, list):
        return " ".join(_valeur_en_texte(v) for v in valeur)
    if isinstance(valeur, Mapping):
        return " ".join(_valeur_en_texte(v) for v in valeur.values())
    return ""


def _sources_competences_adaptation(profil: ProfilCV) -> list[tuple[str, str]]:
    """Retourne (valeur, chemin_source) uniquement pour les chemins autorisés par `adaptation_cv_v1`."""
    elements: list[tuple[str, str]] = []
    if profil.competences:
        for cat in ("techniques", "outils", "transversales"):
            for i, val in enumerate(getattr(profil.competences, cat)):
                elements.append((val, f"competences.{cat}[{i}]"))
    for i, exp in enumerate(profil.experiences):
        for j, tech in enumerate(exp.technologies):
            elements.append((tech, f"experiences[{i}].technologies[{j}]"))
    for i, proj in enumerate(profil.projets):
        for j, tech in enumerate(proj.technologies):
            elements.append((tech, f"projets[{i}].technologies[{j}]"))
    return elements


def competences_reelles_profil(profil: ProfilCV) -> list[str]:
    """Liste des compétences et technologies réellement présentes dans `ProfilCV`."""
    noms = [val for val, _ in _sources_competences_adaptation(profil)]
    for lang in profil.langues:
        if lang.langue:
            noms.append(lang.langue)
    for cert in profil.certifications:
        if cert.nom:
            noms.append(cert.nom)
    return noms


def calculer_competences_matching_reel(
    profil: ProfilCV,
    offre_norm: Mapping[str, Any],
) -> tuple[list[str], list[str]]:
    """Calcule (communes, manquantes) incluant exigences obligatoires ET souhaitées."""
    reelles = competences_reelles_profil(profil)
    exigees = [c for c in (offre_norm.get("competences_exigees") or []) if isinstance(c, str) and c.strip()]
    souhaitees = [c for c in (offre_norm.get("competences_souhaitees") or []) if isinstance(c, str) and c.strip()]

    communes: list[str] = []
    manquantes: list[str] = []
    for comp in exigees + souhaitees:
        if any(competence_equivalente(comp, r) for r in reelles):
            if comp not in communes:
                communes.append(comp)
        else:
            if comp not in manquantes:
                manquantes.append(comp)
    return communes, manquantes


def _parser_date_debut_conservateur(date_str: str) -> Optional[int]:
    """Convertit 'AAAA-MM' ou 'AAAA' en indice mois (conservateur : mois=12 si absent)."""
    try:
        parts = date_str.split("-")
        an = int(parts[0])
        mois = int(parts[1]) if len(parts) > 1 else 12
        return an * 12 + mois
    except (ValueError, IndexError):
        return None


def _parser_date_fin_conservateur(date_str: str) -> Optional[int]:
    """Convertit 'AAAA-MM' ou 'AAAA' en indice mois (conservateur : mois=1 si absent)."""
    try:
        parts = date_str.split("-")
        an = int(parts[0])
        mois = int(parts[1]) if len(parts) > 1 else 1
        return an * 12 + mois
    except (ValueError, IndexError):
        return None


def _annees_experience_pro(profil: ProfilCV) -> float:
    """Calcule de façon conservatrice les années d'expérience pro (fusion des chevauchements)."""
    intervalles: list[tuple[int, int]] = []
    aujourdhui = date.today()
    mois_courant = aujourdhui.year * 12 + aujourdhui.month

    for exp in profil.experiences:
        if not exp.date_debut:
            continue
        debut = _parser_date_debut_conservateur(exp.date_debut)
        if debut is None:
            continue
        if exp.date_fin:
            fin = _parser_date_fin_conservateur(exp.date_fin)
            if fin is None:
                continue
        elif exp.en_cours is True:
            fin = mois_courant
        else:
            # Date de fin absente et `en_cours` non confirmé : approche conservatrice (0 mois ajoutés)
            continue

        if fin >= debut:
            intervalles.append((debut, fin))
        elif len(exp.date_debut) == 4 and exp.date_fin and len(exp.date_fin) == 4:
            # Ex. "2023" -> "2023" (debut mois 12, fin mois 1) : au moins 1 mois
            if int(exp.date_fin) == int(exp.date_debut):
                intervalles.append((debut, debut))

    if not intervalles:
        return 0.0

    # Fusionner les intervalles qui se chevauchent pour ne jamais compter deux fois
    intervalles.sort()
    fusionnes: list[tuple[int, int]] = [intervalles[0]]
    for d, f in intervalles[1:]:
        prev_d, prev_f = fusionnes[-1]
        if d <= prev_f + 1:
            fusionnes[-1] = (prev_d, max(prev_f, f))
        else:
            fusionnes.append((d, f))

    total_mois = sum((f - d + 1) for d, f in fusionnes)
    return total_mois / 12.0


def _nombres_dans_texte(texte: str) -> set[str]:
    return set(re.findall(r"\b\d+(?:[.,]\d+)?\b", texte))


def _mots_significatifs(texte: str) -> set[str]:
    return {m for m in normaliser(texte).split() if len(m) > 2 and m not in _MOTS_VIDES}


_MOTS_MAJUSCULES_COURANTS = frozenset({
    "madame", "monsieur", "objet", "subject", "candidature", "bonjour", "cordialement",
    "dear", "hiring", "manager", "sincerely", "master", "licence", "doctorat", "bachelor",
    "stage", "stagiaire", "internship", "intern", "poste", "role", "position", "job",
    "projet", "project", "application", "applying", "actuellement", "currently", "lors",
    "during", "fort", "forte", "titulaire", "maitrise", "gestion", "developpement",
    "analyse", "analysis", "analytics", "data", "analyst", "engineer", "scientist",
    "junior", "senior", "lead", "chef", "entreprise", "company", "team", "equipe",
    "offre", "offer", "votre", "your", "notre", "our", "reduction", "weekly", "reporting",
    "preparation", "cleaning", "creation", "dashboards", "deliverables", "skills", "tools",
    "francais", "anglais", "arabe", "french", "english", "arabic", "intelligence",
    "artificielle", "artificial", "sciences", "mathematiques", "informatique", "computer",
    "science", "universite", "university", "faculte", "academie", "fondamentaux",
})


def _entites_majuscules(texte: str, *, ignorer_premier_mot: bool = False) -> set[str]:
    """Extrait les noms propres probables (hors mots courants et début de phrase optionnel)."""
    entites: set[str] = set()
    for match in re.finditer(r"\b[A-ZÀ-Ÿ][A-Za-zÀ-ÿ0-9+.#_-]{1,}\b", texte):
        if ignorer_premier_mot and match.start() == 0:
            continue
        norm = normaliser(match.group(0)).strip()
        if norm and norm not in _MOTS_MAJUSCULES_COURANTS:
            entites.add(norm)
    return entites


def _trouver_source_exacte_profil(profil: ProfilCV, texte_fait: str) -> Optional[tuple[str, str]]:
    """Cherche si `texte_fait` correspond exactement à un champ atomique du profil."""
    cible = normaliser(texte_fait).strip()
    if not cible:
        return None
    candidats: list[tuple[str, str]] = list(_sources_competences_adaptation(profil))
    for i, exp in enumerate(profil.experiences):
        if exp.poste:
            candidats.append((exp.poste, f"experiences[{i}].poste"))
        if exp.entreprise:
            candidats.append((exp.entreprise, f"experiences[{i}].entreprise"))
        for j, m in enumerate(exp.missions):
            candidats.append((m, f"experiences[{i}].missions[{j}]"))
        for j, r in enumerate(exp.realisations):
            candidats.append((r, f"experiences[{i}].realisations[{j}]"))
    for i, form in enumerate(profil.formations):
        if form.diplome:
            candidats.append((form.diplome, f"formations[{i}].diplome"))
        if form.etablissement:
            candidats.append((form.etablissement, f"formations[{i}].etablissement"))
    for i, cert in enumerate(profil.certifications):
        if cert.nom:
            candidats.append((cert.nom, f"certifications[{i}].nom"))
    for val, src in candidats:
        if normaliser(val).strip() == cible:
            return val, src
    return None


def _trouver_source_exacte_offre(offre_norm: Mapping[str, Any], texte_fait: str) -> Optional[tuple[str, str]]:
    """Cherche si `texte_fait` correspond exactement à un champ atomique de l'offre."""
    cible = normaliser(texte_fait).strip()
    if not cible:
        return None
    candidats: list[tuple[str, str]] = []
    for cle in ("titre_poste", "nom_entreprise", "ville", "type_contrat", "mode_travail"):
        val = offre_norm.get(cle)
        if isinstance(val, str) and val.strip():
            candidats.append((val, cle))
    for cle in ("competences_exigees", "competences_souhaitees"):
        liste = offre_norm.get(cle) or []
        if isinstance(liste, list):
            for i, val in enumerate(liste):
                if isinstance(val, str) and val.strip():
                    candidats.append((val, f"{cle}[{i}]"))
    for val, src in candidats:
        if normaliser(val).strip() == cible:
            return val, src
    return None


def _sources_competences_techniques_et_outils(profil: ProfilCV) -> list[tuple[str, str]]:
    """Retourne (valeur, source) pour les compétences techniques, outils et technologies."""
    elements: list[tuple[str, str]] = []
    if profil.competences:
        for cat in ("techniques", "outils"):
            for i, val in enumerate(getattr(profil.competences, cat)):
                elements.append((val, f"competences.{cat}[{i}]"))
    for i, exp in enumerate(profil.experiences):
        for j, tech in enumerate(exp.technologies):
            elements.append((tech, f"experiences[{i}].technologies[{j}]"))
    for i, proj in enumerate(profil.projets):
        for j, tech in enumerate(proj.technologies):
            elements.append((tech, f"projets[{i}].technologies[{j}]"))
    return elements


# --------------------------------------------------------------------------
# Validation de AdaptationCV
# --------------------------------------------------------------------------

def valider_et_corriger_adaptation(
    adaptation: AdaptationCV,
    profil: ProfilCV,
    offre_norm: Mapping[str, Any],
) -> tuple[AdaptationCV, list[dict[str, str]], list[str], list[str]]:
    """Valide `AdaptationCV` contre `ProfilCV` (catégories, cardinalités, sources autorisées)."""
    corrections: list[dict[str, str]] = []
    avertissements: list[str] = []
    erreurs_semantiques: list[str] = []

    sources_autorisees = _sources_competences_adaptation(profil)
    _, manquantes_reelles = calculer_competences_matching_reel(profil, offre_norm)

    # 1. Validation des mots-clés mis en avant (uniquement chemins autorisés par adaptation_cv_v1)
    mots_valides: list[MotCleMisEnAvant] = []
    for i, item in enumerate(adaptation.mots_cles_mis_en_avant):
        chemin_autorise = bool(_RE_SOURCE_ADAPTATION_AUTORISEE.fullmatch(item.source))
        ok, val_source = resoudre_source_profil(profil, item.source) if chemin_autorise else (False, None)
        texte_source = _valeur_en_texte(val_source) if ok else ""

        if ok and competence_equivalente(item.mot_cle, texte_source):
            mots_valides.append(item)
            continue

        correspondances = [
            (val, src) for val, src in sources_autorisees if competence_equivalente(item.mot_cle, val)
        ]
        if correspondances:
            _, nouvelle_source = correspondances[0]
            mots_valides.append(MotCleMisEnAvant(mot_cle=item.mot_cle, source=nouvelle_source))
            corrections.append({
                "champ": f"mots_cles_mis_en_avant[{i}].source",
                "correction": f"source corrigée vers {nouvelle_source}",
            })
        else:
            erreurs_semantiques.append(
                f"mots_cles_mis_en_avant[{i}] : mot-clé ou source non autorisé dans le profil."
            )

    # 2. Validation stricte des 3 catégories de compétences (valeurs, cardinalités, doublons)
    comp_orig = profil.competences
    categories_corrigees: dict[str, list[str]] = {}
    toutes_orig_par_cat = {
        cat: list(getattr(comp_orig, cat)) if comp_orig else []
        for cat in ("techniques", "outils", "transversales")
    }
    autres_categories = {
        cat: set(
            x for autre_cat, vals in toutes_orig_par_cat.items() if autre_cat != cat for x in vals
        )
        for cat in ("techniques", "outils", "transversales")
    }

    for cat in ("techniques", "outils", "transversales"):
        orig_liste = toutes_orig_par_cat[cat]
        orig_counter = Counter(orig_liste)
        proposee = list(getattr(adaptation.competences_reordonnees, cat))

        if Counter(proposee) == orig_counter:
            categories_corrigees[cat] = proposee
            continue

        gardees: list[str] = []
        compteur_courant: Counter[str] = Counter()
        a_ajouts = False
        a_deplacements = False

        for elem in proposee:
            if elem in orig_counter and compteur_courant[elem] < orig_counter[elem]:
                gardees.append(elem)
                compteur_courant[elem] += 1
            elif elem in autres_categories[cat]:
                a_deplacements = True
            else:
                a_ajouts = True

        if a_deplacements:
            erreurs_semantiques.append(
                f"competences_reordonnees.{cat} : déplacement inter-catégories interdit détecté."
            )
        if a_ajouts:
            erreurs_semantiques.append(
                f"competences_reordonnees.{cat} : compétence ajoutée ou absente de la catégorie."
            )

        if not a_deplacements and not a_ajouts:
            for elem in orig_liste:
                while compteur_courant[elem] < orig_counter[elem]:
                    gardees.append(elem)
                    compteur_courant[elem] += 1
            corrections.append({
                "champ": f"competences_reordonnees.{cat}",
                "correction": "compétences originales omises réajoutées en fin de liste",
            })
            avertissements.append(
                f"Certaines compétences originales de '{cat}' avaient été omises et ont été restaurées."
            )
        categories_corrigees[cat] = gardees

    for i, mc in enumerate(mots_valides):
        if any(competence_equivalente(mc.mot_cle, m) for m in manquantes_reelles) and not any(
            competence_equivalente(mc.mot_cle, r) for r, _ in sources_autorisees
        ):
            erreurs_semantiques.append(
                f"mots_cles_mis_en_avant[{i}] : compétence manquante de l'offre détectée."
            )

    copie = AdaptationCV(
        mots_cles_mis_en_avant=mots_valides,
        competences_reordonnees=CompetencesReordonnees(**categories_corrigees),
    )
    return copie, corrections, avertissements, erreurs_semantiques


# --------------------------------------------------------------------------
# Validation de LettreMotivationGeneree
# --------------------------------------------------------------------------

def _textes_realisations_avec_pourcentage(profil: ProfilCV, val_pct: str) -> list[tuple[str, str]]:
    """Retourne `(texte, source)` des réalisations/missions/projets contenant `val_pct`."""
    textes: list[tuple[str, str]] = []
    motif = re.compile(rf"\b{re.escape(val_pct)}\s*(?:%|percent|pour\s*cent)?\b", re.IGNORECASE)
    for i, exp in enumerate(profil.experiences):
        for j, r in enumerate(exp.realisations):
            if motif.search(r):
                textes.append((r, f"experiences[{i}].realisations[{j}]"))
        for j, m in enumerate(exp.missions):
            if motif.search(m):
                textes.append((m, f"experiences[{i}].missions[{j}]"))
    for i, proj in enumerate(profil.projets):
        if proj.description and motif.search(proj.description):
            textes.append((proj.description, f"projets[{i}].description"))
    return textes


def valider_lettre_motivation(
    lettre: LettreMotivationGeneree,
    profil: ProfilCV,
    offre_norm: Mapping[str, Any],
    *,
    langue: str = "fr",
    diagnostic_out: Optional[list[dict[str, Any]]] = None,
) -> tuple[LettreMotivationGeneree, list[dict[str, str]], list[str], list[str]]:
    """Valide une lettre générée par rapport au `ProfilCV` et à l'offre normalisée."""
    corrections: list[dict[str, str]] = []
    avertissements: list[str] = []
    erreurs_semantiques: list[str] = []

    def _noter_diag(index: Optional[int], item: Optional[FaitUtilise], motif: str) -> None:
        if diagnostic_out is None:
            return
        diagnostic_out.append({
            "index": index,
            "origine": item.origine if item else None,
            "source": item.source if item else None,
            "fait": item.fait if item else None,
            "motif": motif,
        })

    profil_dict = profil.model_dump()
    profil_sans_identite = copy.deepcopy(profil_dict)
    profil_sans_identite.pop("identite", None)
    texte_profil_complet = _valeur_en_texte(profil_sans_identite)
    texte_offre_complet = _valeur_en_texte(offre_norm)
    reelles = competences_reelles_profil(profil)
    langue_norm = (langue or "fr").strip().lower()
    langue_profil = (profil.langue_cv or "fr").strip().lower()

    faits_corriges: list[FaitUtilise] = []
    sources_fait_valides: list[tuple[FaitUtilise, str]] = []

    # 1. Vérifier chaque fait utilisé (avec correction sûre si citation exacte sur mauvaise source)
    for i, item in enumerate(lettre.faits_utilises):
        item_courant = item
        if item_courant.origine == "profil":
            ok, val = resoudre_source_profil(profil, item_courant.source)
        else:
            ok, val = resoudre_source_offre(offre_norm, item_courant.source)

        if not ok:
            trouve = (
                _trouver_source_exacte_profil(profil, item_courant.fait)
                if item_courant.origine == "profil"
                else _trouver_source_exacte_offre(offre_norm, item_courant.fait)
            )
            if trouve is not None:
                _, nouvelle_src = trouve
                item_courant = FaitUtilise(
                    fait=item_courant.fait, origine=item_courant.origine, source=nouvelle_src
                )
                ok = True
                val = trouve[0]
                corrections.append({
                    "champ": f"faits_utilises[{i}].source",
                    "correction": f"source corrigée vers {nouvelle_src}",
                })
            else:
                motif = f"faits_utilises[{i}] : chemin source invalide ou introuvable ({item_courant.origine})."
                erreurs_semantiques.append(motif)
                _noter_diag(i, item_courant, motif)
                continue

        texte_source = _valeur_en_texte(val)

        # Nombres dans `fait` doivent exister dans la source elle-même
        if _nombres_dans_texte(item_courant.fait) - _nombres_dans_texte(texte_source):
            motif = f"faits_utilises[{i}] : donnée chiffrée absente de la source déclarée."
            erreurs_semantiques.append(motif)
            _noter_diag(i, item_courant, motif)
            continue

        # Entités propres citées dans `fait` doivent exister dans la source déclarée elle-même
        entites_fait = _entites_majuscules(item_courant.fait, ignorer_premier_mot=True)
        entites_source = _entites_majuscules(texte_source, ignorer_premier_mot=False)
        if entites_fait - entites_source:
            trouve = (
                _trouver_source_exacte_profil(profil, item_courant.fait)
                if item_courant.origine == "profil"
                else _trouver_source_exacte_offre(offre_norm, item_courant.fait)
            )
            if trouve is not None:
                _, nouvelle_src = trouve
                item_courant = FaitUtilise(
                    fait=item_courant.fait, origine=item_courant.origine, source=nouvelle_src
                )
                texte_source = trouve[0]
                corrections.append({
                    "champ": f"faits_utilises[{i}].source",
                    "correction": f"source corrigée vers {nouvelle_src}",
                })
            else:
                motif = f"faits_utilises[{i}] : entité nommée absente de la source déclarée ({item_courant.origine})."
                erreurs_semantiques.append(motif)
                _noter_diag(i, item_courant, motif)
                continue

        # Fidélité lexicale : si échec sur source déclarée, tenter correction sûre uniquement si citation exacte ailleurs
        mots_fait = _mots_significatifs(item_courant.fait)
        mots_src = _mots_significatifs(texte_source)
        if mots_fait and mots_src:
            recouvrement = len(mots_fait & mots_src)
            ratio_fait = recouvrement / len(mots_fait)
            ratio_src = recouvrement / len(mots_src)
            meme_langue = (item_courant.origine == "profil" and langue_norm == langue_profil) or (
                item_courant.origine == "offre" and langue_norm == "fr"
            )
            fidele = (
                (recouvrement > 0 and (ratio_fait >= 0.4 or ratio_src >= 0.5))
                if meme_langue
                else (
                    recouvrement > 0
                    or bool(_nombres_dans_texte(item_courant.fait) & _nombres_dans_texte(texte_source))
                    or bool(entites_fait & entites_source)
                )
            )
            if not fidele:
                trouve = (
                    _trouver_source_exacte_profil(profil, item_courant.fait)
                    if item_courant.origine == "profil"
                    else _trouver_source_exacte_offre(offre_norm, item_courant.fait)
                )
                if trouve is not None:
                    _, nouvelle_src = trouve
                    item_courant = FaitUtilise(
                        fait=item_courant.fait, origine=item_courant.origine, source=nouvelle_src
                    )
                    texte_source = trouve[0]
                    corrections.append({
                        "champ": f"faits_utilises[{i}].source",
                        "correction": f"source corrigée vers {nouvelle_src}",
                    })
                else:
                    motif = (
                        f"faits_utilises[{i}] : affirmation insuffisamment fidèle au contenu de la source."
                        if meme_langue
                        else f"faits_utilises[{i}] : affirmation sans ancrage vérifiable dans la source."
                    )
                    erreurs_semantiques.append(motif)
                    _noter_diag(i, item_courant, motif)
                    continue

        if item_courant.origine == "profil" and item_courant.source.startswith("projets") and _RE_EXPRESSION_EXP_PRO.search(item_courant.fait):
            motif = f"faits_utilises[{i}] : projet académique présenté comme expérience professionnelle."
            erreurs_semantiques.append(motif)
            _noter_diag(i, item_courant, motif)
            continue

        faits_corriges.append(item_courant)
        sources_fait_valides.append((item_courant, texte_source))

    # Vérifier les 4 sections de la lettre (objet, salutation, corps, formule_politesse)
    texte_lettre = "\n".join([
        lettre.objet,
        lettre.salutation,
        *lettre.corps,
        lettre.formule_politesse,
    ])
    texte_corps_objet = "\n".join([lettre.objet, *lettre.corps])

    # 2. Années d'expérience inventées (calcul conservateur sans chevauchement ni tolérance)
    annees_pro_reelles = _annees_experience_pro(profil)
    for match in _RE_ANNEES_EXP.finditer(texte_lettre):
        nb_ans = int(match.group(1))
        ligne_debut = texte_lettre.rfind("\n", 0, match.start()) + 1
        ligne_fin = texte_lettre.find("\n", match.end())
        ctx = texte_lettre[ligne_debut:(len(texte_lettre) if ligne_fin == -1 else ligne_fin)].lower()
        est_exigence_offre = any(
            mot in ctx for mot in ("vous recherchez", "votre annonce", "offre demande", "exig", "requis")
        )
        if not est_exigence_offre:
            if not profil.experiences or nb_ans > annees_pro_reelles:
                erreurs_semantiques.append(
                    "corps : durée d'expérience professionnelle non justifiée par les dates du profil."
                )

    # 3. Projet académique / formation présenté comme expérience professionnelle
    if not profil.experiences and _RE_EXPRESSION_EXP_PRO.search(texte_lettre):
        erreurs_semantiques.append(
            "corps : mention d'expérience professionnelle alors que le profil n'en contient aucune."
        )

    # 4. Pourcentages inventés, issus de l'offre attribués au candidat, ou causalité non justifiée
    pct_lettre = set(_RE_POURCENTAGE.findall(texte_lettre))
    pct_profil = set(_RE_POURCENTAGE.findall(texte_profil_complet))
    pct_offre = set(_RE_POURCENTAGE.findall(texte_offre_complet))
    if pct_lettre - pct_profil - pct_offre:
        erreurs_semantiques.append(
            "corps : pourcentage chiffré absent du profil et de l'offre."
        )
    for phrase in re.split(r"[.!?\n]+", texte_lettre):
        if not phrase.strip():
            continue
        for m_pct in _RE_POURCENTAGE.finditer(phrase):
            val_pct = m_pct.group(1)
            if val_pct in (pct_offre - pct_profil) and _RE_ACTION_CANDIDAT.search(phrase):
                erreurs_semantiques.append(
                    "corps : pourcentage issu de l'offre attribué à une réalisation du candidat."
                )
            if val_pct in pct_profil and _RE_LIEN_CAUSAL.search(phrase):
                realisations_source = _textes_realisations_avec_pourcentage(profil, val_pct)
                phrase_norm = normaliser(phrase)
                for tech in reelles:
                    tech_norm = normaliser(tech).strip()
                    if not tech_norm or len(tech_norm) <= 1:
                        continue
                    if re.search(r"(?<!\w)" + re.escape(tech_norm) + r"(?!\w)", phrase_norm):
                        if not any(
                            any(competence_equivalente(tech, tok) for tok in re.split(r"[,;/()\s]+", src_txt) if tok)
                            or re.search(r"(?<!\w)" + re.escape(tech_norm) + r"(?!\w)", normaliser(src_txt))
                            for src_txt, _ in realisations_source
                        ):
                            erreurs_semantiques.append(
                                "corps : association causale non justifiée entre un résultat chiffré et une technologie."
                            )
                            break

    # 5. Compétences manquantes (exigées et souhaitées), compétences hors offre et formulations générales
    _, manquantes = calculer_competences_matching_reel(profil, offre_norm)
    if manquantes and _RE_MAITRISE_GENERALE_OFFRE.search(texte_lettre):
        erreurs_semantiques.append(
            "corps : formulation générale laissant croire que toutes les compétences requises sont maîtrisées."
        )
    offre_comps_norm = {
        normaliser(c).strip()
        for c in (offre_norm.get("competences_exigees") or []) + (offre_norm.get("competences_souhaitees") or [])
        if isinstance(c, str)
    }
    competences_interdites = list(manquantes)
    for comp_ref in _COMPETENCES_TECH_CONNUES:
        if (
            not any(competence_equivalente(comp_ref, r) for r in reelles)
            and normaliser(comp_ref).strip() not in offre_comps_norm
            and comp_ref not in competences_interdites
        ):
            competences_interdites.append(comp_ref)

    # Citer l'intitulé du poste n'affirme aucune compétence : il est retiré avant la recherche.
    titre_poste = (offre_norm.get("titre_poste") or "").strip()
    texte_sans_titre = texte_lettre
    if titre_poste:
        texte_sans_titre = re.sub(re.escape(titre_poste), " ", texte_lettre, flags=re.IGNORECASE)
    clauses = re.split(r"[,;.!?\n]+|\b(?:et|mais|and|but)\b", texte_sans_titre, flags=re.IGNORECASE)
    for clause in clauses:
        clause_norm = normaliser(clause)
        if not clause_norm.strip():
            continue
        est_apprentissage = bool(_RE_CONTEXTE_APPRENTISSAGE.search(clause)) and not bool(
            _RE_VERBE_MAITRISE.search(clause)
        )
        if est_apprentissage:
            continue
        for comp_int in competences_interdites:
            comp_norm = normaliser(comp_int).strip()
            if not comp_norm:
                continue
            if re.search(r"(?<!\w)" + re.escape(comp_norm) + r"(?!\w)", clause_norm):
                erreurs_semantiques.append(
                    "corps : compétence absente du profil présentée comme acquise."
                )
                break

    # 6. Entreprises et certifications mentionnées dans objet/corps
    organisations_connues = {
        normaliser(x).strip()
        for x in (
            [e.entreprise for e in profil.experiences if e.entreprise]
            + [f.etablissement for f in profil.formations if f.etablissement]
            + [c.organisme for c in profil.certifications if c.organisme]
            + [offre_norm.get("nom_entreprise")]
        )
        if x and normaliser(x).strip()
    }
    for m_ent in _RE_MENTION_ENTREPRISE.finditer(texte_corps_objet):
        ent_norm = normaliser(m_ent.group(1)).strip()
        if ent_norm and not any(ent_norm in org or org in ent_norm for org in organisations_connues):
            erreurs_semantiques.append(
                "corps : entreprise ou organisation absente du profil et de l'offre."
            )

    certifs_connues = [normaliser(c.nom).strip() for c in profil.certifications if c.nom]
    for m_cert in _RE_MENTION_CERTIF.finditer(texte_corps_objet):
        if not certifs_connues:
            erreurs_semantiques.append(
                "corps : certification mentionnée alors que le profil n'en contient aucune."
            )
            break
        extrait = normaliser(m_cert.group(1)).strip()
        if not any(any(m in c for m in extrait.split()) for c in certifs_connues):
            erreurs_semantiques.append(
                "corps : certification mentionnée non présente dans le profil."
            )

    # 7. Diplômes inventés
    texte_formations_profil = normaliser(
        " ".join(f"{f.diplome or ''} {f.niveau or ''}" for f in profil.formations)
        + f" {profil.titre_profil or ''} {profil.resume or ''}"
    )
    titre_offre_norm = normaliser(offre_norm.get("titre_poste") or "")
    for m_dip in _RE_NIVEAU_DIPLOME.finditer(texte_lettre):
        terme = normaliser(m_dip.group(1)).strip()
        ligne_debut = texte_lettre.rfind("\n", 0, m_dip.start()) + 1
        ligne_fin = texte_lettre.find("\n", m_dip.end())
        ctx = texte_lettre[ligne_debut:(len(texte_lettre) if ligne_fin == -1 else ligne_fin)].lower()
        est_dans_titre_offre = bool(terme and f" {terme} " in titre_offre_norm)
        est_contexte_offre = any(
            mot in ctx for mot in ("poste de", "poste d'", "offre", "recherchez", "profil recherché", "role", "position", "job")
        )
        if est_dans_titre_offre and est_contexte_offre:
            continue
        if not est_dans_titre_offre and any(mot in ctx for mot in ("vous recherchez", "profil recherché", "offre demande")):
            continue
        if terme and terme not in texte_formations_profil:
            erreurs_semantiques.append(
                "corps : niveau ou intitulé de diplôme non justifié par le profil."
            )

    # 8. Niveau linguistique vérifié PAR LANGUE (évite qu'un niveau d'une langue valide une autre)
    niveaux_par_langue: dict[str, set[str]] = {}
    for lang in profil.langues:
        if not lang.langue:
            continue
        cle_lang = _LANGUES_CONNUES.get(normaliser(lang.langue).strip(), normaliser(lang.langue).strip())
        niveaux_par_langue.setdefault(cle_lang, set())
        if lang.niveau:
            niveaux_par_langue[cle_lang].add(normaliser(lang.niveau).strip())
            if lang.niveau == "natif":
                niveaux_par_langue[cle_lang].update({"native", "langue maternelle", "bilingue"})

    for clause in clauses:
        m_niv = _RE_NIVEAU_LANGUE_FORT.search(clause)
        if not m_niv:
            continue
        niv_norm = normaliser(m_niv.group(1)).strip()
        mots_clause = normaliser(clause).split()
        langues_citees = [_LANGUES_CONNUES[m] for m in mots_clause if m in _LANGUES_CONNUES]
        if langues_citees:
            for lc in langues_citees:
                if lc not in niveaux_par_langue or niv_norm not in niveaux_par_langue[lc]:
                    erreurs_semantiques.append(
                        "corps : niveau linguistique non justifié pour la langue mentionnée."
                    )
        else:
            tous_niveaux = set().union(*niveaux_par_langue.values()) if niveaux_par_langue else set()
            if niv_norm not in tous_niveaux and niv_norm not in normaliser(profil.resume or ""):
                erreurs_semantiques.append(
                    "corps : niveau linguistique fort absent du profil."
                )

    # 9. Complétion sûre de provenance pour les compétences et réalisations chiffrées du profil citées dans la lettre
    if not erreurs_semantiques:
        texte_corps_objet_norm = normaliser(texte_corps_objet)
        sources_couvertes = {f.source for f, _ in sources_fait_valides}
        deja_ajoutees: set[str] = set()

        for val_tech, src_tech in _sources_competences_techniques_et_outils(profil):
            tech_norm = normaliser(val_tech).strip()
            if not tech_norm or len(tech_norm) <= 1 or tech_norm in deja_ajoutees:
                continue
            if not re.search(r"(?<!\w)" + re.escape(tech_norm) + r"(?!\w)", texte_corps_objet_norm):
                continue
            est_couverte = any(
                f.origine == "profil" and competence_equivalente(val_tech, src_txt)
                for f, src_txt in sources_fait_valides
            )
            if not est_couverte and src_tech not in sources_couvertes:
                nouveau_fait = FaitUtilise(fait=val_tech, origine="profil", source=src_tech)
                faits_corriges.append(nouveau_fait)
                sources_fait_valides.append((nouveau_fait, val_tech))
                sources_couvertes.add(src_tech)
                deja_ajoutees.add(tech_norm)
                corrections.append({
                    "champ": "faits_utilises",
                    "correction": f"référence ajoutée pour compétence réelle ({src_tech})",
                })

        for val_pct in pct_lettre & pct_profil:
            realisations_pct = _textes_realisations_avec_pourcentage(profil, val_pct)
            if len(realisations_pct) == 1:
                txt_real, src_real = realisations_pct[0]
                if src_real not in sources_couvertes:
                    nouveau_fait = FaitUtilise(fait=txt_real, origine="profil", source=src_real)
                    faits_corriges.append(nouveau_fait)
                    sources_fait_valides.append((nouveau_fait, txt_real))
                    sources_couvertes.add(src_real)
                    corrections.append({
                        "champ": "faits_utilises",
                        "correction": f"référence ajoutée pour réalisation chiffrée ({src_real})",
                    })

    lettre_corrigee = LettreMotivationGeneree(
        objet=lettre.objet,
        salutation=lettre.salutation,
        corps=lettre.corps,
        formule_politesse=lettre.formule_politesse,
        faits_utilises=faits_corriges if faits_corriges else lettre.faits_utilises,
    )

    # Dédupliquer en conservant l'ordre
    erreurs_uniques = list(dict.fromkeys(erreurs_semantiques))
    return lettre_corrigee, corrections, avertissements, erreurs_uniques
