-- Platform database initialization
-- Creates the airflow database alongside the main platform database

CREATE DATABASE airflow;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE demand_platform TO platform_user;
GRANT ALL PRIVILEGES ON DATABASE airflow TO platform_user;

-- Enable extensions
\c demand_platform
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

\c airflow
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
