import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('pulaar', '0014_definition_standard'),
    ]

    operations = [
        migrations.AddField(
            model_name='pulaarconjugation',
            name='dialect',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='pulaar.pulaardialect', verbose_name='dialecte'),
        ),
    ]
