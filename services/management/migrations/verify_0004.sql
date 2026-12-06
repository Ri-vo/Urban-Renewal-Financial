-- Run with psql -v ON_ERROR_STOP=1 in a disposable DB after 0001-0004 as migration owner.
BEGIN;
DO $test$
BEGIN
    INSERT INTO management.milestones (project_id, milestone_id, name, category, status)
        VALUES ('p', 'a', 'Funding', 'finance', 'planned'), ('p', 'b', 'Start', 'work', 'planned');
    INSERT INTO management.milestone_baselines VALUES ('p', 'a', 1, NULL);
    INSERT INTO management.milestone_dependencies VALUES ('p', 'b', 'a', 1);
    INSERT INTO management.risks
        (project_id, risk_id, cause, impact, status, action_status, resolution_evidence, created_at, updated_at)
        VALUES ('p', 'r', 'Delay', 'Review', 'closed', 'done', 'evidence-1', now(), now());
    INSERT INTO management.actual_entries
        (project_id, month, revision, account_key, status, amount_krw, baseline_version)
        VALUES ('p', '2026-11-01', 1, 'cost', 'confirmed', 0, 1),
               ('p', '2026-11-01', 1, 'sales', 'missing', NULL, 1),
               ('p', '2026-11-01', 2, 'cost', 'unsupported', NULL, 1);

    IF EXISTS (SELECT 1 FROM management.actual_entries WHERE project_id = 'p'
               AND month = '2026-11-01' AND revision = 2 AND account_key = 'sales') THEN
        RAISE EXCEPTION 'Monthly revision incorrectly includes a prior account';
    END IF;
    BEGIN
        INSERT INTO management.milestone_dependencies VALUES ('p', 'a', 'a', 1);
        RAISE EXCEPTION 'Self dependency accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO management.milestone_dependencies VALUES ('p', 'b', 'a', 2);
        RAISE EXCEPTION 'Duplicate dependency accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        UPDATE management.risks SET resolution_evidence = NULL WHERE project_id = 'p' AND risk_id = 'r';
        RAISE EXCEPTION 'Closed risk without evidence accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        UPDATE management.actual_entries SET amount_krw = 0 WHERE account_key = 'sales';
        RAISE EXCEPTION 'Missing value with a number accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        UPDATE management.actual_entries SET amount_krw = 1.5 WHERE account_key = 'cost' AND revision = 1;
        RAISE EXCEPTION 'Fractional KRW amount accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END
$test$;
ROLLBACK;
