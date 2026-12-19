"""Migrate using the schema owner, then grant API access only to model tables."""
import subprocess
import sys

from psycopg2 import sql

from app.database import Base, engine
from app import models  # Register the tables whose data the API may access.


def grant_application_access():
    with engine.begin() as connection:
        cursor = connection.connection.cursor()
        try:
            for table in Base.metadata.sorted_tables:
                cursor.execute(
                    sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {} TO threadnest_app").format(
                        sql.Identifier(table.schema or "public", table.name)
                    )
                )
            cursor.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO threadnest_app")
            cursor.execute("REVOKE ALL ON TABLE public.alembic_version FROM threadnest_app")
        finally:
            cursor.close()


if __name__ == "__main__":
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    try:
        grant_application_access()
    except Exception as error:
        print(f"API database grants failed ({type(error).__name__}); no credentials logged.", file=sys.stderr)
        sys.exit(1)
    print("Migrations and API grants complete.", flush=True)
