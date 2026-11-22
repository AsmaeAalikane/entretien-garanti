"""Pseudonymisation du texte d'un CV avant tout appel à un LLM (rôle E4, version 1.0).

À quoi sert ce module : le fournisseur du LLM (Gemini comme Ollama) ne reçoit jamais le nom,
l'e-mail, le téléphone ni les liens personnels du candidat. Ils sont remplacés par des marques :
[NOM], [EMAIL], [TELEPHONE], [LIEN] ; une deuxième valeur différente reçoit un numéro ([EMAIL_2]).

- ``masquer(texte, noms_connus)`` renvoie le texte masqué et la table « marque -> valeur » ;
- ``restaurer(valeur, table)`` remet les vraies valeurs dans la réponse du LLM, sur notre machine.

La table reste en mémoire : elle n'est jamais envoyée au LLM ni écrite dans les journaux.

Nom : ``noms_connus`` (ex. le nom du compte, donné par E1) est la source sûre. Sinon, le nom
est cherché en tête du CV : premier segment de la première ligne, 2 à 4 mots sans chiffre ni
mot de métier ; s'il y a un e-mail, un des mots doit y figurer.
Limites : un nom écrit seulement plus loin dans le CV, ou un prénom seul, n'est pas masqué ;
l'adresse postale n'est pas détectée (la ville reste visible : elle sert au matching).
Documentation : docs/ia/llm-client.md.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from app.services.controles_profil import normaliser

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LIEN = re.compile(r"(?:https?://|www\.)\S+|\b(?:[\w-]+\.)*(?:linkedin|github|gitlab|behance)\.com/\S*", re.I)
TELEPHONE = re.compile(r"\+?\d[\d .\-()]{6,}\d")
CHIFFRES_MIN_TELEPHONE = 9  # « 2010-2015 » (8 chiffres) reste une période, pas un téléphone

# Mots qui montrent qu'une ligne d'en-tête est un titre, pas un nom (texte normalisé).
MOTS_NON_NOM = frozenset("""
curriculum vitae cv profil profile resume data scientist engineer ingenieur ingenieure developpeur
developpeuse developer analyst analyste stagiaire etudiant etudiante student master licence junior
senior manager consultant consultante chef responsable technicien technicienne assistant assistante
""".split())


def _est_telephone(texte: str) -> bool:
    return sum(c.isdigit() for c in texte) >= CHIFFRES_MIN_TELEPHONE


def _nom_en_tete(texte: str, emails: list[str]) -> str | None:
    """Nom écrit en tête du CV, ou None (voir la règle dans l'en-tête du module)."""
    premiere = next((l for l in texte.splitlines() if l.strip()), "")
    segment = re.split(r"\s{2,}|[|—–,•]|\s-\s", premiere.strip())[0].strip()
    mots = segment.split()
    if not 2 <= len(mots) <= 4 or not all(re.fullmatch(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", m) for m in mots):
        return None
    normes = normaliser(segment).split()
    if any(m in MOTS_NON_NOM for m in normes):
        return None
    locales = {mot for e in emails for mot in normaliser(e.split("@")[0]).split()}
    if emails and not any(len(m) > 1 and m in locales for m in normes):
        return None
    return segment


def masquer(texte: str, noms_connus: Iterable[str] = ()) -> tuple[str, dict[str, str]]:
    """(texte masqué, table marque -> valeur d'origine). Le texte reçu n'est pas modifié."""
    table: dict[str, str] = {}
    vus: dict[tuple[str, str], str] = {}

    def marque(categorie: str, valeur: str) -> str:
        cle = (categorie, normaliser(valeur).strip())
        if cle not in vus:
            n = sum(1 for c, _ in vus if c == categorie) + 1
            vus[cle] = f"[{categorie}]" if n == 1 else f"[{categorie}_{n}]"
            table[vus[cle]] = valeur
        return vus[cle]

    emails = EMAIL.findall(texte)
    noms = [n.strip() for n in noms_connus if n and n.strip()]
    nom_detecte = _nom_en_tete(texte, emails)
    if nom_detecte:
        noms.append(nom_detecte)

    texte = EMAIL.sub(lambda m: marque("EMAIL", m.group()), texte)
    texte = LIEN.sub(lambda m: marque("LIEN", m.group()), texte)
    texte = TELEPHONE.sub(lambda m: marque("TELEPHONE", m.group()) if _est_telephone(m.group()) else m.group(),
                          texte)
    for nom in sorted(set(noms), key=len, reverse=True):
        mots = nom.split()
        ordres = {tuple(mots), tuple(reversed(mots))} if len(mots) == 2 else {tuple(mots)}
        for ordre in ordres:
            motif = r"(?<!\w)" + r"[\s,]+".join(re.escape(m) for m in ordre) + r"(?!\w)"
            texte = re.sub(motif, lambda m, nom=nom: marque("NOM", nom), texte, flags=re.I)
    return texte, table


def restaurer(valeur: Any, table: dict[str, str]) -> Any:
    """Copie de ``valeur`` (textes, listes, dictionnaires) où chaque marque redevient sa valeur."""
    if not table:
        return valeur
    if isinstance(valeur, str):
        for marque_, origine in table.items():
            valeur = valeur.replace(marque_, origine)
        return valeur
    if isinstance(valeur, list):
        return [restaurer(v, table) for v in valeur]
    if isinstance(valeur, dict):
        return {k: restaurer(v, table) for k, v in valeur.items()}
    return valeur
