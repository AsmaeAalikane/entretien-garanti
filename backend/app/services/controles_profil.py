"""Contrôles déterministes d'un ProfilCV extrait par le LLM.

À quoi sert ce module : corriger, sans modèle, les inventions que le LLM fait
encore et que le contrôle automatique du benchmark ne voit pas :
- valeurs vides : "" devient null, éléments vides retirés des listes ;
- pays non écrit en mot entier dans le CV (« marocaine » ne valide pas « Maroc ») ;
  pays manquant : recopié s'il est écrit sur la ligne de la ville (« Lyon, France ») ;
- titre qui est une phrase de recherche (« Recherche un stage ») ;
- mention qui est un état (« terminé », « en cours »), pas une appréciation ;
- type de contrat non écrit dans le CV ;
- niveau de langue non écrit (« courant » converti en B2, etc.) ;
- niveau de diplôme déduit (il est recalculé depuis l'intitulé, avec une table) ;
- compétence absente du texte du CV.

Règles :
- le profil reçu n'est jamais modifié : une copie corrigée est renvoyée ;
- la liste des corrections contient seulement le chemin du champ et la nature
  de la correction, jamais le texte du CV ni une valeur personnelle ;
- seuls les champs ci-dessus sont touchés.

Limite connue : les vérifications portent sur tout le texte du CV, pas sur le
bloc d'un poste ou d'une langue précise.

Documentation : docs/ia/schemas-json.md (table des diplômes) et docs/ia/llm-client.md.
"""

from __future__ import annotations

import re
import unicodedata

from app.schemas.cv import ProfilCV

# Mots du CV (FR/EN) qui justifient chaque type de contrat. « autre » n'est
# jamais vérifiable dans le texte : il est remis à null.
MOTS_CONTRAT = {
    "cdi": ("cdi", "permanent"),
    "cdd": ("cdd", "fixed term"),
    "stage": ("stage", "internship"),
    "alternance": ("alternance", "apprenticeship"),
    "freelance": ("freelance",),
    "benevolat": ("benevolat", "volunteer"),
}

# Début d'un titre qui est en fait une phrase de recherche (texte normalisé).
DEBUTS_RECHERCHE = ("recherche", "a la recherche", "en recherche", "je", "looking for", "seeking")

# Mentions qui décrivent un état, pas une appréciation (texte normalisé).
ETATS_NON_MENTION = ("termine", "terminee", "en cours", "obtenu", "obtenue", "valide", "validee",
                     "completed", "in progress", "ongoing")

# Noms de pays reconnus sur la ligne de la ville (FR et EN, comparés sans accents).
# Un pays absent de cette liste n'est jamais rempli : il reste null. Les noms qui sont
# aussi des prénoms courants (Jordan, Chad, Maurice) sont exclus.
PAYS_CONNUS = tuple(p.strip() for p in """
Maroc, Morocco, Algérie, Algeria, Tunisie, Tunisia, Libye, Libya, Égypte, Egypt, Mauritanie,
Mauritania, Sénégal, Senegal, Mali, Niger, Tchad, Cameroun, Cameroon, Gabon, Congo, Bénin,
Benin, Togo, Ghana, Nigeria, Burkina Faso, Côte d'Ivoire, Ivory Coast, Guinée, Guinea, Madagascar,
Mauritius, Rwanda, Kenya, Éthiopie, Ethiopia, Afrique du Sud, South Africa,
France, Belgique, Belgium, Suisse, Switzerland, Luxembourg, Monaco, Allemagne, Germany, Autriche,
Austria, Espagne, Spain, Portugal, Italie, Italy, Pays-Bas, Netherlands, Irlande, Ireland,
Royaume-Uni, United Kingdom, UK, Angleterre, England, Écosse, Scotland, Danemark, Denmark, Suède,
Sweden, Norvège, Norway, Finlande, Finland, Pologne, Poland, Tchéquie, Czechia, Hongrie, Hungary,
Roumanie, Romania, Bulgarie, Bulgaria, Grèce, Greece, Croatie, Croatia, Serbie, Serbia, Ukraine,
Russie, Russia, Turquie, Turkey, Chypre, Cyprus, Malte, Malta,
Canada, États-Unis, United States, USA, Mexique, Mexico, Brésil, Brazil, Argentine, Argentina,
Chili, Chile, Colombie, Colombia, Pérou, Peru,
Arabie saoudite, Saudi Arabia, Émirats arabes unis, United Arab Emirates, UAE, Qatar, Koweït,
Kuwait, Oman, Jordanie, Liban, Lebanon, Inde, India, Pakistan, Chine, China, Japon, Japan,
Corée du Sud, South Korea, Singapour, Singapore, Malaisie, Malaysia, Indonésie, Indonesia,
Vietnam, Thaïlande, Thailand, Australie, Australia, Nouvelle-Zélande, New Zealand
""".split(",") if p.strip())

