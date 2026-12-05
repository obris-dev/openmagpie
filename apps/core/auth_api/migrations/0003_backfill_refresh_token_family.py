"""Give every refresh token from before token families a family of its own.

Rotation keeps a token's family and reuse detection revokes a whole family, so
both rely on every token having one. Tokens minted before families existed have
`token_family` NULL; each is the head of its own chain, so each gets its own
UUID. After this, `mint_pair` is the only thing that creates refresh tokens and
it always sets a family, so no NULL comes back.
"""

import uuid

from django.db import migrations

_BATCH = 1000


def backfill_token_families(apps, schema_editor) -> None:
    refresh_token = apps.get_model("oauth2_provider", "RefreshToken")
    while True:
        batch = list(refresh_token.objects.filter(token_family__isnull=True).only("pk")[:_BATCH])
        if not batch:
            return
        for row in batch:
            row.token_family = uuid.uuid4()
        refresh_token.objects.bulk_update(batch, ["token_family"])


class Migration(migrations.Migration):
    dependencies = [
        ("auth_api", "0002_clitoken"),
        ("oauth2_provider", "0011_refreshtoken_token_family"),
    ]

    operations = [
        # Nothing to undo: families are only read by rotation and revocation.
        migrations.RunPython(backfill_token_families, migrations.RunPython.noop),
    ]
