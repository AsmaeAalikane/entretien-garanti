"""Matching CV / offres par similarité cosinus (rôle E4, version 1.0, sans modèle de langage).

Étapes :
1. ``texte_profil`` et ``texte_offre`` construisent les textes à comparer ; côté profil,
   ni nom, ni e-mail, ni téléphone, ni adresse ;
2. un modèle d'embedding (sentence-transformers) est chargé au premier besoin, une seule
   fois ; les vecteurs sont gardés en mémoire, la clé est l'empreinte du texte ;
3. le cosinus est ramené sur 0-100 par une règle linéaire (``score_depuis_cosinus``) ;
4. compétences communes et manquantes, ville et explication : calculées par le code seul,
   à partir des champs du profil et de l'offre.

Une offre peut être un objet (``NormalizedOffer``, ligne de la base) ou un dictionnaire
(sortie du collecteur), sous deux jeux de noms : ``NormalizedOffer`` et la table ``offres``
(``titre``, ``description``, ``competences_demandees``), voir ``CHAMPS_OFFRE``.
L'identifiant est ``id_offre`` (texte ou entier, recopié tel quel), sinon ``reference_externe``.
Le profil peut être un ``ProfilCV``, un texte, ou un CV stocké (enveloppe ``ParsedCVSchema``,
ligne ``Profil`` de la base, ou son dictionnaire) : voir ``_en_profil``.
Documentation : docs/ia/matching.md.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from collections.abc import Mapping
from typing import Any, Iterable, Optional, Union

from app.schemas.cv import ProfilCV
from app.schemas.matching import ResultatMatching
from app.services.controles_profil import normaliser
from app.services.pseudonymisation import masquer

journal = logging.getLogger(__name__)

MODELE = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Règle du score : cosinus <= COSINUS_BAS -> 0 ; cosinus >= COSINUS_HAUT -> 100 ;
# linéaire entre les deux. Bornes mesurées sur les CV et offres fictifs (docs/ia/matching.md).
COSINUS_BAS = 0.15
COSINUS_HAUT = 0.75

TAILLE_MAX_CACHE = 5000

MESSAGE_INSTALLATION = (
    "Le matching a besoin du paquet sentence-transformers. Installer d'abord PyTorch pour "
    "processeur : pip install torch --index-url https://download.pytorch.org/whl/cpu ; "
    "puis : pip install sentence-transformers"
)

# Variantes d'écriture d'une même compétence, sur la clé compacte (voir cle_competence).
ALIAS = {
    "sklearn": "scikitlearn",
    "postgres": "postgresql",
    "js": "javascript",
    "ts": "typescript",
    "node": "nodejs",
    "k8s": "kubernetes",
    "ml": "machinelearning",
    "apprentissageautomatique": "machinelearning",
    "ia": "intelligenceartificielle",
    "ai": "intelligenceartificielle",
    "artificialintelligence": "intelligenceartificielle",
    "nlp": "naturallanguageprocessing",
    "traitementdulangagenaturel": "naturallanguageprocessing",
    "msexcel": "excel",
    "microsoftexcel": "excel",
    "golang": "go",
}

# Noms que la normalisation écraserait (« C++ » deviendrait « c »).
_SYMBOLES = ((re.compile(r"c\+\+", re.I), " cpp "), (re.compile(r"c#", re.I), " csharp "),
             (re.compile(r"\.net\b", re.I), " dotnet "))

# Noms d'un même champ d'offre : NormalizedOffer (E5) d'abord, puis table « offres » (base).
CHAMPS_OFFRE = {
    "identifiant": ("id_offre", "reference_externe"),
    "titre": ("titre_poste", "titre"),
    "description": ("description_texte", "description"),
    "exigees": ("competences_exigees", "competences_demandees"),
    "souhaitees": ("competences_souhaitees",),
    "ville": ("ville",),
    "mode": ("mode_travail",),
}

# Valeurs de mode_travail qui signifient « à distance » : NormalizedOffer et collecteur (normalisées).
MODES_A_DISTANCE = ("teletravail", "remote")

_LONGUEUR_MAX_COMPETENCE = 5  # en mots


class MatchingIndisponible(RuntimeError):
    """Le paquet sentence-transformers n'est pas installé."""


_modele: Any = None
_cache: dict[str, Any] = {}
compteurs = {"calculs": 0}


# --- Textes à comparer ---------------------------------------------------------------

