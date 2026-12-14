#!/usr/bin/env bash
set -euo pipefail

# Run only against the disposable PostgreSQL service created by CI.
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres PGPASSWORD=connect_test
for state in empty old current future; do
    db="schema_${state}_connect_test"
    createdb "$db"
    case "$state" in
        old) revision=0005_usernames ;;
        current) revision=0006_base_permissions ;;
        future) revision=9999_future ;;
        *) revision= ;;
    esac
    if [[ -n "$revision" ]]; then
        psql -X -v ON_ERROR_STOP=1 -d "$db" -c 'CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)' >/dev/null
        psql -X -v ON_ERROR_STOP=1 -d "$db" -v revision="$revision" -c "INSERT INTO alembic_version VALUES ('$revision')" >/dev/null
    fi
    for iteration in 1 2; do
        psql -X -v ON_ERROR_STOP=1 -d "$db" -f aitogy.click/backend/sql/002_schema.sql >/dev/null
        binary_type=$(psql -X -At -d "$db" -c "SELECT data_type FROM information_schema.columns WHERE table_name = 'base_firmware_releases' AND column_name = 'content'")
        [[ "$binary_type" == bytea ]] || { echo 'Firmware BIN column missing'; exit 1; }
        rover_binary_type=$(psql -X -At -d "$db" -c "SELECT data_type FROM information_schema.columns WHERE table_name = 'rover_firmware_releases' AND column_name = 'content'")
        [[ "$rover_binary_type" == bytea ]] || { echo 'Rover BIN column missing'; exit 1; }
        expected=0006_base_permissions
        [[ "$state" == future ]] && expected=9999_future
        actual=$(psql -X -At -d "$db" -c 'SELECT version_num FROM alembic_version')
        [[ "$actual" == "$expected" ]] || { echo "Unexpected revision for $state: $actual"; exit 1; }
        if [[ "$state" == empty && "$iteration" == 1 ]]; then
            psql -X -v ON_ERROR_STOP=1 -d "$db" -c "INSERT INTO users (id, username, email) VALUES ('sample', '', 'Sample@Example.com')" >/dev/null
        elif [[ "$state" == empty ]]; then
            username=$(psql -X -At -d "$db" -c "SELECT username FROM users WHERE id = 'sample'")
            [[ "$username" == sample@example.com ]] || { echo 'Username migration failed'; exit 1; }
        fi
    done
    if [[ "$state" == empty || "$state" == current ]]; then
        if [[ "$state" == current ]]; then
            # Simulate a 0006 deployment predating the firmware tables.
            psql -X -v ON_ERROR_STOP=1 -d "$db" -c 'DROP TABLE base_firmware_releases, rover_firmware_releases' >/dev/null
        else
            psql -X -v ON_ERROR_STOP=1 -d "$db" -c "INSERT INTO base_firmware_releases VALUES ('v1.0.0', decode('e901', 'hex'), 2, repeat('a',64), now(), 'CI', NULL, NULL)" >/dev/null
        fi
        (cd aitogy.click && DATABASE_URL="postgresql+asyncpg://postgres:connect_test@127.0.0.1:5432/$db" python -m alembic -c backend/alembic.ini upgrade head)
        [[ "$(psql -X -At -d "$db" -c 'SELECT version_num FROM alembic_version')" == 0009_rover_firmware_releases ]]
        [[ "$(psql -X -At -d "$db" -c "SELECT COUNT(*) FROM information_schema.tables WHERE table_name IN ('base_firmware_releases', 'rover_firmware_releases')")" == 2 ]]
        if [[ "$state" == empty ]]; then
            [[ "$(psql -X -At -d "$db" -c "SELECT encode(content, 'hex') FROM base_firmware_releases WHERE version = 'v1.0.0'")" == e901 ]]
        fi
    fi
    dropdb "$db"
done
