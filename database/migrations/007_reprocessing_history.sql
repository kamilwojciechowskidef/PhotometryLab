CREATE TABLE photolab.reprocessing_history (
    file_id bigint NOT NULL REFERENCES photolab.photometry_files(id),
    processing_version text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    previous_photometry jsonb NOT NULL,
    previous_file_state jsonb NOT NULL,
    previous_features jsonb NOT NULL,
    previous_feature_errors jsonb NOT NULL,
    PRIMARY KEY (file_id, processing_version)
);
