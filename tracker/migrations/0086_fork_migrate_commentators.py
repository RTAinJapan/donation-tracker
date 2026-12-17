# fork (RTAinJapan): convert the preserved free-text commentators into
# SpeedRun.commentators (M2M to Talent), using the same case-insensitive
# matching upstream uses for hosts/runners, then drop the temporary column.
from django.db import migrations


def convert(apps, schema_editor):
    SpeedRun = apps.get_model('tracker', 'SpeedRun')
    Talent = apps.get_model('tracker', 'Talent')
    for run in SpeedRun.objects.exclude(legacy_commentators=''):
        names = [n.strip() for n in run.legacy_commentators.split(',') if n.strip()]
        talents = []
        for name in names:
            talent = Talent.objects.filter(name__iexact=name).order_by('id').first()
            if talent is None:
                talent = Talent.objects.create(name=name)
            talents.append(talent)
        run.commentators.add(*talents)


class Migration(migrations.Migration):
    dependencies = [
        ('tracker', '0085_fork_add_jpy_currency'),
    ]

    operations = [
        migrations.RunPython(convert, migrations.RunPython.noop),
        migrations.RemoveField(model_name='speedrun', name='legacy_commentators'),
    ]
