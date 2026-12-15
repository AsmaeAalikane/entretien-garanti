"""Service de génération de lettres personnalisées et d'adaptation des mots-clés du CV (E4 - Section 4).

Ce module est indépendant de FastAPI, de la base de données et des quotas.
Il orchestre :
1. la normalisation sûre des entrées (`ProfilCV`, `NormalizedOffer`, matching éventuel) ;
2. la minimisation et la pseudonymisation des données personnelles avant envoi au LLM ;
3. l'appel borné à `llm_client.generer_json()` ;
4. la validation anti-hallucination déterministe (`controles_documents.py`) avec au plus
   une tentative de correction sémantique, sinon rejet (`ErreurHallucinationDocument`).
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from collections.abc import Mapping
from typing import Any, Optional

from app.schemas.cv import ProfilCV
from app.schemas.documents import (
    AdaptationCV,
    LettreMotivationGeneree,
    MetadonneesLLM,
    ResultatGenerationDocument,
)
from app.services.controles_documents import (
    ErreurHallucinationDocument,
    calculer_competences_matching_reel,
    competence_equivalente,
    competences_reelles_profil,
    valider_et_corriger_adaptation,
    valider_lettre_motivation,
)
from app.services.llm_client import ResultatLLM, charger_prompt, generer_json
from app.services.pseudonymisation import (
    EMAIL as _RE_EMAIL,
    LIEN as _RE_LIEN,
    TELEPHONE as _RE_TELEPHONE,
    _est_telephone,
    restaurer,
)

journal = logging.getLogger(__name__)

TEMPERATURE_MAX_LETTRE = 0.3
MAX_CORRECTIONS_SEMANTIQUES = 1


def _extraire_profil_cv(profil: Any) -> ProfilCV:
    """Convertit ProfilCV, ParsedCVSchema, ORM Profil ou dict en une copie ProfilCV validée."""
    if isinstance(profil, ProfilCV):
        return ProfilCV.model_validate(profil.model_dump())
    if isinstance(profil, Mapping):
        if "profil" in profil and isinstance(profil["profil"], (Mapping, ProfilCV)):
            contenu = profil["profil"]
            return _extraire_profil_cv(contenu)
        return ProfilCV.model_validate(dict(profil))
    contenu_attr = getattr(profil, "profil", None)
    if contenu_attr is not None:
        return _extraire_profil_cv(contenu_attr)
    raise ValueError("Profil invalide : un ProfilCV (ou objet contenant `profil`) est requis.")


def _normaliser_offre(offre: Any) -> dict[str, Any]:
    """Normalise une offre (NormalizedOffer, ORM Offre ou dict) en dictionnaire homogène."""
    if offre is None:
        raise ValueError("Une offre d'emploi est requise.")

    def _lire(*noms: str, defaut: Any = None) -> Any:
        for nom in noms:
            val = offre.get(nom) if isinstance(offre, Mapping) else getattr(offre, nom, None)
            if val not in (None, "", [], {}):
                return val
        return defaut

    comp_raw = _lire("competences_exigees", "competences_demandees", defaut=[])
    souhaitees_raw = _lire("competences_souhaitees", defaut=[])
    if isinstance(comp_raw, Mapping):
        exigees = [c for c in (comp_raw.get("exigees") or []) if isinstance(c, str) and c.strip()]
        if not souhaitees_raw:
            souhaitees_raw = comp_raw.get("souhaitees") or []
    elif isinstance(comp_raw, list):
        exigees = [c for c in comp_raw if isinstance(c, str) and c.strip()]
    else:
        exigees = []

    souhaitees = [
        c for c in (souhaitees_raw if isinstance(souhaitees_raw, list) else [])
        if isinstance(c, str) and c.strip()
    ]

    titre = _lire("titre_poste", "titre")
    entreprise = _lire("nom_entreprise", "entreprise")
    description = _lire("description_texte", "description", defaut="")
    if not titre or not entreprise:
        raise ValueError("L'offre doit contenir au moins un titre et un nom d'entreprise.")

    return {
        "titre_poste": str(titre).strip(),
        "nom_entreprise": str(entreprise).strip(),
        "secteur": _lire("secteur"),
        "ville": _lire("ville"),
        "mode_travail": _lire("mode_travail"),
        "type_contrat": _lire("type_contrat"),
        "description_texte": str(description).strip(),
        "competences_exigees": exigees,
        "competences_souhaitees": souhaitees,
        "niveau_experience": _lire("niveau_experience", "experience_demandee"),
        "annees_experience_min": _lire("annees_experience_min"),
        "formation_demandee": _lire("formation_demandee"),
        "langues_exigees": _lire("langues_exigees", defaut=[]),
    }


def _masquer_texte_libre(
    texte: str,
    table: dict[str, str],
    inverses: dict[tuple[str, str], str],
    noms_connus: tuple[str, ...],
) -> str:
    """Masque e-mails, liens, téléphones et noms connus sans heuristique d'en-tête."""
    from app.services.controles_profil import normaliser

    def marque(categorie: str, valeur: str) -> str:
        cle = (categorie, normaliser(valeur).strip())
        if cle not in inverses:
            n = sum(1 for c, _ in inverses if c == categorie) + 1
            etiquette = f"[{categorie}]" if n == 1 else f"[{categorie}_{n}]"
            inverses[cle] = etiquette
            table[etiquette] = valeur
        return inverses[cle]

    texte = _RE_EMAIL.sub(lambda m: marque("EMAIL", m.group()), texte)
    texte = _RE_LIEN.sub(lambda m: marque("LIEN", m.group()), texte)
    texte = _RE_TELEPHONE.sub(
        lambda m: marque("TELEPHONE", m.group()) if _est_telephone(m.group()) else m.group(),
        texte,
    )
    for nom in sorted(set(noms_connus), key=len, reverse=True):
        mots = nom.split()
        ordres = {tuple(mots), tuple(reversed(mots))} if len(mots) == 2 else {tuple(mots)}
        for ordre in ordres:
            motif = r"(?<!\w)" + r"[\s,]+".join(re.escape(m) for m in ordre) + r"(?!\w)"
            texte = re.sub(motif, lambda _m, nom=nom: marque("NOM", nom), texte, flags=re.I)
    return texte


