"""Initialisation Alembic-first du schéma, vérification stricte et seed des formules."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Connection,
    Date,
    DateTime,
    Engine,
    Float,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    inspect,
    text,
)
from sqlalchemy.dialects.postgresql import JSON, JSONB, insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.database.base import Base
from app.database.schema_historique import (
    HISTORICAL_METADATA_718B4BFD4FCB,
    HISTORICAL_METADATA_A8F3C2D1E904,
    REVISION_HISTORIQUE_BASE,
)
from app.database.session import engine as default_engine
from app.models import Formule

ALEMBIC_INI_PATH = Path(__file__).resolve().parents[2] / "alembic.ini"
ALEMBIC_SCRIPT_LOCATION = ALEMBIC_INI_PATH.parent / "alembic"
ADVISORY_LOCK_KEY = 7382910451
REVISION_INDEXATION_PHASE2 = "a8f3c2d1e904"
REVISION_INDEXATION_FINALE = "c4e9b2a7d103"

# Plafonds et périodes mensuelles conservés (confirmés dans quotas.py et plan_manager.py).
FORMULES_PAR_DEFAUT = (
    {
        "nom": "GRATUITE",
        "description": (
            "Formule découverte : jusqu'à 10 consultations d'offres et 2 lettres "
            "de motivation par mois, avec matching IA."
        ),
        "limite_offres": 10,
        "limite_lettres": 2,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "STANDARD",
        "description": (
            "Formule intermédiaire : jusqu'à 50 consultations d'offres et 20 lettres "
            "de motivation par mois, avec matching IA."
        ),
        "limite_offres": 50,
        "limite_lettres": 20,
        "matching_ia": True,
        "active": True,
    },
    {
        "nom": "PREMIUM",
        "description": (
            "Formule complète : consultations d'offres et génération de lettres de "
            "motivation illimitées, avec matching IA."
        ),
        "limite_offres": -1,
        "limite_lettres": -1,
        "matching_ia": True,
        "active": True,
    },
)

_RE_NUM_CAST_PG = re.compile(
    r"\(\s*'(-?\d+(?:\.\d+)?)'\s*\)::(?:integer|bigint|smallint|numeric|double precision|real)\b"
    r"|'(-?\d+(?:\.\d+)?)'::(?:integer|bigint|smallint|numeric|double precision|real)\b",
    re.IGNORECASE,
)
_RE_CAST_PG = re.compile(
    r"::(?:character varying|varchar|text|boolean|integer|bigint|smallint|double precision|real|numeric)(?:\[\])?",
    re.IGNORECASE,
)
_RE_STRING_LITERAL = re.compile(r"'(?:''|[^'])*'")


class SchemaIncompatibleError(RuntimeError):
    """Levée lorsque le schéma ou l'historique Alembic est incompatible."""


class AlembicAdoptionRequiseError(RuntimeError):
    """Levée lorsqu'une base créée hors Alembic doit être adoptée explicitement."""


def _config_alembic(connection: Connection | None = None) -> Config:
    """Construit la configuration Alembic sans exposer d'identifiants."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(ALEMBIC_SCRIPT_LOCATION))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _revisions_connues(cfg: Config) -> set[str]:
    script = ScriptDirectory.from_config(cfg)
    return {rev.revision for rev in script.walk_revisions()}


def detecter_revision_alembic(connection: Connection) -> str | None:
    """Retourne la révision Alembic courante si présente et valide, sinon ``None``."""
    inspecteur = inspect(connection)
    if "alembic_version" not in set(inspecteur.get_table_names()):
        return None
    revisions = [
        row[0]
        for row in connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).fetchall()
    ]
    if not revisions:
        return None
    connues = _revisions_connues(_config_alembic())
    inconnues = [rev for rev in revisions if rev not in connues]
    if inconnues:
        raise SchemaIncompatibleError(
            f"Révision Alembic inconnue dans alembic_version : {', '.join(inconnues)}"
        )
    if len(revisions) > 1:
        raise SchemaIncompatibleError(
            f"État incohérent dans alembic_version (révisions multiples) : {revisions}"
        )
    return revisions[0]


def detecter_etat_schema(connection: Connection) -> str:
    """Identifie l'état : ``vierge``, ``alembic`` ou ``sans_alembic``."""
    inspecteur = inspect(connection)
    tables = set(inspecteur.get_table_names())
    tables_attendues = set(Base.metadata.tables.keys()) | set(
        HISTORICAL_METADATA_718B4BFD4FCB.tables.keys()
    )
    tables_app_presentes = tables & tables_attendues

    if detecter_revision_alembic(connection) is not None:
        return "alembic"

    if not tables_app_presentes:
        return "vierge"
    return "sans_alembic"


