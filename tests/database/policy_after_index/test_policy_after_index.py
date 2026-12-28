import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import create_policy_search  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.policy_after_index import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

VISIBLE = """
current_setting('app.tenant', true) <> ''
AND (tenant = current_setting('app.tenant', true) OR shared
     OR EXISTS (SELECT 1 FROM guest WHERE guest.doc_id = doc.id
                AND guest.tenant = current_setting('app.tenant', true)))
"""


class World:
    def __init__(self, db, connection):
        self.db, self.connection = db, connection
        self.role, self.other = f"{db.name}_app", f"{db.name}_other"

    def allow(self, table="doc"):
        for role in (self.role, self.other):
            self.connection.execute(f"GRANT SELECT ON {table} TO {role}")

    def create(self, name="doc_search", **options):
        options = {
            "columns": ("id", "tenant", "body"),
            "match_column": "words",
            "identity": "app.tenant",
            "role": self.role,
            **options,
        }
        create_policy_search(self.connection, name, options.pop("table", "doc"), **options)

    def become(self, role, tenant=None):
        self.connection.execute(f"SET ROLE {role}")
        if tenant is not None:
            self.connection.execute("SELECT set_config('app.tenant', %s, false)", (tenant,))

    def usual(self, wanted, columns=("id", "tenant", "body")):
        return sorted(
            baseline.policy_search(self.connection, "doc", columns, "words", wanted), key=str
        )

    def found(self, wanted):
        query = "SELECT * FROM doc_search(%s::tsquery)"
        return sorted(self.connection.execute(query, (wanted,)).fetchall(), key=str)


@pytest.fixture
def world():
    with scratch() as db:
        with db.connect() as connection:
            place = World(db, connection)
            connection.execute(
                "CREATE TABLE doc (id bigint PRIMARY KEY, tenant text, shared boolean, body text,"
                " secret text, words tsvector GENERATED ALWAYS AS"
                " (to_tsvector('simple', coalesce(body, ''))) STORED);"
                "CREATE TABLE guest (doc_id bigint, tenant text);"
                "INSERT INTO doc (id, tenant, shared, body)"
                " SELECT n, CASE WHEN n % 11 = 0 THEN NULL ELSE 't' || n % 4 END,"
                "  CASE n % 9 WHEN 0 THEN true WHEN 1 THEN NULL ELSE false END,"
                "  CASE WHEN n % 17 = 0 THEN NULL ELSE 'word' || n % 40 || ' common' END"
                " FROM generate_series(1, 900) n;"
                "INSERT INTO guest SELECT n, 't3' FROM generate_series(1, 900, 6) n;"
                "CREATE INDEX ON doc USING gin (words); CREATE INDEX ON guest (doc_id);"
                "ANALYZE doc; ALTER TABLE doc ENABLE ROW LEVEL SECURITY"
            )
            connection.execute(f"CREATE POLICY see ON doc FOR SELECT USING ({VISIBLE})")
            for role in (place.role, place.other):
                connection.execute(f"CREATE ROLE {role}; GRANT USAGE ON SCHEMA {db.name} TO {role}")
            place.allow()
            place.allow("guest")
            try:
                yield place
            finally:
                connection.execute("RESET ROLE")
                for role in (place.role, place.other):
                    connection.execute(f"DROP OWNED BY {role} CASCADE; DROP ROLE {role}")
        assert db.none_left()


def test_every_caller_gets_exactly_what_the_policy_gives(world):
    world.create()
    seen = {}
    world.become(world.role)
    queries = ("'word7'", "'common'", "'common' & !'word7'", "'word7' | 'word9'", "'nothing'")
    for tenant in (None, "", "t0", "t1", "t2", "t3", "stranger", "t1' OR true --"):
        world.become(world.role, tenant)
        for wanted in queries:
            usual = world.usual(wanted)
            assert world.found(wanted) == usual, (tenant, wanted)
            seen[tenant, wanted] = len(usual)
    assert seen[None, "'common'"] == seen["", "'common'"] == 0
    assert 0 < seen["stranger", "'common'"] < seen["t0", "'common'"] < seen["t3", "'common'"]


def test_the_index_is_used_and_the_policy_alone_does_not_use_it(world):
    world.create()
    world.become(world.role, "t1")
    world.connection.execute("SET enable_seqscan = off")  # nobody reads it all who need not
    query = "SELECT seq_scan, idx_scan FROM pg_stat_xact_user_tables WHERE relid = 'doc'::regclass"

    def scans(search):
        with world.connection.transaction():
            before = world.connection.execute(query).fetchone()
            search("'word7'")
            after = world.connection.execute(query).fetchone()
        return after[0] - before[0], after[1] - before[1]

    assert scans(world.usual) == (1, 0)
    assert scans(world.found) == (0, 1)


