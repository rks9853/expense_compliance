from django.db import migrations


def create_postgres_evidence_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return

    with schema_editor.connection.cursor() as cursor:
        cursor.execute("""
            CREATE OR REPLACE FUNCTION prevent_evidence_delete()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'evidence rows are immutable; mark removed instead';
            END;
            $$ LANGUAGE plpgsql;
        """)
        cursor.execute("""
            DROP TRIGGER IF EXISTS evidence_no_delete ON evidence_evidence;
            CREATE TRIGGER evidence_no_delete
            BEFORE DELETE ON evidence_evidence
            FOR EACH ROW EXECUTE FUNCTION prevent_evidence_delete();
        """)


def drop_postgres_evidence_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return

    with schema_editor.connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER IF EXISTS evidence_no_delete ON evidence_evidence;")
        cursor.execute("DROP FUNCTION IF EXISTS prevent_evidence_delete();")


class Migration(migrations.Migration):
    dependencies = [
        ('evidence', '0002_initial'),
    ]

    operations = [
        migrations.RunPython(create_postgres_evidence_trigger, drop_postgres_evidence_trigger),
    ]