def _strip_outer_parens(expr: str) -> str:
    s = expr.strip()
    while s.startswith("(") and s.endswith(")"):
        profondeur = 0
        equilibree = True
        in_quote = False
        i = 0
        while i < len(s):
            ch = s[i]
            if ch == "'":
                if in_quote and i + 1 < len(s) and s[i + 1] == "'":
                    i += 2
                    continue
                in_quote = not in_quote
            elif not in_quote:
                if ch == "(":
                    profondeur += 1
                elif ch == ")":
                    profondeur -= 1
                    if profondeur == 0 and i < len(s) - 1:
                        equilibree = False
                        break
            i += 1
        if not equilibree or profondeur != 0:
            break
        s = s[1:-1].strip()
    return s


def _normaliser_expr_sql(expr: str | None) -> str | None:
    if expr is None:
        return None
    s = str(expr).strip()

    # 1. Convertit les littéraux numériques castés par PostgreSQL (ex: ('-1'::integer) -> -1)
    s = _RE_NUM_CAST_PG.sub(lambda m: m.group(1) or m.group(2), s)

    # 2. Protège les littéraux chaînes pour préserver exactement leur casse et contenu
    litt_chaines: list[str] = []

    def _masquer(match: re.Match[str]) -> str:
        idx = len(litt_chaines)
        litt_chaines.append(match.group(0))
        return f"__STR_{idx}__"

    s = _RE_STRING_LITERAL.sub(_masquer, s)

    # 3. Supprime les casts PostgreSQL restants et normalise le SQL hors chaînes
    s = _RE_CAST_PG.sub("", s)
    s = _strip_outer_parens(s)
    s = re.sub(r"\s+", " ", s).lower()
    s = s.replace("current_timestamp", "now()")

    # PostgreSQL stocke `col BETWEEN a AND b` sous la forme `col >= a AND col <= b`
    s = re.sub(
        r"(\b\w+\b)\s+between\s+(-?\d+)\s+and\s+(-?\d+)",
        r"\1 >= \2 and \1 <= \3",
        s,
    )

    # PostgreSQL stocke `col IN (...)` sous la forme `col = any ((array[...]))`
    m_any = re.match(
        r"^(\(?\b\w+\b\)?)\s*=\s*any\s*\(\s*\(?\s*array\[(.*)\]\s*\)?\s*\)$",
        s,
    )
    if m_any:
        col_nom = _strip_outer_parens(m_any.group(1))
        valeurs = [v.strip() for v in m_any.group(2).split(",")]
        s = f"{col_nom} in ({', '.join(valeurs)})"

    s = re.sub(r"\s*,\s*", ", ", s)
    s = _strip_outer_parens(s)
    s = re.sub(r"^\((\w+)\)\s+", r"\1 ", s)

    # Normalise les parenthèses autour d'un littéral négatif seul : `>= (-1)` -> `>= -1`
    s = re.sub(r"\(\s*(-\d+(?:\.\d+)?)\s*\)", r"\1", s)

    # 4. Restaure les littéraux chaînes avec leur casse d'origine
    for idx, val in enumerate(litt_chaines):
        s = s.replace(f"__str_{idx}__", val)
    return s


def _normaliser_defaut(expr: object, dialect_name: str) -> str | None:
    if expr is None:
        return None
    texte = str(expr.arg) if hasattr(expr, "arg") else str(expr)
    norm = _normaliser_expr_sql(texte)
    if norm is None:
        return None
    if norm.startswith("nextval("):
        return "__sequence__"
    if norm in ("'0'", "0"):
        return "0"
    if dialect_name == "sqlite" and norm in ("1", "true"):
        return "true"
    if dialect_name == "sqlite" and norm in ("0", "false"):
        return "false"
    return norm


