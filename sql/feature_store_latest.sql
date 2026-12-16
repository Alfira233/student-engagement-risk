
CREATE OR REPLACE VIEW
feature_store.latest_student_features AS

SELECT DISTINCT ON (
    code_module,
    code_presentation,
    id_student
)

    *

FROM feature_store.student_features_history

ORDER BY
    code_module,
    code_presentation,
    id_student,
    week DESC;
