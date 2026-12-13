from pathlib import Path

from photolab.database import migration_files


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / 'database/migrations/008_manufacturer_search_values.sql'
ROLLBACK = ROOT / 'database/rollback/008_manufacturer_search_values.sql'


def test_manufacturer_metadata_migration_is_registered_and_transactional():
    versions = [path.name for path in migration_files(ROOT / 'database/migrations')]
    assert MIGRATION.name in versions
    sql = MIGRATION.read_text(encoding='utf-8')
    assert 'LOCK TABLE photolab.photometries IN SHARE ROW EXCLUSIVE MODE' in sql
    assert 'PRIMARY KEY (display_name, search_value)' in sql
    assert 'CHECK (source_count > 0)' in sql
    assert 'GROUP BY trim(data->>\'manufacturer\'), lower(data->>\'manufacturer\')' in sql
    assert 'AFTER INSERT OR UPDATE OR DELETE' in sql
    assert 'ON CONFLICT (display_name, search_value)' in sql


def test_manufacturer_metadata_decrement_deletes_at_one_and_has_rollback():
    sql = MIGRATION.read_text(encoding='utf-8')
    assert 'AND source_count > 1' in sql
    assert 'AND source_count = 1' in sql
    assert 'RAISE EXCEPTION' in sql

    rollback = ROLLBACK.read_text(encoding='utf-8')
    assert 'DROP TRIGGER photometries_manufacturer_search_values_trg' in rollback
    assert 'DROP FUNCTION photolab.maintain_manufacturer_search_values()' in rollback
    assert 'DROP TABLE photolab.manufacturer_search_values' in rollback
    assert "DELETE FROM photolab.schema_migrations WHERE version = '008'" in rollback
