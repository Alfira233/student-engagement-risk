
CREATE SCHEMA IF NOT EXISTS feature_store;

CREATE TABLE IF NOT EXISTS
feature_store.student_features_history (

    -- Идентификаторы наблюдения
    code_module TEXT NOT NULL,
    code_presentation TEXT NOT NULL,
    id_student BIGINT NOT NULL,

    -- Временные характеристики
    week INTEGER NOT NULL CHECK (week >= 3),
    week_start INTEGER NOT NULL,
    week_end INTEGER NOT NULL,

    -- Исторические признаки активности
    clicks_current BIGINT NOT NULL
        CHECK (clicks_current >= 0),

    clicks_lag1 BIGINT NOT NULL
        CHECK (clicks_lag1 >= 0),

    clicks_lag2 BIGINT NOT NULL
        CHECK (clicks_lag2 >= 0),

    clicks_lag3 BIGINT NOT NULL
        CHECK (clicks_lag3 >= 0),

    clicks_mean4 DOUBLE PRECISION NOT NULL,
    clicks_std4 DOUBLE PRECISION NOT NULL,
    clicks_trend DOUBLE PRECISION NOT NULL,

    -- Характеристики взаимодействия с LMS
    active_days INTEGER NOT NULL
        CHECK (active_days BETWEEN 0 AND 7),

    unique_resources INTEGER NOT NULL
        CHECK (unique_resources >= 0),

    clicks_per_active_day DOUBLE PRECISION NOT NULL,

    inactive_days INTEGER NOT NULL
        CHECK (inactive_days BETWEEN 0 AND 7),

    course_progress DOUBLE PRECISION NOT NULL
        CHECK (course_progress BETWEEN 0 AND 1),

    -- Технические метаданные
    feature_version TEXT NOT NULL DEFAULT 'v1',

    loaded_at TIMESTAMPTZ NOT NULL
        DEFAULT CURRENT_TIMESTAMP,

    -- Составной первичный ключ
    PRIMARY KEY (
        code_module,
        code_presentation,
        id_student,
        week
    ),

    CHECK (active_days + inactive_days = 7),
    CHECK (week_start = week * 7),
    CHECK (week_end = week_start + 6)
);

-- Индекс для получения последних наблюдений.
CREATE INDEX IF NOT EXISTS idx_fs_latest
ON feature_store.student_features_history (
    code_module,
    code_presentation,
    id_student,
    week DESC
);
