-- Run while connected to database "aitogy" as role "aitogy" in pgAdmin.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS alembic_version (
    version_num VARCHAR(32) NOT NULL PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(128) PRIMARY KEY,
    username VARCHAR(128) NOT NULL UNIQUE,
    email VARCHAR(320) UNIQUE,
    display_name VARCHAR(160) NOT NULL DEFAULT '',
    password_hash TEXT,
    role VARCHAR(24) NOT NULL DEFAULT 'member',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE users ADD COLUMN IF NOT EXISTS username VARCHAR(128);
UPDATE users SET username = lower(trim(email)) WHERE username IS NULL OR length(username) = 0;
ALTER TABLE users ALTER COLUMN email DROP NOT NULL;
ALTER TABLE users ALTER COLUMN username SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users(username);

ALTER TABLE users ADD COLUMN IF NOT EXISTS can_view_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS can_manage_fixed_bases BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS can_manage_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE;

CREATE TABLE IF NOT EXISTS devices (
    id VARCHAR(128) PRIMARY KEY,
    name VARCHAR(160) NOT NULL DEFAULT '',
    hostname VARCHAR(255) NOT NULL DEFAULT '',
    platform VARCHAR(80) NOT NULL DEFAULT 'linux',
    architecture VARCHAR(80) NOT NULL DEFAULT '',
    agent_version VARCHAR(80) NOT NULL DEFAULT '',
    status VARCHAR(24) NOT NULL DEFAULT 'offline',
    transport VARCHAR(24) NOT NULL DEFAULT 'none',
    mqtt_connected BOOLEAN NOT NULL DEFAULT FALSE,
    websocket_connected BOOLEAN NOT NULL DEFAULT FALSE,
    device_token_hash VARCHAR(128),
    group_id VARCHAR(128),
    provisioned BOOLEAN NOT NULL DEFAULT FALSE,
    last_seen_at TIMESTAMPTZ,
    capabilities JSONB NOT NULL DEFAULT '{}'::jsonb,
    inventory JSONB NOT NULL DEFAULT '{}'::jsonb,
    tags JSONB NOT NULL DEFAULT '{}'::jsonb,
    inventory_updated_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE devices ADD COLUMN IF NOT EXISTS device_token_hash VARCHAR(128);
ALTER TABLE devices ADD COLUMN IF NOT EXISTS group_id VARCHAR(128);
ALTER TABLE devices ADD COLUMN IF NOT EXISTS provisioned BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS inventory JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS tags JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE devices ADD COLUMN IF NOT EXISTS inventory_updated_at TIMESTAMPTZ;

CREATE TABLE IF NOT EXISTS commands (
    id VARCHAR(64) PRIMARY KEY,
    device_id VARCHAR(128) NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    command_type VARCHAR(80) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(24) NOT NULL DEFAULT 'queued',
    transport VARCHAR(24) NOT NULL DEFAULT 'none',
    issued_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    acknowledged_at TIMESTAMPTZ,
    result JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS agent_events (
    id BIGSERIAL PRIMARY KEY,
    device_id VARCHAR(128) NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    event_type VARCHAR(80) NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_events (
    id BIGSERIAL PRIMARY KEY,
    action VARCHAR(120) NOT NULL,
    actor_id VARCHAR(128) NOT NULL DEFAULT 'system',
    actor_email VARCHAR(320) NOT NULL DEFAULT 'system',
    device_id VARCHAR(128) REFERENCES devices(id) ON DELETE SET NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS networks (
    id VARCHAR(128) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    owner_id VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS device_groups (
    id VARCHAR(128) PRIMARY KEY,
    network_id VARCHAR(128) NOT NULL REFERENCES networks(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_device_groups_network_name UNIQUE (network_id, name)
);

CREATE TABLE IF NOT EXISTS network_members (
    id BIGSERIAL PRIMARY KEY,
    network_id VARCHAR(128) NOT NULL REFERENCES networks(id) ON DELETE CASCADE,
    user_id VARCHAR(128) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(24) NOT NULL DEFAULT 'member',
    sudo_allowed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_network_membership UNIQUE (network_id, user_id)
);

CREATE TABLE IF NOT EXISTS network_invitations (
    id VARCHAR(128) PRIMARY KEY,
    network_id VARCHAR(128) NOT NULL REFERENCES networks(id) ON DELETE CASCADE,
    email VARCHAR(320) NOT NULL,
    role VARCHAR(24) NOT NULL DEFAULT 'member',
    status VARCHAR(24) NOT NULL DEFAULT 'pending',
    created_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    responded_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS pairing_tokens (
    id VARCHAR(128) PRIMARY KEY,
    token_hash VARCHAR(128) NOT NULL UNIQUE,
    network_id VARCHAR(128) NOT NULL REFERENCES networks(id) ON DELETE CASCADE,
    group_id VARCHAR(128) NOT NULL REFERENCES device_groups(id) ON DELETE CASCADE,
    created_by VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    device_id VARCHAR(128) REFERENCES devices(id) ON DELETE SET NULL
);

DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        WHERE t.relname = 'devices'
          AND c.contype = 'f'
          AND pg_get_constraintdef(c.oid) LIKE
              'FOREIGN KEY (group_id) REFERENCES device_groups(id)%'
    ) THEN
        ALTER TABLE devices ADD CONSTRAINT fk_devices_group_id
        FOREIGN KEY (group_id) REFERENCES device_groups(id) ON DELETE SET NULL;
    END IF;
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
ALTER TABLE network_members ADD COLUMN IF NOT EXISTS sudo_allowed BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE network_members ADD COLUMN IF NOT EXISTS can_manage_fixed_bases BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE network_members ADD COLUMN IF NOT EXISTS can_manage_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE;

CREATE INDEX IF NOT EXISTS ix_devices_status_last_seen
    ON devices(status, last_seen_at DESC);
CREATE INDEX IF NOT EXISTS ix_commands_device_issued
    ON commands(device_id, issued_at DESC);
CREATE INDEX IF NOT EXISTS ix_commands_status_expires
    ON commands(status, expires_at);
CREATE INDEX IF NOT EXISTS ix_agent_events_device_received
    ON agent_events(device_id, received_at DESC);
CREATE INDEX IF NOT EXISTS ix_audit_events_created
    ON audit_events(created_at DESC);
CREATE INDEX IF NOT EXISTS ix_device_groups_network
    ON device_groups(network_id);
CREATE INDEX IF NOT EXISTS ix_network_members_user
    ON network_members(user_id);
CREATE INDEX IF NOT EXISTS ix_network_invitations_email_status
    ON network_invitations(email, status);
CREATE INDEX IF NOT EXISTS ix_pairing_tokens_expires
    ON pairing_tokens(expires_at);

CREATE TABLE IF NOT EXISTS remote_sessions (
    id VARCHAR(128) PRIMARY KEY,
    device_id VARCHAR(128) NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    user_id VARCHAR(128) REFERENCES users(id) ON DELETE SET NULL,
    token_hash VARCHAR(128) NOT NULL UNIQUE,
    privileged BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_remote_sessions_device_active
    ON remote_sessions(device_id, expires_at);

UPDATE alembic_version SET version_num = '0006_base_permissions'
WHERE version_num IN ('0001_initial', '0002_device_features', '0003_workspace', '0004_remote_sessions', '0005_usernames')
  AND (SELECT COUNT(*) FROM alembic_version) = 1;
INSERT INTO alembic_version(version_num)
SELECT '0006_base_permissions' WHERE NOT EXISTS (SELECT 1 FROM alembic_version);

SELECT current_database() AS database_name,
       current_user AS database_user,
       COUNT(*) AS table_count
FROM information_schema.tables
WHERE table_schema = 'public';

-- Versioned Base application binaries; deleted rows prevent GitHub sync resurrection.
CREATE TABLE IF NOT EXISTS base_firmware_releases (
    version VARCHAR(32) PRIMARY KEY,
    content BYTEA,
    size BIGINT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    uploaded_at TIMESTAMPTZ NOT NULL,
    uploaded_by VARCHAR(160) NOT NULL,
    source_url TEXT,
    deleted_at TIMESTAMPTZ
);

-- Versioned Rover application binaries; deleted rows prevent GitHub sync resurrection.
CREATE TABLE IF NOT EXISTS rover_firmware_releases (
    version VARCHAR(32) PRIMARY KEY,
    content BYTEA,
    size BIGINT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    uploaded_at TIMESTAMPTZ NOT NULL,
    uploaded_by VARCHAR(160) NOT NULL,
    source_url TEXT,
    deleted_at TIMESTAMPTZ
);