def _joindre(morceaux: Iterable[Optional[str]]) -> str:
    return ". ".join(m.strip() for m in morceaux if m and m.strip())


def _masquer(texte: str) -> str:
    """Texte libre sans nom, e-mail, lien ni téléphone (règles de ``pseudonymisation``)."""
    texte, table = masquer(texte)
    for marque in table:
        texte = texte.replace(marque, " ")
    return re.sub(r"[ \t]+", " ", texte).strip()


def _en_profil(profil: Any) -> Union[ProfilCV, str]:
    """Ramène le profil reçu à un ProfilCV ou à un texte.

    Accepte : ProfilCV ; texte ; CV stocké (ParsedCVSchema, ligne Profil de la base, ou
    dictionnaire avec ``profil`` et ``texte_brut_nettoye``) ; dictionnaire d'un ProfilCV.
    Un CV stocké sans profil (statut ECHEC) est remplacé par son texte nettoyé.
    Un dictionnaire qui n'est pas un ProfilCV valide lève ``ValidationError`` (jamais un score 0 muet).
    """
    if profil is None or isinstance(profil, (ProfilCV, str)):
        return profil or ""
    if isinstance(profil, Mapping):
        if not {"profil", "texte_brut_nettoye"} & profil.keys():
            return ProfilCV.model_validate(profil)
        contenu, texte = profil.get("profil"), profil.get("texte_brut_nettoye")
    else:
        contenu, texte = getattr(profil, "profil", None), getattr(profil, "texte_brut_nettoye", None)
    if isinstance(contenu, ProfilCV):
        return contenu
    if isinstance(contenu, Mapping):
        return ProfilCV.model_validate(contenu)
    return texte or ""


def _competences_profil(profil: ProfilCV) -> list[str]:
    """Compétences citées dans le profil : listes de compétences et technologies."""
    comp = profil.competences
    noms = [*(comp.techniques if comp else []), *(comp.outils if comp else []),
            *(comp.transversales if comp else [])]
    noms += [t for e in profil.experiences for t in e.technologies]
    noms += [t for p in profil.projets for t in p.technologies]
    return _dedoublonner(noms)


def texte_profil(profil: Any) -> str:
    """Texte du profil : titre, compétences, postes et technologies, formations, langues.

    Un texte (str) est accepté tel quel, après retrait du nom, des e-mails, liens et téléphones.
    Formes de profil acceptées : voir ``_en_profil``.
    """
    profil = _en_profil(profil)
    if isinstance(profil, str):
        return _masquer(profil)
    postes = [_joindre([e.poste, ", ".join(e.technologies)]) for e in profil.experiences]
    formations = [_joindre([f.diplome, f.domaine if f.domaine and f.domaine not in (f.diplome or "")
                            else None]) for f in profil.formations]
    langues = ", ".join(l.langue for l in profil.langues if l.langue)
    return _joindre([profil.titre_profil, ", ".join(_competences_profil(profil)), *postes,
                     *formations, langues])


def _champ(offre: Any, cle: str) -> Any:
    """Première valeur non vide parmi les noms possibles du champ (voir CHAMPS_OFFRE)."""
    for nom in CHAMPS_OFFRE[cle]:
        valeur = offre.get(nom) if isinstance(offre, Mapping) else getattr(offre, nom, None)
        if valeur not in (None, "", [], {}):
            return valeur
    return None


def _texte(offre: Any, cle: str) -> str:
    valeur = _champ(offre, cle)
    return valeur.strip() if isinstance(valeur, str) else ""


def _liste(offre: Any, cle: str) -> list[str]:
    """Liste de compétences ; un objet JSON (colonne JSONB) est aplati : ses listes et ses textes."""
    valeur = _champ(offre, cle) or []
    if isinstance(valeur, dict):
        valeur = [x for v in valeur.values() for x in (v if isinstance(v, list) else [v])]
    return [c for c in valeur if isinstance(c, str) and c.strip()]


def texte_offre(offre: Any) -> str:
    """Texte de l'offre : titre, description, compétences exigées et souhaitées (voir CHAMPS_OFFRE)."""
    return _joindre([_texte(offre, "titre"), _texte(offre, "description"),
                     ", ".join(_liste(offre, "exigees")), ", ".join(_liste(offre, "souhaitees"))])


# --- Comparaison des compétences (100 % par le code) -----------------------------------

def _mots(texte: str) -> list[str]:
    for motif, remplacement in _SYMBOLES:
        texte = motif.sub(remplacement, texte)
    return normaliser(texte).split()


