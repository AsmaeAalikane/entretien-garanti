from app.database.base import Base
import app.models  # noqa: F401


def test_only_unified_database_tables_are_registered() -> None:
    assert set(Base.metadata.tables) == {
        "candidatures",
        "formules",
        "journal_activite",
        "matching_resultats",
        "offres",
        "profils",
        "utilisateurs",
        "utilisation_formules",
    }
