-- Read-only Postgres login for the Hermes agent. Applied by bin/hermes-monitor-setup
-- (re-run it after an app upgrade adds tables). No password: only "docker exec"
-- on the local socket can use it. Tables holding credentials are not granted.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'hermes_ro') THEN CREATE ROLE hermes_ro LOGIN; END IF;
END $$;
ALTER ROLE hermes_ro SET default_transaction_read_only = on;
GRANT USAGE ON SCHEMA public TO hermes_ro;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM hermes_ro;
DO $$ DECLARE t record; BEGIN
  FOR t IN SELECT c.table_name FROM information_schema.tables c WHERE c.table_schema = 'public'
    AND c.table_name !~* 'token|session|user|auth|secret|key|account|passw|credential|config|setting|social|mfa'
    AND NOT EXISTS (SELECT FROM information_schema.columns k WHERE k.table_schema = 'public'
        AND k.table_name = c.table_name AND k.column_name ~* 'passw|token|secret|api_?key|private_?key|cookie')
  LOOP EXECUTE format('GRANT SELECT ON public.%I TO hermes_ro', t.table_name); END LOOP;
END $$;