# Mots qui annoncent une nationalité : un pays qui les suit n'est jamais utilisé.
MOTS_NATIONALITE = ("nationalite", "nationality", "citizenship")

# Mots du CV qui justifient le niveau de langue « natif ».
MOTS_NATIF = ("natif", "native", "langue maternelle")

# Table des diplômes : mot de l'intitulé (normalisé) -> niveau. Ordre = priorité.
TABLE_DIPLOMES = (
    (("doctorat", "phd"), "Doctorat"),
    (("ingenieur", "master", "msc", "mastere"), "Bac+5"),
    (("licence", "bachelor", "bsc", "ba"), "Bac+3"),
    (("dut", "bts", "deug"), "Bac+2"),
    (("baccalaureat", "bac"), "Bac"),
)

# Écriture d'un niveau de diplôme dans le texte (sur le texte en minuscules).
MOTIFS_NIVEAU_ECRIT = {
    "Bac": r"\bbac\b(?!\s*\+)|\bbaccalaur",
    "Bac+2": r"\bbac\s*\+\s*2\b",
    "Bac+3": r"\bbac\s*\+\s*3\b",
    "Bac+5": r"\bbac\s*\+\s*5\b",
    "Doctorat": r"\bdoctorat\b|\bph\.?\s?d\b",
}


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, ponctuation remplacée par des espaces, entouré d'espaces."""
    texte = unicodedata.normalize("NFKD", texte)
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return " " + re.sub(r"[^a-z0-9]+", " ", texte.lower()).strip() + " "


def _present(texte_normalise: str, valeur: str) -> bool:
    """Vrai si ``valeur`` apparaît en mots entiers dans le texte normalisé."""
    v = normaliser(valeur).strip()
    return bool(v) and f" {v} " in texte_normalise


def niveau_depuis_intitule(intitule: str | None) -> str | None:
    """Niveau déduit d'un intitulé de diplôme avec TABLE_DIPLOMES, sinon None."""
    if not intitule:
        return None
    mots = set(normaliser(intitule).split())
    for cles, niveau in TABLE_DIPLOMES:
        if mots.intersection(cles):
            return niveau
    return None


def pays_sur_ligne_ville(texte_cv: str, ville: str | None) -> str | None:
    """Pays écrit, tel quel, sur la première ligne du CV qui contient la ville.

    Seuls les noms de PAYS_CONNUS comptent, en mots entiers ; jamais après un mot
    de nationalité. Renvoie None si rien n'est trouvé.
    """
    if not ville or not normaliser(ville).strip():
        return None
    ligne = next((l for l in texte_cv.splitlines() if _present(normaliser(l), ville)), None)
    if ligne is None:
        return None
    # E-mails et liens masqués (même longueur) : « jordan.x@… » n'est pas un pays.
    ligne = re.sub(r"\S*(@|https?://|www\.|\.com|\.org|\.io|\.net)\S*",
                   lambda m: " " * len(m.group()), ligne)
    mots = list(re.finditer(r"[^\W_]+", ligne))
    normes = [normaliser(m.group()).strip() for m in mots]
    meilleur = None
    for nom in PAYS_CONNUS:
        cible = normaliser(nom).split()
        for i in range(len(normes) - len(cible) + 1):
            if normes[i:i + len(cible)] != cible:
                continue
            if any(n in MOTS_NATIONALITE for n in normes[max(0, i - 2):i]):
                continue
            debut, fin = mots[i].start(), mots[i + len(cible) - 1].end()
            if meilleur is None or fin - debut > meilleur[1] - meilleur[0]:
                meilleur = (debut, fin)
    return ligne[meilleur[0]:meilleur[1]] if meilleur else None


def _vide(valeur) -> bool:
    """Vrai si la valeur ne contient rien (les booléens seuls ne comptent pas)."""
    if valeur is None or valeur == [] or (isinstance(valeur, str) and not valeur.strip()):
        return True
    if isinstance(valeur, dict):
        return all(_vide(v) or isinstance(v, bool) for v in valeur.values())
    return False