def _masquer_structure(
    valeur: Any,
    table: dict[str, str],
    inverses: dict[tuple[str, str], str],
    noms_connus: tuple[str, ...],
) -> Any:
    """Masque récursivement les PII dans les champs texte sans toucher aux noms d'entreprises/outils."""
    if isinstance(valeur, str):
        return _masquer_texte_libre(valeur, table, inverses, noms_connus)
    if isinstance(valeur, list):
        return [_masquer_structure(v, table, inverses, noms_connus) for v in valeur]
    if isinstance(valeur, dict):
        return {k: _masquer_structure(v, table, inverses, noms_connus) for k, v in valeur.items()}
    return valeur


def _preparer_donnees_pour_llm(
    profil: ProfilCV,
    offre_norm: dict[str, Any],
    communes: list[str],
    manquantes: list[str],
) -> tuple[dict[str, Any], dict[str, Any], list[str], list[str], dict[str, str]]:
    """Retire `identite` du profil et pseudonymise toutes les données injectées dans le prompt."""
    noms_connus = tuple(
        n for n in [profil.identite.nom_complet if profil.identite else None] if n and n.strip()
    )
    profil_sans_id = copy.deepcopy(profil.model_dump())
    profil_sans_id.pop("identite", None)
    profil_sans_id.pop("schema_version", None)

    table_pii: dict[str, str] = {}
    inverses: dict[tuple[str, str], str] = {}
    profil_masque = _masquer_structure(profil_sans_id, table_pii, inverses, noms_connus)
    offre_masquee = _masquer_structure(copy.deepcopy(offre_norm), table_pii, inverses, noms_connus)
    communes_masquees = _masquer_structure(list(communes), table_pii, inverses, noms_connus)
    manquantes_masquees = _masquer_structure(list(manquantes), table_pii, inverses, noms_connus)
    journal.info("Génération document : %d marque(s) PII masquée(s) avant envoi", len(table_pii))
    return profil_masque, offre_masquee, communes_masquees, manquantes_masquees, table_pii


