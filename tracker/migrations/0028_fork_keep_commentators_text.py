# fork (RTAinJapan): upstream 0026_add_hosts_commentators drops the free-text
# SpeedRun.commentators column without converting it. Keep a copy so that
# 0086_fork_migrate_commentators can turn it into Talent links afterwards.
from django.db import migrations, models


def copy_text(apps, schema_editor):
    SpeedRun = apps.get_model('tracker', 'SpeedRun')
    SpeedRun.objects.update(legacy_commentators=models.F('commentators'))


class Migration(migrations.Migration):
    dependencies = [
        ('tracker', '0027_alter_runner_youtube'),
    ]

    operations = [
        migrations.AddField(
            model_name='speedrun',
            name='legacy_commentators',
            field=models.CharField(max_length=1024, blank=True, default=''),
        ),
        migrations.RunPython(copy_text, migrations.RunPython.noop),
    ]
