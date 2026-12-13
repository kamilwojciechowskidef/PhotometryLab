-- Compact, transactionally maintained source for the manufacturer picker.
-- The migration runner wraps this file and version marker in one transaction.
LOCK TABLE photolab.photometries IN SHARE ROW EXCLUSIVE MODE;

CREATE TABLE photolab.manufacturer_search_values (
    display_name text NOT NULL,
    search_value text NOT NULL,
    source_count bigint NOT NULL CHECK (source_count > 0),
    PRIMARY KEY (display_name, search_value)
);

INSERT INTO photolab.manufacturer_search_values (display_name, search_value, source_count)
SELECT trim(data->>'manufacturer'), lower(data->>'manufacturer'), count(*)
FROM photolab.photometries
WHERE trim(coalesce(data->>'manufacturer', '')) <> ''
GROUP BY trim(data->>'manufacturer'), lower(data->>'manufacturer');

CREATE FUNCTION photolab.maintain_manufacturer_search_values()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    old_display text;
    old_search text;
    new_display text;
    new_search text;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        old_display := trim(coalesce(OLD.data->>'manufacturer', ''));
        old_search := lower(OLD.data->>'manufacturer');
    END IF;
    IF TG_OP <> 'DELETE' THEN
        new_display := trim(coalesce(NEW.data->>'manufacturer', ''));
        new_search := lower(NEW.data->>'manufacturer');
    END IF;

    IF TG_OP = 'UPDATE'
       AND old_display IS NOT DISTINCT FROM new_display
       AND old_search IS NOT DISTINCT FROM new_search THEN
        RETURN NEW;
    END IF;

    IF TG_OP <> 'INSERT' AND old_display <> '' THEN
        UPDATE photolab.manufacturer_search_values
        SET source_count = source_count - 1
        WHERE display_name = old_display AND search_value = old_search
          AND source_count > 1;
        IF NOT FOUND THEN
            DELETE FROM photolab.manufacturer_search_values
            WHERE display_name = old_display AND search_value = old_search
              AND source_count = 1;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'manufacturer metadata count is inconsistent for %', old_display;
            END IF;
        END IF;
    END IF;

    IF TG_OP <> 'DELETE' AND new_display <> '' THEN
        INSERT INTO photolab.manufacturer_search_values (display_name, search_value, source_count)
        VALUES (new_display, new_search, 1)
        ON CONFLICT (display_name, search_value)
        DO UPDATE SET source_count = photolab.manufacturer_search_values.source_count + 1;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER photometries_manufacturer_search_values_trg
AFTER INSERT OR UPDATE OR DELETE ON photolab.photometries
FOR EACH ROW EXECUTE FUNCTION photolab.maintain_manufacturer_search_values();
