
CREATE OR REPLACE FUNCTION
feature_store.backfill_features(

    p_week_from INTEGER DEFAULT 3,
    p_week_to INTEGER DEFAULT 100

)
RETURNS BIGINT
LANGUAGE plpgsql
AS $$
DECLARE
    affected_rows BIGINT;

BEGIN

    IF p_week_from < 3
       OR p_week_to < p_week_from THEN

        RAISE EXCEPTION
            'Некорректный диапазон недель';

    END IF;

    -- Рассчитываем исторические признаки.
    -- Фильтрация диапазона выполняется после
    -- оконных вычислений, чтобы не потерять историю.

    WITH historical AS (

        SELECT
            *,

            LAG(clicks_current, 1)
                OVER student_window AS clicks_lag1,

            LAG(clicks_current, 2)
                OVER student_window AS clicks_lag2,

            LAG(clicks_current, 3)
                OVER student_window AS clicks_lag3,

            LAG(week, 3)
                OVER student_window AS week_lag3,

            AVG(clicks_current)
                OVER rolling_window AS clicks_mean4,

            STDDEV_POP(clicks_current)
                OVER rolling_window AS clicks_std4,

            COUNT(*)
                OVER rolling_window AS history_count

        FROM enriched.student_weekly

        WINDOW

            student_window AS (
                PARTITION BY
                    code_module,
                    code_presentation,
                    id_student
                ORDER BY week
            ),

            rolling_window AS (
                PARTITION BY
                    code_module,
                    code_presentation,
                    id_student
                ORDER BY week
                ROWS BETWEEN 3 PRECEDING
                AND CURRENT ROW
            )
    )

    INSERT INTO feature_store.student_features_history (

        code_module,
        code_presentation,
        id_student,
        week,
        week_start,
        week_end,
        clicks_current,
        clicks_lag1,
        clicks_lag2,
        clicks_lag3,
        clicks_mean4,
        clicks_std4,
        clicks_trend,
        active_days,
        unique_resources,
        clicks_per_active_day,
        inactive_days,
        course_progress

    )

    SELECT
        code_module,
        code_presentation,
        id_student,
        week,
        week_start,
        week_end,
        clicks_current,
        clicks_lag1,
        clicks_lag2,
        clicks_lag3,

        clicks_mean4::DOUBLE PRECISION,
        clicks_std4::DOUBLE PRECISION,

        (clicks_current - clicks_lag1)
            ::DOUBLE PRECISION
            / (clicks_lag1 + 1),

        active_days,
        unique_resources,
        clicks_per_active_day,
        inactive_days,
        course_progress

    FROM historical

    WHERE history_count = 4
      AND week - week_lag3 = 3
      AND week BETWEEN p_week_from AND p_week_to

    ON CONFLICT (
        code_module,
        code_presentation,
        id_student,
        week
    )

    DO UPDATE SET

        week_start = EXCLUDED.week_start,
        week_end = EXCLUDED.week_end,
        clicks_current = EXCLUDED.clicks_current,
        clicks_lag1 = EXCLUDED.clicks_lag1,
        clicks_lag2 = EXCLUDED.clicks_lag2,
        clicks_lag3 = EXCLUDED.clicks_lag3,
        clicks_mean4 = EXCLUDED.clicks_mean4,
        clicks_std4 = EXCLUDED.clicks_std4,
        clicks_trend = EXCLUDED.clicks_trend,
        active_days = EXCLUDED.active_days,
        unique_resources = EXCLUDED.unique_resources,

        clicks_per_active_day =
            EXCLUDED.clicks_per_active_day,

        inactive_days = EXCLUDED.inactive_days,
        course_progress = EXCLUDED.course_progress,
        loaded_at = CURRENT_TIMESTAMP;

    GET DIAGNOSTICS affected_rows = ROW_COUNT;

    RETURN affected_rows;

END;
$$;
