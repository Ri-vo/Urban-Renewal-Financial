-- Apply once in a transaction to the Business database.
CREATE SCHEMA management;

CREATE TABLE management.projects (
    project_id text PRIMARY KEY CHECK (project_id ~ '^[0-9a-f]{32}$'),
    proposal_id text NOT NULL UNIQUE,
    registration_order bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    baseline_version integer NOT NULL CHECK (baseline_version > 0),
    forecast_version integer NOT NULL CHECK (forecast_version > 0),
    payload json NOT NULL CHECK (json_typeof(payload) = 'object')
);

CREATE TABLE management.baselines (
    project_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    payload json NOT NULL CHECK (json_typeof(payload) = 'object'),
    PRIMARY KEY (project_id, version)
);

CREATE TABLE management.forecasts (
    project_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    snapshot json NOT NULL CHECK (json_typeof(snapshot) = 'object'),
    PRIMARY KEY (project_id, version)
);

CREATE TABLE management.change_events (
    project_id text NOT NULL,
    position bigint NOT NULL CHECK (position > 0),
    event_id text NOT NULL UNIQUE,
    payload json NOT NULL CHECK (json_typeof(payload) = 'object'),
    PRIMARY KEY (project_id, position)
);
