#!/usr/bin/env python3
"""Vérifications du schéma ProfilCV (sans modèle, sans pytest).

À quoi sert ce script : prouver que le schéma Pydantic accepte le JSON
d'exemple, rejette les JSON invalides, produit un schéma JSON pour Ollama,
et qu'il est cohérent avec le prompt et les documents.

Utilisation (depuis la racine du dépôt) :
    python docs/ia/benchmark/verifier_schema_cv.py

Ces vérifications pourront être reprises par E6 dans backend/tests/.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from pydantic import BaseModel, ValidationError  # noqa: E402

from app.schemas.cv import ProfilCV, schema_pour_llm, valider_sortie_llm  # noqa: E402

DOCS = RACINE / "docs" / "ia"
PROMPT = RACINE / "backend" / "app" / "services" / "prompts" / "cv_extraction_v1.txt"

resultats: list[tuple[str, bool]] = []


def verifier(nom: str, condition: bool) -> None:
    resultats.append((nom, condition))
    print(f"[{'OK' if condition else 'ÉCHEC'}] {nom}")


def est_rejete(donnees: dict) -> bool:
    try:
        ProfilCV.model_validate(donnees)
    except ValidationError:
        return True
    return False


def blocs_json(fichier: Path) -> list[str]:
    return re.findall(r"```json\n(.*?)```", fichier.read_text(encoding="utf-8"), re.S)


def cles_modele(modele: type[BaseModel]) -> dict:
    """Arbre des clés d'un modèle Pydantic (sous-modèles et listes compris)."""
    arbre = {}
    for nom, champ in modele.model_fields.items():
        sous = None
        for t in _types(champ.annotation):
            if isinstance(t, type) and issubclass(t, BaseModel):
                sous = cles_modele(t)
        arbre[nom] = sous
    return arbre


def _types(annotation) -> list:
    args = getattr(annotation, "__args__", None)
    if not args:
        return [annotation]
    return [x for a in args for x in _types(a)]


def cles_json(objet) -> dict | None:
    if isinstance(objet, list):
        return cles_json(objet[0]) if objet and isinstance(objet[0], (dict, list)) else None
    if isinstance(objet, dict):
        return {k: cles_json(v) for k, v in objet.items()}
    return None


def ordre_cles(arbre: dict | None, chemin: str = "") -> list:
    """Liste (chemin, clés dans l'ordre) pour chaque objet de l'arbre."""
    if not isinstance(arbre, dict):
        return []
    res = [(chemin, tuple(arbre))]
    for cle, sous in arbre.items():
        res += ordre_cles(sous, f"{chemin}.{cle}")
    return res


def ordre_schema(noeud: dict, racine: dict, chemin: str = "") -> list:
    """Même chose, lu directement dans le schéma JSON (avec $ref et anyOf)."""
    def objet(n: dict) -> dict | None:
        if "$ref" in n:
            return objet(racine["$defs"][n["$ref"].split("/")[-1]])
        if n.get("type") == "object":
            return n
        if n.get("type") == "array":
            return objet(n.get("items", {}))
        for alt in n.get("anyOf", []):
            o = objet(alt)
            if o:
                return o
        return None
    o = objet(noeud)
    if not o:
        return []
    res = [(chemin, tuple(o["properties"]))]
    for cle, sous in o["properties"].items():
        res += ordre_schema(sous, racine, f"{chemin}.{cle}")
    return res


