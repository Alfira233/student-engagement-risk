
CREATE TABLE IF NOT EXISTS
feature_store.external_dataset_metadata (
    dataset_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    sections JSONB,
    retrieved_at TIMESTAMPTZ NOT NULL,
    html_sha256 TEXT NOT NULL

);


CREATE OR REPLACE VIEW
feature_store.student_features_with_context AS

SELECT
    f.*,
    m.dataset_id,
    m.source_url,
    m.title AS dataset_title,
    m.retrieved_at AS metadata_retrieved_at,
    -- Дополнительная контекстная информация.
    m.description AS dataset_description,
    m.sections AS dataset_sections,
    m.html_sha256 AS source_checksum

FROM feature_store.student_features_history f
CROSS JOIN
    feature_store.external_dataset_metadata m
WHERE m.dataset_id = 'OULAD';
