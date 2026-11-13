import os
import psycopg
from psycopg import sql


def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        raise RuntimeError(f"Required environment variable '{name}' is unset.")
    return val


def setup():
    host = os.environ.get("PGHOST", "127.0.0.1")
    port = int(os.environ.get("PGPORT", "5433"))
    admin_user = os.environ.get("PGUSER", "postgres")
    admin_password = _require_env("PGPASSWORD")

    owner_pwd = _require_env("DB_OWNER_PASSWORD")
    app_pwd = _require_env("DB_APP_PASSWORD")
    ingest_pwd = _require_env("DB_INGEST_PASSWORD")
    analytics_pwd = _require_env("DB_ANALYTICS_PASSWORD")

    conn = psycopg.connect(
        dbname="postgres",
        user=admin_user,
        password=admin_password,
        host=host,
        port=port,
        autocommit=True,
    )
    cur = conn.cursor()

    role_statements = [
        ("skillora_owner", sql.SQL("CREATE ROLE skillora_owner WITH LOGIN SUPERUSER PASSWORD {}").format(sql.Literal(owner_pwd))),
        ("skillora_app", sql.SQL("CREATE ROLE skillora_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(sql.Literal(app_pwd))),
        ("skillora_ingest", sql.SQL("CREATE ROLE skillora_ingest WITH LOGIN PASSWORD {}").format(sql.Literal(ingest_pwd))),
        ("skillora_definer", sql.SQL("CREATE ROLE skillora_definer WITH NOLOGIN")),
        ("skillora_analytics", sql.SQL("CREATE ROLE skillora_analytics WITH LOGIN PASSWORD {}").format(sql.Literal(analytics_pwd))),
    ]

    for role_name, stmt in role_statements:
        try:
            cur.execute(stmt)
            print("Role created:", role_name)
        except Exception as e:
            print("Role note:", e)

    try:
        cur.execute("CREATE DATABASE skillora_v5 OWNER skillora_owner;")
        print("Database skillora_v5 created successfully!")
    except Exception as e:
        print("DB note:", e)

    conn.close()

    conn_app = psycopg.connect(
        dbname="skillora_v5",
        user="skillora_owner",
        password=owner_pwd,
        host=host,
        port=port,
        autocommit=True,
    )
    cur_app = conn_app.cursor()

    for ext in ["pgcrypto", "pg_trgm"]:
        try:
            cur_app.execute(f"CREATE EXTENSION IF NOT EXISTS {ext};")
            print(f"Extension {ext} created!")
        except Exception as e:
            print(f"Extension {ext} error:", e)

    cur_app.execute("GRANT ALL ON SCHEMA public TO skillora_app;")
    cur_app.execute("GRANT ALL ON SCHEMA public TO skillora_owner;")
    cur_app.execute("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO skillora_app;")
    cur_app.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO skillora_app;")
    cur_app.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO skillora_app;")

    print("PostgreSQL 18 database & permissions setup COMPLETE!")
    conn_app.close()

if __name__ == "__main__":
    setup()