def _type_canonique(col_type: object, dialect_name: str) -> tuple[object, ...]:
    if isinstance(col_type, Text):
        return ("text", None)
    if isinstance(col_type, String):
        return ("varchar", getattr(col_type, "length", None))
    if isinstance(col_type, Boolean):
        return ("boolean", None)
    if isinstance(col_type, BigInteger):
        return ("bigint", None)
    if isinstance(col_type, SmallInteger):
        return ("smallint", None)
    if isinstance(col_type, Integer):
        return ("integer", None)
    if isinstance(col_type, Numeric):
        return (
            "numeric",
            getattr(col_type, "precision", None),
            getattr(col_type, "scale", None),
        )
    if isinstance(col_type, Float):
        if type(col_type).__name__.upper() == "REAL" or getattr(col_type, "precision", None) == 24:
            return ("real", None)
        return ("double precision", None)
    if isinstance(col_type, DateTime):
        if dialect_name == "sqlite":
            return ("datetime", None)
        return ("datetime", bool(getattr(col_type, "timezone", False)))
    if isinstance(col_type, Date):
        return ("date", None)
    if isinstance(col_type, JSONB):
        return ("jsonb", None)
    if isinstance(col_type, JSON):
        return ("jsonb" if dialect_name == "sqlite" else "json", None)
    return (type(col_type).__name__.lower(), None)


def _signature_index_attendu(
    idx,
) -> tuple[tuple[tuple[str, str], ...], bool, str, str | None, tuple[tuple[str, str], ...]]:
    items: list[tuple[str, str]] = []
    for expr in idx.expressions:
        nom = getattr(expr, "name", None)
        if nom:
            items.append((nom.lower(), "asc"))
        else:
            txt = str(expr).strip().lower()
            if txt.endswith(" desc"):
                items.append((txt[:-5].strip(), "desc"))
            elif txt.endswith(" asc"):
                items.append((txt[:-4].strip(), "asc"))
            else:
                items.append((txt, "asc"))
    methode = str(idx.dialect_options["postgresql"].get("using") or "btree").lower()
    where_opt = idx.dialect_options["postgresql"].get("where")
    predicat = _normaliser_expr_sql(str(where_opt)) if where_opt is not None else None
    ops_map = idx.dialect_options["postgresql"].get("ops") or {}
    ops = tuple(
        (col_name, str(ops_map[col_name]).lower())
        for col_name, _ in items
        if col_name in ops_map
    )
    return (tuple(items), bool(idx.unique), methode, predicat, ops)


def _signature_index_reel(
    idx: dict,
    dialect_name: str,
    pg_meta: dict | None = None,
) -> tuple[tuple[tuple[str, str], ...], bool, str, str | None, tuple[tuple[str, str], ...]]:
    sorting = idx.get("column_sorting") or {}
    cols = idx.get("column_names") or []
    exprs = idx.get("expressions") or cols
    items: list[tuple[str, str]] = []
    for pos, col in enumerate(cols):
        if col is not None:
            if dialect_name == "sqlite" and not sorting:
                direction = "__sqlite_expr__"
            else:
                direction = "desc" if "desc" in (sorting.get(col) or ()) else "asc"
            items.append((col.lower(), direction))
        else:
            raw = str(exprs[pos]).strip().lower() if pos < len(exprs) else ""
            if raw.endswith(" desc"):
                items.append((raw[:-5].strip(), "desc"))
            elif dialect_name == "sqlite" and raw:
                items.append((raw, "__sqlite_expr__"))
            else:
                items.append((raw, "asc"))
    pg_opts = idx.get("dialect_options") or {}
    methode = str(
        (pg_meta or {}).get("amname") or pg_opts.get("postgresql_using") or "btree"
    ).lower()
    where_opt = (pg_meta or {}).get("indpred")
    if where_opt is None:
        where_opt = pg_opts.get("postgresql_where")
    predicat = _normaliser_expr_sql(str(where_opt)) if where_opt is not None else None
    opclasses = (pg_meta or {}).get("opclasses") or []
    ops: list[tuple[str, str]] = []
    for pos, (col_name, _) in enumerate(items):
        if pos < len(opclasses) and opclasses[pos]:
            ops.append((col_name, str(opclasses[pos]).lower()))
    return (tuple(items), bool(idx.get("unique")), methode, predicat, tuple(ops))