def _cle(mots: list[str]) -> str:
    if len(mots) > 1 and mots[0] == "apache":
        mots = mots[1:]
    cle = "".join(mots)
    return ALIAS.get(cle, cle)


def cle_competence(nom: str) -> str:
    """Clé de comparaison : minuscules, sans accents ni ponctuation ni espaces, variantes unifiées.

    « Scikit-learn », « scikit learn » et « sklearn » ont la même clé ; « Apache Airflow » = « Airflow ».
    """
    return _cle(_mots(nom))


def _cles_texte(texte: str) -> set[str]:
    """Clés de toutes les suites de 1 à 5 mots du texte."""
    mots = _mots(texte)
    return {_cle(mots[i:i + n]) for n in range(1, _LONGUEUR_MAX_COMPETENCE + 1)
            for i in range(len(mots) - n + 1)}


def _dedoublonner(noms: Iterable[str]) -> list[str]:
    vus, gardes = set(), []
    for nom in noms:
        cle = cle_competence(nom)
        if cle and cle not in vus:
            vus.add(cle)
            gardes.append(nom.strip())
    return gardes


def _repartir(noms: list[str], cles: set[str]) -> tuple[list[str], list[str]]:
    """(présentes, absentes) : noms dont la clé est, ou n'est pas, dans ``cles``."""
    noms = _dedoublonner(noms)
    return ([n for n in noms if cle_competence(n) in cles],
            [n for n in noms if cle_competence(n) not in cles])


def _ville_correspond(profil: Union[ProfilCV, str], offre: Any) -> Optional[bool]:
    """Vrai/faux si la ville de l'offre et celle du profil sont connues, sinon None."""
    ville = _texte(offre, "ville")
    if not ville or not cle_competence(ville):
        return None
    if isinstance(profil, str):
        return True if cle_competence(ville) in _cles_texte(profil) else None
    lieux = _joindre([profil.identite.ville if profil.identite else None,
                      profil.informations_pratiques.mobilite if profil.informations_pratiques else None])
    if not lieux:
        return None
    return cle_competence(ville) in _cles_texte(lieux)


# --- Embeddings et score ----------------------------------------------------------------

def _charger_modele() -> Any:
    """Charge le modèle une seule fois, au premier besoin."""
    global _modele
    if _modele is None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as erreur:
            raise MatchingIndisponible(MESSAGE_INSTALLATION) from erreur
        debut = time.perf_counter()
        _modele = SentenceTransformer(MODELE, device="cpu")
        journal.info("modèle d'embedding chargé en %.1f s", time.perf_counter() - debut)
    return _modele


def _vecteurs(textes: list[str]) -> list[Any]:
    """Vecteurs normalisés des textes ; seuls les textes absents du cache sont calculés."""
    cles = [hashlib.sha256(f"{MODELE}\n{t}".encode("utf-8")).hexdigest() for t in textes]
    a_calculer = {c: t for c, t in zip(cles, textes) if c not in _cache}
    nouveaux: dict[str, Any] = {}
    if a_calculer:
        vecteurs = _charger_modele().encode(list(a_calculer.values()), normalize_embeddings=True,
                                            convert_to_numpy=True, show_progress_bar=False)
        nouveaux = dict(zip(a_calculer, vecteurs))
        compteurs["calculs"] += len(nouveaux)
    resultat = [nouveaux[c] if c in nouveaux else _cache[c] for c in cles]
    for cle, vecteur in nouveaux.items():
        if len(_cache) >= TAILLE_MAX_CACHE:
            _cache.pop(next(iter(_cache)))
        _cache[cle] = vecteur
    return resultat


def vider_cache() -> None:
    """Vide le cache des vecteurs (le modèle reste chargé)."""
    _cache.clear()


def score_depuis_cosinus(cosinus: float) -> int:
    """Score entier 0-100 : linéaire entre COSINUS_BAS (0) et COSINUS_HAUT (100), borné."""
    part = (cosinus - COSINUS_BAS) / (COSINUS_HAUT - COSINUS_BAS)
    return int(round(100 * min(1.0, max(0.0, part))))


# --- Explication par gabarit ------------------------------------------------------------

