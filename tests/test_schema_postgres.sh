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
    dropdb "$db"
done
