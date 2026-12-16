
CREATE SCHEMA IF NOT EXISTS enriched;

DROP TABLE IF EXISTS enriched.student_weekly;
CREATE TABLE enriched.student_weekly AS

WITH eligible_weeks AS (
    SELECT
        r.code_module,
        r.code_presentation,
        r.id_student,
        c.module_presentation_length,
        w.week,
        w.week * 7 AS week_start,
        w.week * 7 + 6 AS week_end

    FROM cleaned.student_registration r

    INNER JOIN cleaned.courses c
        ON c.code_module = r.code_module
        AND c.code_presentation = r.code_presentation

    INNER JOIN cleaned.student_info s
        ON s.code_module = r.code_module
        AND s.code_presentation = r.code_presentation
        AND s.id_student = r.id_student

    CROSS JOIN LATERAL generate_series(0, c.module_presentation_length / 7 - 1 ) AS w(week)

    WHERE r.date_registration IS NOT NULL
      AND r.date_registration <= w.week * 7
      AND (
          r.date_unregistration IS NULL
          OR r.date_unregistration > w.week * 7 + 6
      )

),

weekly_activity AS (

    SELECT
        code_module,
        code_presentation,
        id_student,
        date / 7 AS week,

        SUM(sum_click)::BIGINT AS clicks_current,

        COUNT(DISTINCT date) FILTER (
            WHERE sum_click > 0
        )::INTEGER AS active_days,

        COUNT(DISTINCT id_site) FILTER (
            WHERE sum_click > 0
        )::INTEGER AS unique_resources

    FROM cleaned.student_vle

    WHERE date >= 0

    GROUP BY
        code_module,
        code_presentation,
        id_student,
        date / 7

),

combined AS (

    SELECT
        e.code_module,
        e.code_presentation,
        e.id_student,

        e.module_presentation_length,

        e.week,
        e.week_start,
        e.week_end,

        COALESCE(a.clicks_current, 0) AS clicks_current,
        COALESCE(a.active_days, 0) AS active_days,
        COALESCE(a.unique_resources, 0) AS unique_resources

    FROM eligible_weeks e

    LEFT JOIN weekly_activity a
        ON a.code_module = e.code_module
        AND a.code_presentation = e.code_presentation
        AND a.id_student = e.id_student
        AND a.week = e.week

)

SELECT
    *,
    7 - active_days AS inactive_days,

    CASE
        WHEN active_days > 0
        THEN clicks_current::DOUBLE PRECISION / active_days
        ELSE 0.0

    END AS clicks_per_active_day,
    (week_end + 1)::DOUBLE PRECISION / module_presentation_length  AS course_progress

FROM combined;
