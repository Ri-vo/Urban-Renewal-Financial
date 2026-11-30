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
-- Preserve table-level UPDATE for the existing SHARE ROW EXCLUSIVE lock.
-- RLS denies access in a connection without the explicit transaction scope.
-- Scope is set by the trusted repository, not a client-supplied owner.
ALTER TABLE management.projects ENABLE ROW LEVEL SECURITY;
CREATE POLICY projects_workspace ON management.projects TO peak_management_app
    USING (current_setting('peak.workspace_scope', true) = 'scope:' || workspace_id)
    WITH CHECK (current_setting('peak.workspace_scope', true) = 'scope:' || workspace_id);
ALTER TABLE management.baselines ENABLE ROW LEVEL SECURITY;
CREATE POLICY baselines_workspace ON management.baselines TO peak_management_app
    USING (EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = baselines.project_id))
    WITH CHECK (EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = baselines.project_id));
ALTER TABLE management.forecasts ENABLE ROW LEVEL SECURITY;
CREATE POLICY forecasts_workspace ON management.forecasts TO peak_management_app
    USING (EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = forecasts.project_id))
    WITH CHECK (EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = forecasts.project_id));
ALTER TABLE management.change_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY changes_workspace ON management.change_events TO peak_management_app
    USING (EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = change_events.project_id))
    WITH CHECK (EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = change_events.project_id));
-- Never allow the app to change the security owner of an existing project,
-- even if an SQL operation attempted to update its transaction scope.
CREATE FUNCTION management.prevent_workspace_change() RETURNS trigger
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.workspace_id IS DISTINCT FROM OLD.workspace_id THEN
        RAISE insufficient_privilege USING MESSAGE = 'Project workspace is immutable';
    END IF;
    RETURN NEW;
END;
$function$;
CREATE TRIGGER project_workspace_immutable
BEFORE UPDATE OF workspace_id ON management.projects
FOR EACH ROW EXECUTE FUNCTION management.prevent_workspace_change();