def _verifier_matching_et_extraire(
    profil: ProfilCV,
    offre_norm: dict[str, Any],
    matching: Any,
) -> tuple[list[str], list[str], list[str]]:
    """Calcule les compétences réelles et signale les incohérences éventuelles d'un matching fourni."""
    communes_reelles, manquantes_reelles = calculer_competences_matching_reel(profil, offre_norm)
    avertissements: list[str] = []

    if matching is None:
        return communes_reelles, manquantes_reelles, avertissements

    if isinstance(matching, Mapping):
        details = matching.get("details") if isinstance(matching.get("details"), Mapping) else matching
    else:
        details = getattr(matching, "details", None) or matching

    communes_ext = (
        details.get("competences_communes")
        if isinstance(details, Mapping)
        else getattr(details, "competences_communes", None)
    )
    if isinstance(communes_ext, list):
        reelles = competences_reelles_profil(profil)
        incoherentes = [
            c for c in communes_ext
            if isinstance(c, str) and not any(competence_equivalente(c, r) for r in reelles)
        ]
        if incoherentes:
            avertissements.append(
                "Le matching fourni contenait des compétences absentes du profil actuel ; elles ont été ignorées."
            )

    return communes_reelles, manquantes_reelles, avertissements


def _assembler_texte_lettre(lettre: LettreMotivationGeneree, langue: str = "fr") -> str:
    """Assemble la lettre structurée en texte lisible prêt à prévisualiser/éditer."""
    prefixe_objet = "Subject:" if langue == "en" else "Objet :"
    parties = [
        f"{prefixe_objet} {lettre.objet.strip()}",
        lettre.salutation.strip(),
        *[p.strip() for p in lettre.corps if p.strip()],
        lettre.formule_politesse.strip(),
    ]
    return "\n\n".join(parties)


def _construire_metadonnees(
    resultats: list[ResultatLLM],
    corrections_semantiques: int,
) -> MetadonneesLLM:
    dernier = resultats[-1]
    tokens_p = sum(r.tokens_prompt for r in resultats if r.tokens_prompt is not None)
    tokens_g = sum(r.tokens_generes for r in resultats if r.tokens_generes is not None)
    a_tokens_p = any(r.tokens_prompt is not None for r in resultats)
    a_tokens_g = any(r.tokens_generes is not None for r in resultats)
    couts = [r.cout_estime_usd for r in resultats]
    cout_total = round(sum(c for c in couts if c is not None), 8) if all(
        c is not None for c in couts
    ) else None
    return MetadonneesLLM(
        fournisseur=dernier.fournisseur,
        modele=dernier.modele,
        duree_s=round(sum(r.duree_s for r in resultats), 2),
        duree_ms=sum(r.duree_ms for r in resultats),
        tentatives_generation=sum(r.cache_miss for r in resultats),
        tentatives_json=sum(r.tentatives for r in resultats),
        tentatives_correction_semantique=corrections_semantiques,
        requetes_http_totales=sum(r.requetes_http for r in resultats),
        tokens_prompt=tokens_p if a_tokens_p else None,
        tokens_generes=tokens_g if a_tokens_g else None,
        cache_hits=sum(r.cache_hit for r in resultats),
        cache_misses=sum(r.cache_miss for r in resultats),
        cout_estime_usd=cout_total,
    )