def _index_correspond(
    sig_ref: tuple[tuple[tuple[str, str], ...], bool, str, str | None, tuple[tuple[str, str], ...]],
    sig_reel: tuple[tuple[tuple[str, str], ...], bool, str, str | None, tuple[tuple[str, str], ...]],
    *,
    dialect_name: str = "postgresql",
) -> bool:
    cols_ref, uniq_ref, meth_ref, pred_ref, ops_ref = sig_ref
    cols_reel, uniq_reel, meth_reel, pred_reel, ops_reel = sig_reel
    if uniq_ref != uniq_reel or pred_ref != pred_reel:
        return False
    if dialect_name != "sqlite" and meth_ref != meth_reel:
        return False
    if len(cols_ref) != len(cols_reel):
        return False
    for (col_a, dir_a), (col_b, dir_b) in zip(cols_ref, cols_reel):
        if col_a != col_b:
            return False
        if dir_b != "__sqlite_expr__" and dir_a != dir_b:
            return False
    if dialect_name != "sqlite" and ops_ref:
        ops_reel_map = dict(ops_reel)
        for col_name, op_attendu in ops_ref:
            if ops_reel_map.get(col_name) != op_attendu:
                return False
    return True


def _charger_meta_indexes_pg(connection: Connection, nom_table: str) -> dict[str, dict]:
    """Lit la méthode, le prédicat, les opclasses et la validité depuis ``pg_index``."""
    lignes = connection.execute(
        text(
            "SELECT "
            "    ic.relname AS index_name, "
            "    ix.indisvalid AS indisvalid, "
            "    am.amname AS amname, "
            "    pg_get_expr(ix.indpred, ix.indrelid) AS indpred, "
            "    ARRAY("
            "        SELECT opc.opcname "
            "        FROM unnest(ix.indclass) WITH ORDINALITY AS u(opcid, ord) "
            "        JOIN pg_opclass opc ON opc.oid = u.opcid "
            "        ORDER BY u.ord"
            "    ) AS opclasses "
            "FROM pg_index ix "
            "JOIN pg_class ic ON ic.oid = ix.indexrelid "
            "JOIN pg_am am ON am.oid = ic.relam "
            "WHERE ix.indrelid = to_regclass(:tbl)"
        ),
        {"tbl": nom_table},
    ).mappings()
    return {ligne["index_name"]: dict(ligne) for ligne in lignes}


