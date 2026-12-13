-- Run only when the application no longer reads manufacturer_search_values.
BEGIN;
DROP TRIGGER photometries_manufacturer_search_values_trg ON photolab.photometries;
DROP TRIGGER photometries_manufacturer_search_truncate_trg ON photolab.photometries;
DROP FUNCTION photolab.maintain_manufacturer_search_values();
DROP FUNCTION photolab.reject_manufacturer_search_truncate();
DROP TABLE photolab.manufacturer_search_values;
DELETE FROM photolab.schema_migrations WHERE version = '008';
COMMIT;
