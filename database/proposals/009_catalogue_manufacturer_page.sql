-- DRAFT ONLY. Not discovered by python -m photolab.database.
-- Run only after separate approval, with psql autocommit (never -1 / BEGIN).
-- Required variables: approved_database and approve_009=CREATE_CATALOGUE_INDEX_009.
\set ON_ERROR_STOP on
\if :{?approved_database}
\else
  \echo 'Missing approved_database; no DDL executed.'
  \quit 3
\endif
\if :{?approve_009}
\else
  \echo 'Missing explicit approval for proposal 009; no DDL executed.'
  \quit 3
\endif
SELECT current_database() = :'approved_database'
       AND :'approve_009' = 'CREATE_CATALOGUE_INDEX_009'
       AND current_setting('transaction_read_only') = 'off' AS approved_target \gset
\if :approved_target
\else
  \echo 'Wrong target, approval, or read-only connection; no DDL executed.'
  \quit 3
\endif

SELECT (SELECT array_agg(version::text ORDER BY version)
        FROM photolab.schema_migrations) =
       ARRAY['001','002','003','004','005','006','007','008']
       AND to_regclass('photolab.photometries_manufacturer_file_id_idx') IS NULL
       AS clean_preflight \gset
\if :clean_preflight
\else
  \echo 'Unexpected migrations or existing index name; inspect manually.'
  \quit 3
\endif

SET lock_timeout = '5s';
SET statement_timeout = '30min';
CREATE INDEX CONCURRENTLY photometries_manufacturer_file_id_idx
    ON photolab.photometries USING btree
    ((lower(trim(coalesce(data->>'manufacturer', '')))), file_id);

SELECT i.indisvalid AND i.indisready AND i.indislive
       AND NOT i.indisunique AND i.indnkeyatts = 2 AND i.indpred IS NULL
       AND i.indrelid = 'photolab.photometries'::regclass
       AND pg_get_indexdef(i.indexrelid, 2, true) = 'file_id'
       AS valid_index
FROM pg_index i
WHERE i.indexrelid = 'photolab.photometries_manufacturer_file_id_idx'::regclass \gset
\if :valid_index
  INSERT INTO photolab.schema_migrations(version) VALUES ('009');
\else
  \echo 'Index not valid/ready: do not mark 009 applied; inspect before rollback.'
  \quit 3
\endif
SELECT pg_get_indexdef('photolab.photometries_manufacturer_file_id_idx'::regclass);
RESET lock_timeout;
RESET statement_timeout;
