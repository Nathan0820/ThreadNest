"""One-time RDS role setup. Only the bootstrap task receives the master secret."""
import os
import sys

from psycopg2 import sql

from app.database import engine


def bootstrap():
    with engine.begin() as connection:
        cursor = connection.connection.cursor()
        try:
            for role, variable in (
                ("threadnest_migrator", "MIGRATOR_PASSWORD"),
                ("threadnest_app", "APP_PASSWORD"),
            ):
                cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
                exists = cursor.fetchone() is not None
                verb = "ALTER ROLE" if exists else "CREATE ROLE"
                cursor.execute(
                    sql.SQL(verb + " {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %s").format(sql.Identifier(role)),
                    (os.environ[variable],),
                )
            cursor.execute("SELECT current_user, current_database()")
            administrator, database = cursor.fetchone()
            cursor.execute(sql.SQL("GRANT threadnest_migrator TO {} WITH ADMIN OPTION").format(sql.Identifier(administrator)))
            cursor.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
            cursor.execute(sql.SQL("GRANT CONNECT, CREATE, TEMPORARY ON DATABASE {} TO threadnest_migrator").format(sql.Identifier(database)))
            cursor.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO threadnest_app").format(sql.Identifier(database)))
            cursor.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
            cursor.execute("ALTER SCHEMA public OWNER TO threadnest_migrator")
            cursor.execute("GRANT USAGE ON SCHEMA public TO threadnest_app")
        finally:
            cursor.close()
    print("Database roles initialized; API role has no schema ownership.", flush=True)


if __name__ == "__main__":
    try:
        bootstrap()
    except Exception as error:
        print(f"Database bootstrap failed ({type(error).__name__}); no credentials logged.", file=sys.stderr)
        sys.exit(1)