def verifier_compatibilite_schema(
    connection: Connection,
    metadata_reference: MetaData = HISTORICAL_METADATA_718B4BFD4FCB,
    *,
    verifier_pg_trgm: bool = False,
) -> list[str]:
    """Vérifie strictement la compatibilité d'une base avec ``metadata_reference``."""
    inspecteur = inspect(connection)
    dialect_name = connection.dialect.name
    tables_existantes = set(inspecteur.get_table_names())
    problemes: list[str] = []

    if verifier_pg_trgm and dialect_name == "postgresql":
        ext_ok = connection.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'")
        ).scalar()
        if not ext_ok:
            problemes.append("Extension PostgreSQL manquante : pg_trgm")

    for nom_table, table in metadata_reference.tables.items():
        if nom_table not in tables_existantes:
            problemes.append(f"Table manquante : {nom_table}")
            continue

        cols_reelles = {col["name"]: col for col in inspecteur.get_columns(nom_table)}
        cols_attendues = {col.name: col for col in table.columns}

        for col_nom in sorted(set(cols_reelles) - set(cols_attendues)):
            problemes.append(f"Colonne supplémentaire inattendue : {nom_table}.{col_nom}")

        for col_nom, col_ref in cols_attendues.items():
            if col_nom not in cols_reelles:
                problemes.append(f"Colonne manquante : {nom_table}.{col_nom}")
                continue
            col_reel = cols_reelles[col_nom]

            type_ref = _type_canonique(col_ref.type, dialect_name)
            type_reel = _type_canonique(col_reel["type"], dialect_name)
            if type_ref != type_reel:
                problemes.append(
                    f"Type incompatible sur {nom_table}.{col_nom} : "
                    f"attendu {type_ref}, trouvé {type_reel}"
                )

            if bool(col_reel.get("nullable")) != bool(col_ref.nullable):
                problemes.append(
                    f"Nullabilité incompatible sur {nom_table}.{col_nom} : "
                    f"attendu {col_ref.nullable}, trouvé {col_reel.get('nullable')}"
                )

            defaut_ref = _normaliser_defaut(col_ref.server_default, dialect_name)
            defaut_reel = _normaliser_defaut(col_reel.get("default"), dialect_name)
            if defaut_reel == "__sequence__":
                defaut_reel = None
            if defaut_ref != defaut_reel:
                problemes.append(
                    f"Valeur par défaut incompatible sur {nom_table}.{col_nom} : "
                    f"attendu {defaut_ref!r}, trouvé {defaut_reel!r}"
                )

            if (
                dialect_name == "postgresql"
                and col_ref.primary_key
                and col_ref.autoincrement is True
            ):
                seq_nom = connection.execute(
                    text("SELECT pg_get_serial_sequence(:tbl, :col)"),
                    {"tbl": nom_table, "col": col_nom},
                ).scalar()
                auto_ok = (
                    seq_nom is not None
                    or col_reel.get("identity") is not None
                )
                if not auto_ok:
                    problemes.append(
                        f"Séquence / auto-incrémentation manquante sur {nom_table}.{col_nom}"
                    )

        pk_attendue = [col.name for col in table.primary_key.columns]
        pk_reelle = inspecteur.get_pk_constraint(nom_table).get("constrained_columns") or []
        if pk_reelle != pk_attendue:
            problemes.append(
                f"Clé primaire incompatible sur {nom_table} : "
                f"attendu {pk_attendue}, trouvé {pk_reelle}"
            )

        # Contraintes UNIQUE globales uniquement (les index uniques partiels ne comptent pas)
        uniques_reelles = {
            tuple(uc["column_names"])
            for uc in inspecteur.get_unique_constraints(nom_table)
            if uc.get("column_names")
        }
        if dialect_name == "sqlite":
            uniques_reelles |= {
                tuple(idx["column_names"])
                for idx in inspecteur.get_indexes(nom_table)
                if idx.get("unique")
                and idx.get("column_names")
                and not (idx.get("dialect_options") or {}).get("postgresql_where")
            }

        uniques_attendues = {
            tuple(col.name for col in c.columns)
            for c in table.constraints
            if isinstance(c, UniqueConstraint)
        }
        for cols in sorted(uniques_attendues - uniques_reelles):
            problemes.append(f"Contrainte UNIQUE manquante sur {nom_table}{cols}")
        for cols in sorted(uniques_reelles - uniques_attendues):
            problemes.append(f"Contrainte UNIQUE supplémentaire inattendue sur {nom_table}{cols}")

        checks_reels = inspecteur.get_check_constraints(nom_table)
        checks_par_nom = {c.get("name"): c for c in checks_reels if c.get("name")}
        checks_exprs = {_normaliser_expr_sql(c.get("sqltext")) for c in checks_reels}
        checks_attendus_noms = set()
        checks_attendus_exprs = set()
        for contrainte in table.constraints:
            if isinstance(contrainte, CheckConstraint):
                expr_ref = _normaliser_expr_sql(str(contrainte.sqltext))
                if contrainte.name:
                    checks_attendus_noms.add(contrainte.name)
                checks_attendus_exprs.add(expr_ref)
                if contrainte.name in checks_par_nom:
                    expr_reel = _normaliser_expr_sql(checks_par_nom[contrainte.name].get("sqltext"))
                    if expr_reel != expr_ref:
                        problemes.append(
                            f"Contrainte CHECK {contrainte.name} différente sur {nom_table} : "
                            f"attendu {expr_ref!r}, trouvé {expr_reel!r}"
                        )
                elif expr_ref not in checks_exprs:
                    problemes.append(
                        f"Contrainte CHECK manquante sur {nom_table} : {contrainte.name}"
                    )
        for c_reel in checks_reels:
            c_nom = c_reel.get("name")
            c_expr = _normaliser_expr_sql(c_reel.get("sqltext"))
            if c_nom and c_nom not in checks_attendus_noms and c_expr not in checks_attendus_exprs:
                problemes.append(
                    f"Contrainte CHECK supplémentaire inattendue sur {nom_table} : {c_nom}"
                )

        fks_reelles_map = {
            (
                tuple(fk["constrained_columns"]),
                fk["referred_table"],
                tuple(fk["referred_columns"]),
            ): (
                ((fk.get("options") or {}).get("ondelete") or "NO ACTION").upper(),
                ((fk.get("options") or {}).get("onupdate") or "NO ACTION").upper(),
            )
            for fk in inspecteur.get_foreign_keys(nom_table)
        }
        fks_attendues_sigs = set()
        for fk in table.foreign_keys:
            sig = ((fk.parent.name,), fk.column.table.name, (fk.column.name,))
            fks_attendues_sigs.add(sig)
            if sig not in fks_reelles_map:
                problemes.append(
                    f"Clé étrangère manquante sur {nom_table}.{fk.parent.name} "
                    f"-> {fk.column.table.name}.{fk.column.name}"
                )
                continue
            ondelete_reel, onupdate_reel = fks_reelles_map[sig]
            ondelete_ref = (fk.ondelete or "NO ACTION").upper()
            if ondelete_reel != ondelete_ref:
                problemes.append(
                    f"ON DELETE incompatible sur {nom_table}.{fk.parent.name} : "
                    f"attendu {ondelete_ref}, trouvé {ondelete_reel}"
                )
            onupdate_ref = (fk.onupdate or "NO ACTION").upper()
            if onupdate_reel != onupdate_ref:
                problemes.append(
                    f"ON UPDATE incompatible sur {nom_table}.{fk.parent.name} : "
                    f"attendu {onupdate_ref}, trouvé {onupdate_reel}"
                )
        for sig_reel in sorted(set(fks_reelles_map) - fks_attendues_sigs):
            problemes.append(
                f"Clé étrangère supplémentaire inattendue sur {nom_table} : {sig_reel}"
            )

        indexes_par_nom = {
            idx["name"]: idx for idx in inspecteur.get_indexes(nom_table) if idx.get("name")
        }
        pg_indexes_meta = (
            _charger_meta_indexes_pg(connection, nom_table)
            if dialect_name == "postgresql"
            else {}
        )
        for idx_ref in table.indexes:
            idx_reel = indexes_par_nom.get(idx_ref.name)
            if idx_reel is None:
                problemes.append(
                    f"Index manquant sur {nom_table} : nom attendu {idx_ref.name}"
                )
                continue
            pg_meta = pg_indexes_meta.get(idx_ref.name)
            if pg_meta is not None and not pg_meta.get("indisvalid", True):
                problemes.append(
                    f"Index invalide (indisvalid=false) sur {nom_table} : {idx_ref.name}"
                )
                continue
            sig_ref = _signature_index_attendu(idx_ref)
            sig_reel = _signature_index_reel(idx_reel, dialect_name, pg_meta)
            if not _index_correspond(sig_ref, sig_reel, dialect_name=dialect_name):
                problemes.append(
                    f"Index incompatible sur {nom_table} ({idx_ref.name}) : "
                    f"attendu {sig_ref}, trouvé {sig_reel}"
                )

        if dialect_name == "postgresql":
            invalides = connection.execute(
                text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid = to_regclass(:tbl) "
                    "AND contype IN ('c', 'f', 'u', 'p') "
                    "AND NOT convalidated"
                ),
                {"tbl": nom_table},
            ).scalars().all()
            for conname in invalides:
                problemes.append(
                    f"Contrainte non validée (NOT VALID) sur {nom_table} : {conname}"
                )

    return problemes


