"""Référentiel immuable du schéma historique correspondant à la révision ``718b4bfd4fcb``.

Ce module permet de vérifier la compatibilité d'une base créée hors Alembic
indépendamment des évolutions futures des modèles ORM (ex. indexation en Phase 2).
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB

REVISION_HISTORIQUE_BASE = "718b4bfd4fcb"


def construire_metadata_historique() -> MetaData:
    """Construit le MetaData exact de la révision ``718b4bfd4fcb``."""
    meta = MetaData()

    Table(
        "formules",
        meta,
        Column("id_formule", Integer, primary_key=True, autoincrement=True),
        Column("nom", String(100), nullable=False),
        Column("description", Text, nullable=True),
        Column("limite_offres", Integer, nullable=False),
        Column("limite_lettres", Integer, nullable=False),
        Column("matching_ia", Boolean, nullable=False, server_default=text("true")),
        Column("active", Boolean, nullable=False, server_default=text("true")),
        CheckConstraint("limite_lettres >= -1", name="ck_formules_limite_lettres"),
        CheckConstraint("limite_offres >= -1", name="ck_formules_limite_offres"),
        UniqueConstraint("nom", name="uq_formules_nom"),
    )

    Table(
        "offres",
        meta,
        Column("id_offre", Integer, primary_key=True, autoincrement=True),
        Column("source", String(100), nullable=False),
        Column("reference_externe", String(255), nullable=False),
        Column("titre", String(255), nullable=False),
        Column("entreprise", String(200), nullable=False),
        Column("ville", String(150), nullable=True),
        Column("description", Text, nullable=True),
        Column("competences_demandees", JSONB, nullable=True),
        Column("formation_demandee", String(200), nullable=True),
        Column("experience_demandee", String(150), nullable=True),
        Column("type_contrat", String(50), nullable=True),
        Column("mode_travail", String(50), nullable=True),
        Column("date_publication", Date, nullable=True),
        Column("date_limite", Date, nullable=True),
        Column("url", Text, nullable=False),
        Column("date_collecte", DateTime, nullable=False, server_default=text("now()")),
        UniqueConstraint("source", "reference_externe", name="uq_offres_source_reference"),
    )

    Table(
        "utilisateurs",
        meta,
        Column("id_utilisateur", String(50), primary_key=True, autoincrement=False),
        Column("id_formule", Integer, ForeignKey("formules.id_formule"), nullable=False),
        Column("nom", String(100), nullable=False),
        Column("prenom", String(100), nullable=False),
        Column("email", String(255), nullable=False),
        Column("mot_de_passe_hache", Text, nullable=False),
        Column("notifications_actives", Boolean, nullable=False, server_default=text("true")),
        UniqueConstraint("email", name="uq_utilisateurs_email"),
        Index("ix_utilisateurs_email", "email"),
        Index("ix_utilisateurs_id_formule", "id_formule"),
    )

    Table(
        "profils",
        meta,
        Column("id_profil", Integer, primary_key=True, autoincrement=True),
        Column(
            "id_utilisateur",
            String(50),
            ForeignKey("utilisateurs.id_utilisateur", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("cv_id", String(50), nullable=True),
        Column("statut_parsing", String(50), nullable=True),
        Column("erreur", Text, nullable=True),
        Column("metadata_ingestion", JSONB, nullable=True),
        Column("profil", JSONB, nullable=True),
        Column("texte_brut_nettoye", Text, nullable=True),
        Column("date_mise_a_jour", DateTime, nullable=False, server_default=text("now()")),
        CheckConstraint(
            "statut_parsing IN ('SUCCES','SUCCES_AVEC_AVERTISSEMENTS','ECHEC')",
            name="ck_profils_statut_parsing",
        ),
        UniqueConstraint("id_utilisateur", name="uq_profils_id_utilisateur"),
    )

    Table(
        "utilisation_formules",
        meta,
        Column("id_utilisation", Integer, primary_key=True, autoincrement=True),
        Column(
            "id_utilisateur",
            String(50),
            ForeignKey("utilisateurs.id_utilisateur", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("mois", Integer, nullable=False),
        Column("annee", Integer, nullable=False),
        Column("nombre_offres_consultees", Integer, nullable=False, server_default="0"),
        Column("nombre_lettres_generees", Integer, nullable=False, server_default="0"),
        CheckConstraint("mois BETWEEN 1 AND 12", name="ck_utilisation_formules_mois"),
        CheckConstraint(
            "nombre_lettres_generees >= 0",
            name="ck_utilisation_formules_nombre_lettres",
        ),
        CheckConstraint(
            "nombre_offres_consultees >= 0",
            name="ck_utilisation_formules_nombre_offres",
        ),
        UniqueConstraint(
            "id_utilisateur", "mois", "annee", name="uq_utilisation_formules_user_mois"
        ),
    )

    Table(
        "matching_resultats",
        meta,
        Column("id_matching", Integer, primary_key=True, autoincrement=True),
        Column(
            "id_profil",
            Integer,
            ForeignKey("profils.id_profil", ondelete="CASCADE"),
            nullable=False,
        ),
        Column(
            "id_offre",
            Integer,
            ForeignKey("offres.id_offre", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("score_matching", Float, nullable=False),
        Column("explication_score", Text, nullable=True),
        Column("details", JSONB, nullable=True),
        CheckConstraint(
            "score_matching >= 0 AND score_matching <= 100",
            name="ck_matching_resultats_score",
        ),
        UniqueConstraint("id_profil", "id_offre", name="uq_matching_resultats_profil_offre"),
        Index("ix_matching_resultats_profil_score", "id_profil", text("score_matching DESC")),
    )

    Table(
        "candidatures",
        meta,
        Column("id_candidature", Integer, primary_key=True, autoincrement=True),
        Column(
            "id_matching",
            Integer,
            ForeignKey("matching_resultats.id_matching", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("statut", String(30), nullable=False, server_default=text("'POSTULEE'")),
        Column("lettre_motivation", Text, nullable=True),
        Column("date_creation", DateTime, nullable=False, server_default=text("now()")),
        CheckConstraint(
            "statut IN ('POSTULEE','ENTRETIEN','ACCEPTE','REFUS')",
            name="ck_candidatures_statut",
        ),
        UniqueConstraint("id_matching", name="uq_candidatures_id_matching"),
    )

    Table(
        "journal_activite",
        meta,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column(
            "utilisateur_id",
            String(50),
            ForeignKey("utilisateurs.id_utilisateur", ondelete="SET NULL"),
            nullable=True,
        ),
        Column("agent_module", String(100), nullable=False),
        Column("type_action", String(100), nullable=False),
        Column("statut", String(30), nullable=False, server_default=text("'SUCCES'")),
        Column("description", Text, nullable=False),
        Column("metadonnees", JSONB, nullable=True),
        Column("cree_le", DateTime(timezone=True), nullable=False, server_default=text("now()")),
        CheckConstraint(
            "statut IN ('SUCCES','ECHEC','EN_COURS','AVERTISSEMENT')",
            name="ck_journal_activite_statut",
        ),
        Index("ix_journal_activite_agent_module", "agent_module"),
        Index("ix_journal_activite_cree_le", "cree_le"),
        Index("ix_journal_activite_id", "id"),
        Index("ix_journal_activite_type_action", "type_action"),
        Index("ix_journal_activite_utilisateur_id", "utilisateur_id"),
    )

    return meta


HISTORICAL_METADATA_718B4BFD4FCB = construire_metadata_historique()


REVISION_INDEXATION_INTERMEDIAIRE = "a8f3c2d1e904"


def construire_metadata_a8f3c2d1e904() -> MetaData:
    """Construit le MetaData exact de la révision intermédiaire ``a8f3c2d1e904`` (26 index)."""
    meta = construire_metadata_historique()

    # Suppression des 2 index redondants
    t_users = meta.tables["utilisateurs"]
    t_users.indexes.discard(
        next(i for i in t_users.indexes if i.name == "ix_utilisateurs_email")
    )
    t_journal = meta.tables["journal_activite"]
    t_journal.indexes.discard(
        next(i for i in t_journal.indexes if i.name == "ix_journal_activite_id")
    )

    # Ajout des 4 index de la révision a8f3c2d1e904 (dont l'index composite retiré ensuite)
    t_journal.append_constraint(
        Index(
            "ix_journal_activite_user_cree_le_id",
            t_journal.c.utilisateur_id,
            text("cree_le DESC"),
            text("id DESC"),
        )
    )
    t_match = meta.tables["matching_resultats"]
    t_match.append_constraint(Index("ix_matching_resultats_id_offre", t_match.c.id_offre))
    t_offres = meta.tables["offres"]
    t_offres.append_constraint(
        Index(
            "ix_offres_titre_trgm",
            t_offres.c.titre,
            postgresql_using="gin",
            postgresql_ops={"titre": "gin_trgm_ops"},
        )
    )
    t_offres.append_constraint(
        Index(
            "ix_offres_entreprise_trgm",
            t_offres.c.entreprise,
            postgresql_using="gin",
            postgresql_ops={"entreprise": "gin_trgm_ops"},
        )
    )
    return meta


HISTORICAL_METADATA_A8F3C2D1E904 = construire_metadata_a8f3c2d1e904()
