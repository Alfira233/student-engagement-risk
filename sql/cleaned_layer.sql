
DROP TABLE IF EXISTS cleaned.courses;
CREATE TABLE cleaned.courses AS

SELECT DISTINCT
    UPPER(TRIM(code_module)) AS code_module,
    UPPER(TRIM(code_presentation))
        AS code_presentation,
    module_presentation_length

FROM raw.courses

WHERE code_module IS NOT NULL
  AND code_presentation IS NOT NULL
  AND module_presentation_length > 0;


DROP TABLE IF EXISTS cleaned.student_info;
CREATE TABLE cleaned.student_info AS

SELECT DISTINCT
    UPPER(TRIM(code_module)) AS code_module,
    UPPER(TRIM(code_presentation))
        AS code_presentation,
    id_student,
    UPPER(TRIM(gender)) AS gender,
    TRIM(region) AS region,
    TRIM(highest_education)
        AS highest_education,

    COALESCE(
        NULLIF(TRIM(imd_band), ''),
        'Unknown'
    ) AS imd_band,

    TRIM(age_band) AS age_band,
    num_of_prev_attempts,
    studied_credits,
    UPPER(TRIM(disability)) AS disability,
    TRIM(final_result) AS final_result

FROM raw.student_info

WHERE id_student IS NOT NULL
  AND code_module IS NOT NULL
  AND code_presentation IS NOT NULL
  AND (
      num_of_prev_attempts >= 0
      OR num_of_prev_attempts IS NULL
  )
  AND (
      studied_credits >= 0
      OR studied_credits IS NULL
  );


DROP TABLE IF EXISTS cleaned.student_registration;
CREATE TABLE cleaned.student_registration AS

SELECT DISTINCT
    UPPER(TRIM(code_module)) AS code_module,
    UPPER(TRIM(code_presentation))
        AS code_presentation,
    id_student,
    date_registration,
    date_unregistration

FROM raw.student_registration

WHERE id_student IS NOT NULL
  AND code_module IS NOT NULL
  AND code_presentation IS NOT NULL
  AND (
      date_unregistration IS NULL
      OR date_registration IS NULL
      OR date_unregistration >= date_registration
  );


DROP TABLE IF EXISTS cleaned.assessments;
CREATE TABLE cleaned.assessments AS

SELECT DISTINCT *
FROM raw.assessments

WHERE id_assessment IS NOT NULL
  AND code_module IS NOT NULL
  AND code_presentation IS NOT NULL
  AND (
      weight BETWEEN 0 AND 100
      OR weight IS NULL
  );


DROP TABLE IF EXISTS cleaned.student_assessment;
CREATE TABLE cleaned.student_assessment AS

SELECT DISTINCT *
FROM raw.student_assessment

WHERE id_assessment IS NOT NULL
  AND id_student IS NOT NULL
  AND (
      score BETWEEN 0 AND 100
      OR score IS NULL
  );


DROP TABLE IF EXISTS cleaned.vle;
CREATE TABLE cleaned.vle AS

SELECT DISTINCT *
FROM raw.vle

WHERE id_site IS NOT NULL
  AND code_module IS NOT NULL
  AND code_presentation IS NOT NULL;


DROP TABLE IF EXISTS cleaned.student_vle;
CREATE TABLE cleaned.student_vle AS

SELECT DISTINCT
    UPPER(TRIM(code_module)) AS code_module,
    UPPER(TRIM(code_presentation))
        AS code_presentation,
    id_student,
    id_site,
    date,
    sum_click

FROM raw.student_vle

WHERE code_module IS NOT NULL
  AND code_presentation IS NOT NULL
  AND id_student IS NOT NULL
  AND id_site IS NOT NULL
  AND date IS NOT NULL
  AND sum_click IS NOT NULL
  AND sum_click >= 0;
