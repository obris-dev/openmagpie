"""Index `RefreshToken.token_family`.

django-oauth-toolkit ships the column without an index, and our rotation reads
by it: `revoke_family` (revoke the family's refresh tokens, delete its access
tokens) and the grace-window check in `_refused_rotated` (does the family still
have a live token?). Without the index each of those reads every live token, or
every row. The model belongs to the library, so the index can't be declared on
it from this app; it is raw SQL instead.

CONCURRENTLY builds it without locking the table, so an upgrade doesn't block
sign-ins; that needs a non-atomic migration. IF NOT EXISTS keeps it safe if a
later library release adds its own. A concurrent build that was interrupted
leaves an INVALID index behind, which IF NOT EXISTS would then skip, so a
leftover invalid copy is dropped first and the build runs again.
"""

from django.db import migrations

_INDEX = "auth_refreshtoken_token_family_idx"


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("auth_api", "0003_backfill_refresh_token_family"),
    ]

    operations = [
        migrations.RunSQL(
            sql=f"""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
                    WHERE c.relname = '{_INDEX}' AND NOT i.indisvalid
                ) THEN
                    DROP INDEX {_INDEX};
                END IF;
            END $$;
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RunSQL(
            sql=f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {_INDEX} ON oauth2_provider_refreshtoken (token_family);",
            reverse_sql=f"DROP INDEX CONCURRENTLY IF EXISTS {_INDEX};",
        ),
    ]
