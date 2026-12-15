"""CLI de génération et chargement des jeux de données d'évaluation SMALL / LARGE."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.database.eval_datasets import (  # noqa: E402
    DATE_REFERENCE_DEFAUT,
    SEED_DEFAUT,
    TAILLE_LOT_DEFAUT,
    ErreurSecuriteEvaluation,
    charger_dataset_postgresql,
    construire_manifeste,
    creer_moteur_evaluation,
    ecrire_manifeste,
    generer_dataset,
    valider_donnees_generees,
)


def _parser_date_utc(valeur: str) -> datetime:
    dt = datetime.fromisoformat(valeur.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Génère et charge un jeu de données d'évaluation (SMALL ou LARGE)."
    )
    parser.add_argument(
        "--profile",
        required=True,
        choices=["small", "large"],
        help="Profil de dataset à générer (small ou large).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=SEED_DEFAUT,
        help=f"Graine aléatoire déterministe (défaut : {SEED_DEFAUT}).",
    )
    parser.add_argument(
        "--reference-date",
        default=DATE_REFERENCE_DEFAUT.isoformat(),
        help="Date de référence ISO-8601 UTC pour toutes les dates générées.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=TAILLE_LOT_DEFAUT,
        help=f"Taille des lots d'insertion PostgreSQL (défaut : {TAILLE_LOT_DEFAUT}).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="URL PostgreSQL cible explicite (sinon EVAL_DATABASE_URL).",
    )
    parser.add_argument(
        "--manifest-out",
        default=None,
        help="Chemin du fichier JSON de manifeste à produire.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Génère et valide les données en mémoire sans connexion PostgreSQL.",
    )
    args = parser.parse_args(argv)

    if args.batch_size <= 0:
        print("Paramètre invalide : --batch-size doit être strictement positif.", file=sys.stderr)
        return 2

    date_ref = _parser_date_utc(args.reference_date)
    dataset = generer_dataset(
        args.profile,
        seed=args.seed,
        date_reference=date_ref,
    )
    valider_donnees_generees(dataset)

    if args.dry_run:
        manifeste = construire_manifeste(dataset, mode="dry-run")
        if args.manifest_out:
            ecrire_manifeste(manifeste, Path(args.manifest_out))
        print(
            f"[dry-run] Profil={args.profile} validé | "
            f"SHA-256={manifeste['empreinte_contenu_sha256'][:16]}..."
        )
        return 0

    url_cible = args.database_url or os.getenv("EVAL_DATABASE_URL") or ""
    try:
        moteur = creer_moteur_evaluation(url_cible, args.profile)
        manifeste = charger_dataset_postgresql(
            moteur,
            dataset,
            taille_lot=args.batch_size,
        )
    except ErreurSecuriteEvaluation as exc:
        print(f"Refus sécurité : {exc}", file=sys.stderr)
        return 2

    if args.manifest_out:
        ecrire_manifeste(manifeste, Path(args.manifest_out))

    print(
        f"[postgresql] Profil={args.profile} chargé en "
        f"{manifeste['duree_insertion_secondes']} s | "
        f"SHA-256={manifeste['empreinte_contenu_sha256'][:16]}..."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
