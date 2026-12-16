
CREATE UNIQUE INDEX IF NOT EXISTS
idx_student_weekly_key

ON enriched.student_weekly (
    code_module,
    code_presentation,
    id_student,
    week
);

ANALYZE enriched.student_weekly;