def generer_lettre_motivation(
    profil: Any,
    offre: Any,
    *,
    langue: str = "fr",
    matching: Any = None,
    temperature: float = 0.25,
    diagnostic: bool = False,
) -> ResultatGenerationDocument:
    """Génère une lettre de motivation personnalisée et contrôlée contre les hallucinations."""
    if not (0.0 <= temperature <= TEMPERATURE_MAX_LETTRE):
        raise ValueError(
            f"La température pour la lettre doit être comprise entre 0.0 et {TEMPERATURE_MAX_LETTRE}."
        )
    langue_norm = (langue or "fr").strip().lower()
    if langue_norm not in ("fr", "en"):
        raise ValueError("Langue non supportée : utiliser 'fr' ou 'en'.")

    profil_cv = _extraire_profil_cv(profil)
    offre_norm = _normaliser_offre(offre)
    communes, manquantes, avertissements = _verifier_matching_et_extraire(profil_cv, offre_norm, matching)
    profil_masque, offre_masquee, communes_masquees, manquantes_masquees, table_pii = _preparer_donnees_pour_llm(
        profil_cv, offre_norm, communes, manquantes
    )

    instructions_base = charger_prompt("lettre_v1")
    variables = {
        "{{LANGUE_LETTRE}}": "français" if langue_norm == "fr" else "anglais",
        "{{PROFIL_JSON}}": json.dumps(profil_masque, ensure_ascii=False, separators=(",", ":")),
        "{{OFFRE_JSON}}": json.dumps(offre_masquee, ensure_ascii=False, separators=(",", ":")),
        "{{COMPETENCES_COMMUNES}}": json.dumps(communes_masquees, ensure_ascii=False, separators=(",", ":")),
        "{{COMPETENCES_MANQUANTES}}": json.dumps(manquantes_masquees, ensure_ascii=False, separators=(",", ":")),
    }

    resultats_llm: list[ResultatLLM] = []
    instructions = instructions_base
    erreurs_semantiques: list[str] = []
    lettre_validee: Optional[LettreMotivationGeneree] = None
    corrections: list[dict[str, str]] = []
    avert_ctrl: list[str] = []

    diagnostic_actif = diagnostic and os.environ.get("APP_ENV", "prod").strip().lower() in ("dev", "demo")
    details_diag: Optional[list[dict[str, Any]]] = [] if diagnostic_actif else None

    for essai in range(MAX_CORRECTIONS_SEMANTIQUES + 1):
        if details_diag is not None:
            details_diag.clear()
        res_llm = generer_json(
            instructions,
            "",
            LettreMotivationGeneree,
            controles=False,
            pseudonymiser=False,
            variables=variables,
            temperature=temperature,
            tache="document",
        )
        resultats_llm.append(res_llm)
        objet_restaure = LettreMotivationGeneree.model_validate(
            restaurer(res_llm.objet.model_dump(), table_pii)
        )
        lettre_validee, corrections, avert_ctrl, erreurs_semantiques = valider_lettre_motivation(
            objet_restaure,
            profil_cv,
            offre_norm,
            langue=langue_norm,
            diagnostic_out=details_diag,
        )
        if not erreurs_semantiques:
            break
        if essai < MAX_CORRECTIONS_SEMANTIQUES:
            resume_erreurs = "\n".join(f"- {e}" for e in erreurs_semantiques[:6])
            instructions = (
                f"{instructions_base}\n\n"
                "CORRECTION OBLIGATOIRE SUITE À DES ERREURS FACTUELLES DÉTECTÉES :\n"
                f"{resume_erreurs}\n"
                "Corrige strictement ces points sans inventer aucun fait."
            )

    if erreurs_semantiques or lettre_validee is None:
        journal.warning(
            "Génération lettre_motivation rejetée (%d erreur(s)) : %s",
            len(erreurs_semantiques),
            "; ".join(erreurs_semantiques[:6]),
        )
        raise ErreurHallucinationDocument(
            "La lettre générée contient des affirmations non vérifiables dans le profil ou l'offre.",
            raisons=erreurs_semantiques,
            details_diagnostic=details_diag,
        )

    return ResultatGenerationDocument(
        type_document="lettre_motivation",
        contenu=lettre_validee,
        texte_final=_assembler_texte_lettre(lettre_validee, langue=langue_norm),
        valide=True,
        avertissements=avertissements + avert_ctrl,
        corrections=corrections,
        metadonnees_llm=_construire_metadonnees(resultats_llm, len(resultats_llm) - 1),
    )


