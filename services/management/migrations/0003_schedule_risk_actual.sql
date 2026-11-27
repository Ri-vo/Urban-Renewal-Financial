-- Apply after 0001. These tables are not read by the 0001 repository.
CREATE TABLE management.milestones (
    project_id text NOT NULL,
    milestone_id text NOT NULL,
    name text NOT NULL CHECK (btrim(name) <> ''),
    category text NOT NULL CHECK (btrim(category) <> ''),
    status text NOT NULL CHECK (btrim(status) <> ''),
    forecast_date date,
    actual_date date,
    owner text,
    evidence text,
    PRIMARY KEY (project_id, milestone_id)
);

CREATE TABLE management.milestone_baselines (
    project_id text NOT NULL,
    milestone_id text NOT NULL,
    baseline_version integer NOT NULL CHECK (baseline_version > 0),
    baseline_date date,
    PRIMARY KEY (project_id, milestone_id, baseline_version)
);

CREATE TABLE management.milestone_dependencies (
    project_id text NOT NULL,
    milestone_id text NOT NULL,
    predecessor_id text NOT NULL,
    position integer NOT NULL CHECK (position > 0),
    CHECK (milestone_id <> predecessor_id),
    PRIMARY KEY (project_id, milestone_id, predecessor_id),
    UNIQUE (project_id, milestone_id, position)
);

CREATE INDEX milestone_dependencies_predecessor_idx
    ON management.milestone_dependencies (project_id, predecessor_id);

CREATE TABLE management.risks (
    project_id text NOT NULL,
    risk_id text NOT NULL,
    cause text NOT NULL CHECK (btrim(cause) <> ''),
    impact text NOT NULL CHECK (btrim(impact) <> ''),
    status text NOT NULL CHECK (btrim(status) <> ''),
    action_status text NOT NULL CHECK (btrim(action_status) <> ''),
    milestone_id text,
    change_id text,
    finance_ref text,
    owner text,
    due_date date,
    mitigation_action text,
    resolution_evidence text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL,
    CHECK (status <> 'closed' OR
           (resolution_evidence IS NOT NULL AND btrim(resolution_evidence) <> '')),
    PRIMARY KEY (project_id, risk_id)
);

CREATE TABLE management.actual_entries (
    project_id text NOT NULL,
    month date NOT NULL CHECK (extract(day FROM month) = 1),
    revision integer NOT NULL CHECK (revision > 0),
    account_key text NOT NULL,
    status text NOT NULL CHECK (status IN ('confirmed', 'missing', 'unsupported')),
    amount_krw numeric,
    baseline_version integer NOT NULL CHECK (baseline_version > 0),
    comparison_basis jsonb CHECK (jsonb_typeof(comparison_basis) = 'object'),
    evidence text,
    CHECK ((status = 'confirmed' AND amount_krw IS NOT NULL AND
            amount_krw >= 0 AND amount_krw < 'Infinity'::numeric AND amount_krw = trunc(amount_krw))
           OR (status IN ('missing', 'unsupported') AND amount_krw IS NULL)),
    PRIMARY KEY (project_id, month, revision, account_key)
);
