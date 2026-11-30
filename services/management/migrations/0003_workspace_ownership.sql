-- Apply once as migration owner before enabling anonymous public access.
-- Existing records retain the reserved local-only empty workspace.
ALTER TABLE management.projects
    ADD COLUMN workspace_id text NOT NULL DEFAULT ''
    CHECK (workspace_id = '' OR workspace_id ~ '^[0-9a-f]{64}$');
ALTER TABLE management.projects DROP CONSTRAINT projects_proposal_id_key;
ALTER TABLE management.projects
    ADD CONSTRAINT projects_workspace_proposal_key UNIQUE (workspace_id, proposal_id);
CREATE INDEX projects_workspace_order_idx
    ON management.projects (workspace_id, registration_order);
REVOKE UPDATE ON management.projects FROM peak_management_app;
GRANT UPDATE (baseline_version, forecast_version, payload)
    ON management.projects TO peak_management_app;