def adapter_mots_cles_cv(
    profil: Any,
    offre: Any,
    *,
    matching: Any = None,
) -> ResultatGenerationDocument:
    """Adapte et réordonne les mots-clés du CV à une offre sans inventer ni déplacer de catégorie."""
    profil_cv = _extraire_profil_cv(profil)
    offre_norm = _normaliser_offre(offre)
    communes, manquantes, avertissements = _verifier_matching_et_extraire(profil_cv, offre_norm, matching)
    profil_masque, offre_masquee, communes_masquees, manquantes_masquees, table_pii = _preparer_donnees_pour_llm(
        profil_cv, offre_norm, communes, manquantes
    )

    instructions_base = charger_prompt("adaptation_cv_v1")
    variables = {
        "{{PROFIL_JSON}}": json.dumps(profil_masque, ensure_ascii=False, separators=(",", ":")),
        "{{OFFRE_JSON}}": json.dumps(offre_masquee, ensure_ascii=False, separators=(",", ":")),
        "{{COMPETENCES_COMMUNES}}": json.dumps(communes_masquees, ensure_ascii=False, separators=(",", ":")),
        "{{COMPETENCES_MANQUANTES}}": json.dumps(manquantes_masquees, ensure_ascii=False, separators=(",", ":")),
    }

    resultats_llm: list[ResultatLLM] = []
    instructions = instructions_base
    erreurs_semantiques: list[str] = []
    adaptation_validee: Optional[AdaptationCV] = None
    corrections: list[dict[str, str]] = []
    avert_ctrl: list[str] = []

    for essai in range(MAX_CORRECTIONS_SEMANTIQUES + 1):
        res_llm = generer_json(
            instructions,
            "",
            AdaptationCV,
            controles=False,
            pseudonymiser=False,
            variables=variables,
            temperature=0.0,
            tache="document",
        )
        resultats_llm.append(res_llm)
        objet_restaure = AdaptationCV.model_validate(
            restaurer(res_llm.objet.model_dump(), table_pii)
        )
        adaptation_validee, corrections, avert_ctrl, erreurs_semantiques = valider_et_corriger_adaptation(
            objet_restaure, profil_cv, offre_norm
        )
        if not erreurs_semantiques:
            break
        if essai < MAX_CORRECTIONS_SEMANTIQUES:
            resume_erreurs = "\n".join(f"- {e}" for e in erreurs_semantiques[:6])
            instructions = (
                f"{instructions_base}\n\n"
                "CORRECTION OBLIGATOIRE SUITE À DES ERREURS DÉTECTÉES :\n"
                f"{resume_erreurs}\n"
                "Conserve strictement les compétences originales par catégorie sans ajout ni déplacement."
            )

    if erreurs_semantiques or adaptation_validee is None:
        journal.warning(
            "Génération adaptation_cv rejetée (%d erreur(s)) : %s",
            len(erreurs_semantiques),
            "; ".join(erreurs_semantiques[:6]),
        )
        raise ErreurHallucinationDocument(
            "L'adaptation des mots-clés contient des compétences ou sources non valides.",
            raisons=erreurs_semantiques,
        )

    return ResultatGenerationDocument(
        type_document="adaptation_cv",
        contenu=adaptation_validee,
        texte_final=None,
        valide=True,
        avertissements=avertissements + avert_ctrl,
        corrections=corrections,
        metadonnees_llm=_construire_metadonnees(resultats_llm, len(resultats_llm) - 1),
    )