def _nettoyer(valeur, chemin: str, noter):
    """Copie de ``valeur`` : "" -> None, éléments vides retirés des listes."""
    if isinstance(valeur, dict):
        return {k: _nettoyer(v, f"{chemin}.{k}" if chemin else k, noter) for k, v in valeur.items()}
    if isinstance(valeur, list):
        gardes = []
        for i, element in enumerate(valeur):
            if _vide(element):
                noter(f"{chemin}[{i}]", "élément vide retiré")
            else:
                gardes.append(_nettoyer(element, f"{chemin}[{i}]", noter))
        return gardes
    if isinstance(valeur, str) and not valeur.strip():
        noter(chemin, "chaîne vide remplacée par null")
        return None
    return valeur


def appliquer_controles(profil: ProfilCV, texte_cv: str) -> tuple[ProfilCV, list[dict]]:
    """Renvoie (copie corrigée du profil, liste des corrections).

    Chaque correction est un dict ``{"champ": ..., "correction": ...}`` sans valeur
    personnelle. Le profil reçu n'est pas modifié.
    """
    corrections: list[dict] = []
    texte_norm = normaliser(texte_cv)
    texte_min = texte_cv.lower()

    def noter(champ: str, correction: str) -> None:
        corrections.append({"champ": champ, "correction": correction})

    # 0. Nettoyage : nouvelle copie validée, le profil reçu n'est pas touché.
    copie = ProfilCV.model_validate(_nettoyer(profil.model_dump(), "", noter))

    # 1. Pays : conservé seulement s'il est écrit en mot entier dans le CV ;
    #    s'il manque, recopié depuis la ligne de la ville (jamais la nationalité).
    if copie.identite and copie.identite.pays and not _present(texte_norm, copie.identite.pays):
        copie.identite.pays = None
        noter("identite.pays", "remis à null : pays non écrit dans le CV")
    if copie.identite and not copie.identite.pays:
        trouve = pays_sur_ligne_ville(texte_cv, copie.identite.ville)
        if trouve:
            copie.identite.pays = trouve
            noter("identite.pays", "rempli : pays écrit sur la ligne de la ville")

    # 1 bis. Titre : une phrase de recherche n'est pas un titre.
    if copie.titre_profil and normaliser(copie.titre_profil).startswith(
            tuple(f" {d} " for d in DEBUTS_RECHERCHE)):
        copie.titre_profil = None
        noter("titre_profil", "remis à null : phrase de recherche, pas un titre")

    # 1 ter. Mention : un état (« terminé ») n'est pas une mention.
    for i, formation in enumerate(copie.formations):
        if formation.mention and normaliser(formation.mention).strip() in ETATS_NON_MENTION:
            formation.mention = None
            noter(f"formations[{i}].mention", "remise à null : état, pas une mention")

    # 2. Type de contrat : conservé seulement si un mot correspondant est écrit.
    for i, exp in enumerate(copie.experiences):
        contrat = exp.type_contrat
        if contrat and not any(_present(texte_norm, m) for m in MOTS_CONTRAT.get(contrat, ())):
            exp.type_contrat = None
            noter(f"experiences[{i}].type_contrat", "remis à null : type de contrat non écrit dans le CV")

    # 3. Niveau de langue : conservé seulement s'il est écrit.
    for i, langue in enumerate(copie.langues):
        niveau = langue.niveau
        if niveau is None:
            continue
        mots = MOTS_NATIF if niveau == "natif" else (niveau,)
        if not any(_present(texte_norm, m) for m in mots):
            langue.niveau = None
            noter(f"langues[{i}].niveau", "remis à null : niveau non écrit dans le CV")

    # 4. Niveau de diplôme : s'il n'est pas écrit, recalculé depuis l'intitulé.
    for i, formation in enumerate(copie.formations):
        niveau = formation.niveau
        motif = MOTIFS_NIVEAU_ECRIT.get(niveau or "")
        if niveau and motif and re.search(motif, texte_min):
            continue
        recalcule = niveau_depuis_intitule(formation.diplome)
        if recalcule != niveau:
            formation.niveau = recalcule
            noter(f"formations[{i}].niveau", "recalculé depuis l'intitulé (table des diplômes)")

    # 5. Compétences : retirées si absentes du texte du CV.
    if copie.competences is not None:
        for categorie in ("techniques", "outils", "transversales"):
            gardees = []
            for j, comp in enumerate(getattr(copie.competences, categorie)):
                if _present(texte_norm, comp):
                    gardees.append(comp)
                else:
                    noter(f"competences.{categorie}[{j}]", "retirée : absente du texte du CV")
            setattr(copie.competences, categorie, gardees)

    return copie, corrections
