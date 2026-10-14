-- Run while connected to the maintenance database (usually "postgres") in
-- pgAdmin. Replace the password before executing.
-- Run these statements separately if pgAdmin keeps a transaction open.
CREATE ROLE aitogy LOGIN PASSWORD 'REPLACE_WITH_A_LONG_RANDOM_PASSWORD';
CREATE DATABASE aitogy OWNER aitogy;