def test_without_an_identity_there_are_no_rows_even_if_the_policy_is_careless(world):
    world.connection.execute("ALTER POLICY see ON doc USING (shared)")
    world.create()
    world.become(world.role)
    assert len(world.usual("'common'")) > 0
    assert world.found("'common'") == []
    world.become(world.role, "")
    assert world.found("'common'") == []
    world.become(world.role, "anybody")
    assert world.found("'common'") == world.usual("'common'") != []


def test_only_the_role_may_call_it(world):
    world.create()
    world.become(world.other, "t1")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="doc_search"):
        world.found("'common'")


def test_a_caller_cannot_slip_in_objects_of_its_own(world):
    world.create()
    schema = world.db.name
    world.become(world.role, "t1")
    expected = world.usual("'word7'")
    world.connection.execute(
        "CREATE TEMP TABLE doc (id bigint, tenant text, shared boolean, body text, words tsvector);"
        "CREATE TEMP TABLE guest (doc_id bigint, tenant text);"
        "CREATE FUNCTION pg_temp.current_setting(text, boolean) RETURNS text"
        " LANGUAGE sql AS 'SELECT ''t2''::text'"
    )
    world.connection.execute(f"SET search_path = pg_temp, {schema}, pg_catalog")
    rows = world.connection.execute(f"SELECT * FROM {schema}.doc_search('word7')").fetchall()
    assert sorted(rows, key=str) == expected != []


def test_it_runs_as_the_owner_of_the_table_and_shows_only_the_chosen_columns(world):
    world.connection.execute(f"GRANT CREATE ON SCHEMA {world.db.name} TO {world.other}")
    world.connection.execute(f"ALTER TABLE doc OWNER TO {world.other}")
    world.create(columns=("id",))
    owner, setting = world.connection.execute(
        "SELECT pg_get_userbyid(proowner), proconfig FROM pg_proc WHERE proname = 'doc_search'"
    ).fetchone()
    assert owner == world.other and setting == ["search_path=pg_catalog, pg_temp"]
    world.become(world.role, "t1")
    assert world.found("'word7'") == world.usual("'word7'", ("id",)) != []


def test_it_can_be_created_again_after_the_policy_changed(world):
    world.create()
    world.connection.execute(
        "ALTER POLICY see ON doc USING (tenant = current_setting('app.tenant', true))"
    )
    world.create(columns=("tenant", "id"))
    world.become(world.role, "t1")
    rows = world.found("'common'")
    assert rows == world.usual("'common'", ("tenant", "id"))
    assert {tenant for tenant, _ in rows} == {"t1"}


def test_creating_it_changes_nothing_else(world):
    before = world.connection.execute("SHOW search_path").fetchone()
    with world.connection.transaction():
        world.create()
        assert world.connection.execute("SHOW search_path").fetchone() == before
    assert world.connection.execute("SHOW search_path").fetchone() == before


def test_a_table_for_which_it_would_be_wrong_is_refused(world):
    cases = (
        ("DROP POLICY see ON doc", "0 policies"),
        ("CREATE POLICY more ON doc USING (true)", "2 policies"),
        ("ALTER POLICY see ON doc USING (tenant = current_user)", "current user"),
        ('ALTER POLICY see ON doc USING (tenant = "current_user"())', "current user"),
        ("ALTER POLICY see ON doc USING (tenant = user)", "current user"),
        (f"ALTER POLICY see ON doc TO {world.other}", "does not let"),
        ("ALTER TABLE doc DISABLE ROW LEVEL SECURITY", "must have"),
        ("ALTER TABLE doc FORCE ROW LEVEL SECURITY", "not FORCE"),
        (f"REVOKE SELECT ON doc FROM {world.role}", "may not read id, tenant, body"),
    )
    for change, reason in cases:
        with world.connection.transaction(force_rollback=True):
            world.connection.execute(change)
            with pytest.raises(ValueError, match=reason):
                world.create()
    for columns in ((), ("id", "id"), ("id", "nothing")):
        with pytest.raises(ValueError, match="different columns"):
            world.create(columns=columns)
    with pytest.raises(ValueError, match="no table nowhere"):
        world.create(table="nowhere")
    name = f"{world.db.name}.doc_search"
    assert world.connection.execute("SELECT to_regproc(%s)", (name,)).fetchone() == (None,)


def test_the_word_user_in_a_text_or_a_name_is_no_reason_to_refuse(world):
    world.connection.execute('ALTER TABLE doc RENAME COLUMN secret TO "user"')
    world.connection.execute(
        "ALTER POLICY see ON doc USING"
        " (\"user\" IS NULL AND current_setting('app.tenant', true) <> 'the current_user')"
    )
    world.create()
