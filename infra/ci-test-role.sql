-- Only for the isolated, temporary CI cluster. Never grant CREATEDB to shop_app.
\getenv test_password CI_DB_PASSWORD
CREATE ROLE shop_ci_test LOGIN NOSUPERUSER CREATEDB NOCREATEROLE NOINHERIT
    NOREPLICATION NOBYPASSRLS PASSWORD :'test_password';

CREATE DATABASE shop_scope_test OWNER shop_ci_test;
REVOKE ALL ON DATABASE shop_scope_test FROM PUBLIC;
GRANT CONNECT ON DATABASE shop_scope_test TO shop_app;