def seed_formules(target_engine: Engine | None = None) -> None:
    """Insère les trois formules par défaut sans écraser l'existant."""
    eng = target_engine or default_engine
    insert_fn = sqlite_insert if eng.dialect.name == "sqlite" else pg_insert
    stmt = (
        insert_fn(Formule)
        .values(FORMULES_PAR_DEFAUT)
        .on_conflict_do_nothing(index_elements=["nom"])
    )
    with Session(eng) as db:
        with db.begin():
            db.execute(stmt)


def adopter_base_existante(target_engine: Engine | None = None) -> str:
    """Vérifie le schéma historique ``718b4bfd4fcb``, l'adopte puis applique ``upgrade head``."""
    eng = target_engine or default_engine
    with eng.begin() as conn:
        if eng.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ADVISORY_LOCK_KEY})
        etat = detecter_etat_schema(conn)
        if etat == "alembic":
            return "deja_gere_par_alembic"
        if etat == "vierge":
            raise SchemaIncompatibleError(
                "La base est vierge : utilisez init_db() / alembic upgrade head "
                "plutôt que l'adoption."
            )
        problemes = verifier_compatibilite_schema(conn, HISTORICAL_METADATA_718B4BFD4FCB)
        if problemes:
            details = "\n - ".join(problemes)
            raise SchemaIncompatibleError(
                f"Schéma existant incompatible avec la révision {REVISION_HISTORIQUE_BASE} :\n - "
                + details
            )
        cfg = _config_alembic(conn)
        command.stamp(cfg, REVISION_HISTORIQUE_BASE)
        command.upgrade(cfg, "head")

    seed_formules(eng)
    return "schema_adopte"


