"""Every feed item has a source time: `occurred_at` becomes required.

Ingest already guarantees it (each connector's SourcePayload requires
`occurred_at`); the column was nullable only by history. The item list orders
on it alone. Any row still missing it takes its ingest time (`created_at`)
first.
"""

import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("feeds", "0002_lowercase_reddit_subreddit_slugs"),
    ]

    operations = [
        migrations.RunSQL(
            sql="UPDATE feeds_feeditem SET occurred_at = created_at WHERE occurred_at IS NULL;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.AlterField(
            model_name="feeditem",
            name="occurred_at",
            field=models.DateTimeField(default=django.utils.timezone.now, verbose_name="occurred at"),
        ),
    ]
