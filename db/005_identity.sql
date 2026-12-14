ALTER TABLE customers ADD COLUMN IF NOT EXISTS auth_version integer NOT NULL DEFAULT 1;
CREATE TABLE IF NOT EXISTS account_codes(customer_id bigint NOT NULL REFERENCES customers(id),purpose text NOT NULL CHECK(purpose IN ('verify','reset')),digest char(64) NOT NULL,expires_at timestamptz NOT NULL,attempts integer NOT NULL DEFAULT 0,consumed_at timestamptz,PRIMARY KEY(customer_id,purpose));
CREATE TABLE IF NOT EXISTS staff_mfa(staff_id bigint PRIMARY KEY REFERENCES staff(id),secret text NOT NULL,last_counter bigint NOT NULL DEFAULT -1);
INSERT INTO schema_migrations(version) VALUES(5) ON CONFLICT DO NOTHING;
