"""Record each post's key in a delivery's body (`entry_keys`).

A run's detail shows what its delivery sent for its post by finding the post's
entry in the stored body by its key. The key was rebuilt from the post, which
retention prunes, so a delivery now records `entry_keys` (feed item id -> key)
when it's made. Only the column here: 0014 fills it for older rows, outside
this migration's transaction, so the table isn't locked while it runs.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("watches", "0012_watchrun_activity_state_idx"),
    ]

    operations = [
        migrations.AddField(
            model_name="watchactiondelivery",
            name="entry_keys",
            field=models.JSONField(blank=True, default=dict, verbose_name="entry keys"),
        ),
    ]
