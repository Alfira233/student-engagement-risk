
CREATE UNIQUE INDEX IF NOT EXISTS idx_courses_key
ON cleaned.courses (
    code_module, code_presentation
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_student_info_key
ON cleaned.student_info (
    code_module, code_presentation, id_student
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_registration_key
ON cleaned.student_registration (
    code_module, code_presentation, id_student
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_assessments_key
ON cleaned.assessments (
    id_assessment
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_student_assessment_key
ON cleaned.student_assessment (
    id_assessment, id_student
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_vle_key
ON cleaned.vle (
    code_module, code_presentation, id_site
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_student_vle_key
ON cleaned.student_vle (
    code_module, code_presentation,
    id_student, id_site, date
);

CREATE INDEX IF NOT EXISTS idx_student_vle_date
ON cleaned.student_vle (
    code_module, code_presentation,
    id_student, date
);

ANALYZE cleaned.courses;
ANALYZE cleaned.student_info;
ANALYZE cleaned.student_registration;
ANALYZE cleaned.assessments;
ANALYZE cleaned.student_assessment;
ANALYZE cleaned.vle;
ANALYZE cleaned.student_vle;
