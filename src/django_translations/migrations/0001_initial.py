from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('contenttypes', '0002_remove_content_type_name'),
    ]

    operations = [
        migrations.CreateModel(
            name='Translation',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('translated_text', models.TextField(blank=True)),
                ('language_code', models.CharField(db_index=True, help_text='Translated text locale code (e.g., es-ES)', max_length=8)),
                ('object_id', models.PositiveIntegerField(db_index=True)),
                ('field_name', models.CharField(max_length=255)),
                ('content_type', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='contenttypes.contenttype')),
            ],
            options={
                'verbose_name': 'Translation',
                'verbose_name_plural': 'Translations',
            },
        ),
        migrations.AlterUniqueTogether(
            name='translation',
            unique_together={('content_type', 'object_id', 'field_name', 'language_code')},
        ),
    ]