def init_db(
    target_engine: Engine | None = None,
    *,
    adopter_si_compatible: bool = False,
) -> str:
    """Initialise ou met à niveau la base via Alembic puis exécute le seed idempotent."""
    eng = target_engine or default_engine
    with eng.begin() as conn:
        if eng.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ADVISORY_LOCK_KEY})
        etat = detecter_etat_schema(conn)
        if etat == "sans_alembic":
            problemes = verifier_compatibilite_schema(conn, HISTORICAL_METADATA_718B4BFD4FCB)
            if problemes:
                details = "\n - ".join(problemes)
                raise SchemaIncompatibleError(
                    "Base existante sans historique Alembic et schéma incompatible :\n - "
                    + details
                )
            if not adopter_si_compatible:
                raise AlembicAdoptionRequiseError(
                    "Base existante détectée sans table alembic_version. "
                    f"Le schéma est compatible avec {REVISION_HISTORIQUE_BASE} : exécutez "
                    "`python -m app.database.init_db --adopter-schema-existant` "
                    "pour l'adopter sous Alembic sans perte de données."
                )
            cfg = _config_alembic(conn)
            command.stamp(cfg, REVISION_HISTORIQUE_BASE)
            command.upgrade(cfg, "head")
            statut = "schema_adopte"
        else:
            cfg = _config_alembic(conn)
            command.upgrade(cfg, "head")
            statut = "alembic_initialise" if etat == "vierge" else "alembic_a_jour"

    seed_formules(eng)
    return statut


def verifier_schema_selon_etat(
    connection: Connection,
) -> tuple[str, str | None, list[str]]:
    """Sélectionne le référentiel adapté à l'état réel et retourne ``(etat, rev, problemes)``."""
    etat = detecter_etat_schema(connection)
    rev = detecter_revision_alembic(connection)

    if etat == "vierge":
        return (
            etat,
            rev,
            ["Base vierge : aucune table applicative ni révision Alembic."],
        )

    if etat == "sans_alembic":
        return (
            etat,
            rev,
            verifier_compatibilite_schema(connection, HISTORICAL_METADATA_718B4BFD4FCB),
        )

    if rev == REVISION_HISTORIQUE_BASE:
        return (
            etat,
            rev,
            verifier_compatibilite_schema(connection, HISTORICAL_METADATA_718B4BFD4FCB),
        )

    if rev == REVISION_INDEXATION_PHASE2:
        return (
            etat,
            rev,
            verifier_compatibilite_schema(
                connection, HISTORICAL_METADATA_A8F3C2D1E904, verifier_pg_trgm=True
            ),
        )

    if rev == REVISION_INDEXATION_FINALE:
        return (
            etat,
            rev,
            verifier_compatibilite_schema(
                connection, Base.metadata, verifier_pg_trgm=True
            ),
        )

    raise SchemaIncompatibleError(
        f"Révision Alembic non prise en charge par le vérificateur : {rev}"
    )


def _main() -> None:
    parser = argparse.ArgumentParser(
        description="Initialisation et vérification Alembic de la base PostgreSQL."
    )
    parser.add_argument(
        "--adopter-schema-existant",
        action="store_true",
        help=(
            f"Vérifie un schéma historique ({REVISION_HISTORIQUE_BASE}), "
            "applique `alembic stamp` sur cette révision puis `upgrade head`."
        ),
    )
    parser.add_argument(
        "--verifier-seulement",
        action="store_true",
        help="Vérifie l'état et la compatibilité du schéma sans rien modifier.",
    )
    args = parser.parse_args()

    if args.verifier_seulement:
        with default_engine.connect() as conn:
            try:
                etat, rev, problemes = verifier_schema_selon_etat(conn)
            except SchemaIncompatibleError as exc:
                print(f"Erreur de compatibilité : {exc}")
                raise SystemExit(1) from exc
            cible = rev or REVISION_HISTORIQUE_BASE
            print(f"État détecté : {etat}" + (f" (révision {rev})" if rev else ""))
            if problemes:
                print("Incompatibilités :")
                for p in problemes:
                    print(f" - {p}")
                raise SystemExit(1)
            print(f"Schéma compatible avec la révision {cible}.")
        return

    statut = init_db(adopter_si_compatible=args.adopter_schema_existant)
    print(f"Initialisation terminée ({statut}).")


if __name__ == "__main__":
    _main()
