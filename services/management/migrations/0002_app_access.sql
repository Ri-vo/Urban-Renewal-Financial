-- Run once after 0001 with role-creation and object grant privileges.
-- Grant membership separately to
-- an existing app login role. Do not use the schema owner as the app login.
CREATE ROLE peak_management_app NOLOGIN;
GRANT USAGE ON SCHEMA management TO peak_management_app;
GRANT SELECT, INSERT, UPDATE ON management.projects TO peak_management_app;
GRANT SELECT, INSERT ON management.baselines, management.forecasts, management.change_events
    TO peak_management_app;
GRANT USAGE ON SEQUENCE management.projects_registration_order_seq TO peak_management_app;