def _explication(offre: Any, score: int, communes: list[str], manquantes: list[str],
                 souhaitees: list[str], depuis_description: bool, ville_ok: Optional[bool]) -> str:
    niveau = "élevée" if score >= 70 else "moyenne" if score >= 40 else "faible"
    titre = _texte(offre, "titre")
    phrases = [f"Compatibilité {niveau} : {score}/100 avec l'offre « {titre} »." if titre
               else f"Compatibilité {niveau} : {score}/100 avec cette offre."]
    exigees = len(communes) + len(manquantes)
    if depuis_description:
        phrases.append("L'offre ne liste pas de compétences exigées ; sa description cite ces "
                       f"compétences de votre profil : {', '.join(communes)}." if communes else
                       "L'offre ne liste pas de compétences exigées : le score repose seulement "
                       "sur la proximité des textes.")
    elif communes:
        phrases.append(f"Compétences exigées présentes dans votre profil : {len(communes)} sur "
                       f"{exigees} ({', '.join(communes)}).")
    else:
        phrases.append(f"Aucune des {exigees} compétences exigées n'apparaît dans votre profil.")
    if manquantes:
        phrases.append(f"Compétences exigées absentes de votre profil : {', '.join(manquantes)}.")
    if souhaitees:
        phrases.append(f"Compétences souhaitées que vous avez : {', '.join(souhaitees)}.")
    ville = _texte(offre, "ville")
    if ville_ok is True:
        phrases.append(f"Le poste est à {ville}, ce qui correspond à votre ville ou à votre mobilité.")
    elif ville_ok is False:
        phrases.append(f"Le poste est à {ville}, hors de votre ville et de votre mobilité.")
    if normaliser(_texte(offre, "mode")).strip() in MODES_A_DISTANCE:
        phrases.append("Le poste est en télétravail.")
    return " ".join(phrases)


def _resultat_vide(offre: Any, explication: str) -> ResultatMatching:
    return ResultatMatching(offre_id=_champ(offre, "identifiant"), score=0, cosinus=None,
                            explication=explication)


# --- Point d'entrée ------------------------------------------------------------------------

def calculer_matching(profil: Any, offres: Iterable[Any]) -> list[ResultatMatching]:
    """Compare un profil à des offres ; renvoie les résultats triés par score décroissant.

    ``profil`` : ProfilCV, texte ou CV stocké (voir ``_en_profil``).
    Une offre sans texte exploitable reçoit un score 0 et une explication, jamais une erreur.
    Lève ``MatchingIndisponible`` si sentence-transformers n'est pas installé.
    """
    debut = time.perf_counter()
    profil = _en_profil(profil)
    offres = list(offres)
    texte_p = texte_profil(profil)
    if not texte_p:
        return [_resultat_vide(o, "Votre profil ne contient pas assez d'informations pour être "
                                  "comparé aux offres.") for o in offres]

    textes_o = [texte_offre(o) for o in offres]
    avec_texte = [i for i, t in enumerate(textes_o) if t]
    vecteurs = _vecteurs([texte_p] + [textes_o[i] for i in avec_texte])
    cosinus = {i: float(vecteurs[0] @ v) for i, v in zip(avec_texte, vecteurs[1:])}

    cles_profil = _cles_texte(texte_p)
    noms_profil = [] if isinstance(profil, str) else _competences_profil(profil)
    resultats = []
    for i, offre in enumerate(offres):
        if i not in cosinus:
            resultats.append(_resultat_vide(offre, "Cette offre n'a ni titre, ni description, ni "
                                                   "compétences : elle n'a pas pu être comparée."))
            continue
        exigees = _liste(offre, "exigees")
        if exigees:
            communes, manquantes = _repartir(exigees, cles_profil)
        else:
            communes, manquantes = _repartir(noms_profil, _cles_texte(_texte(offre, "description")))[0], []
        souhaitees = _repartir(_liste(offre, "souhaitees"), cles_profil)[0]
        ville_ok = _ville_correspond(profil, offre)
        score = score_depuis_cosinus(cosinus[i])
        resultats.append(ResultatMatching(
            offre_id=_champ(offre, "identifiant"), score=score, cosinus=round(cosinus[i], 4),
            competences_communes=communes, competences_manquantes=manquantes,
            competences_souhaitees_communes=souhaitees, ville_correspond=ville_ok,
            explication=_explication(offre, score, communes, manquantes, souhaitees,
                                     not exigees, ville_ok)))

    resultats.sort(key=lambda r: (r.score, r.cosinus if r.cosinus is not None else -1.0), reverse=True)
    journal.info("matching : %d offres comparées, %d sans texte, %.2f s",
                 len(avec_texte), len(offres) - len(avec_texte), time.perf_counter() - debut)
    return resultats