def main() -> int:
    # Console Windows : ne pas planter sur un caractère non affichable.
    sys.stdout.reconfigure(errors="replace")
    # 1. Le JSON d'exemple de schemas-json.md est valide.
    blocs = blocs_json(DOCS / "schemas-json.md")
    exemple = json.loads(blocs[0])
    try:
        profil = ProfilCV.model_validate(exemple)
        verifier("exemple de schemas-json.md accepté", profil.schema_version == "1.0")
    except ValidationError as exc:
        print(exc)
        verifier("exemple de schemas-json.md accepté", False)

    # 2. Tous les blocs JSON des documents docs/ia sont du JSON valide.
    tous_valides = True
    for md in sorted(DOCS.glob("*.md")):
        for i, bloc in enumerate(blocs_json(md)):
            try:
                json.loads(bloc)
            except json.JSONDecodeError as exc:
                tous_valides = False
                print(f"   JSON invalide : {md.name}, bloc {i + 1} : {exc}")
    verifier("tous les blocs ```json des documents sont valides", tous_valides)

    # 3. Rejets attendus.
    def variante(**modifs_exp) -> dict:
        d = json.loads(json.dumps(exemple))
        d["experiences"][0].update(modifs_exp)
        return d

    verifier("type_contrat inconnu rejeté", est_rejete(variante(type_contrat="interim")))
    verifier("date '07/2025' rejetée", est_rejete(variante(date_debut="07/2025")))
    verifier("date '2025-13' rejetée", est_rejete(variante(date_debut="2025-13")))
    verifier("en_cours=true avec date_fin rejeté", est_rejete(variante(en_cours=True)))
    d = json.loads(json.dumps(exemple))
    d["identite"]["date_naissance"] = "1990-01"
    verifier("champ inconnu (date_naissance) rejeté", est_rejete(d))
    d = json.loads(json.dumps(exemple))
    d["langues"][0]["niveau"] = "courant"
    verifier("niveau de langue hors liste rejeté", est_rejete(d))
    d = json.loads(json.dumps(exemple))
    d["formations"][0]["niveau"] = "Master"
    verifier("niveau de formation hors liste rejeté", est_rejete(d))

    # 4. Acceptations attendues.
    verifier("profil vide accepté (aucun champ obligatoire)", not est_rejete({}))
    verifier("date 'AAAA' seule acceptée", not est_rejete(variante(date_debut="2023")))
    try:
        p = valider_sortie_llm('{"langue_cv": "fr"}')
        verifier("valider_sortie_llm ajoute schema_version", p.schema_version == "1.0")
    except ValidationError:
        verifier("valider_sortie_llm ajoute schema_version", False)
    try:
        valider_sortie_llm("pas du json")
        verifier("valider_sortie_llm rejette un texte non JSON", False)
    except ValidationError:
        verifier("valider_sortie_llm rejette un texte non JSON", True)

    # 5. Schéma JSON pour Ollama.
    complet = ProfilCV.model_json_schema()
    pour_llm = schema_pour_llm()
    verifier("model_json_schema() fonctionne", complet.get("type") == "object")
    verifier("schema_pour_llm() sans schema_version", "schema_version" not in pour_llm["properties"])
    verifier("schéma : additionalProperties=false (extra=forbid)",
             complet.get("additionalProperties") is False)
    verifier("schéma : aucun champ obligatoire", not complet.get("required"))
    print(f"   taille du schéma pour Ollama : {len(json.dumps(pour_llm))} caractères")

    # 6. Cohérence entre le gabarit du prompt et le schéma.
    texte = PROMPT.read_text(encoding="utf-8")
    gabarit = json.loads(texte.split("<<<GABARIT", 1)[1].split("GABARIT>>>", 1)[0])
    attendu = cles_modele(ProfilCV)
    attendu.pop("schema_version")
    verifier("gabarit du prompt = schéma Pydantic (mêmes clés)", cles_json(gabarit) == attendu)
    # L'ordre compte : avec `format`, Ollama impose l'ordre des champs du schéma.
    # Un champ optionnel placé avant un champ déjà écrit ne peut plus être produit.
    verifier("gabarit du prompt = schéma Pydantic (même ORDRE des clés)",
             ordre_cles(cles_json(gabarit)) == ordre_cles(attendu))
    schema_ollama = schema_pour_llm()
    verifier("schéma envoyé à Ollama : même ordre que le gabarit",
             ordre_schema(schema_ollama, schema_ollama) == ordre_cles(cles_json(gabarit)))
    verifier("prompt : placeholder {{TEXTE_CV}} présent", "{{TEXTE_CV}}" in texte)

    # 7. Exemple court du prompt et sortie de référence du benchmark valides.
    ligne = next(l for l in texte.splitlines() if l.startswith('{"langue_cv"'))
    verifier("exemple court du prompt valide", not est_rejete(json.loads(ligne)))
    ref = json.loads((ICI / "exemples" / "cv1_sortie_reference.json").read_text(encoding="utf-8"))
    verifier("sortie de référence cv1 valide", not est_rejete(ref))

    # 8. Profondeur maximale de 3 niveaux d'objets.
    def profondeur(o, n=0):
        if isinstance(o, dict):
            return max([profondeur(v, n + 1) for v in o.values()] or [n + 1])
        if isinstance(o, list):
            return max([profondeur(v, n) for v in o] or [n])
        return n
    verifier("profondeur des objets <= 3", profondeur(exemple) <= 3)

    echecs = [n for n, ok in resultats if not ok]
    print(f"\n{len(resultats) - len(echecs)}/{len(resultats)} vérifications passées.")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
