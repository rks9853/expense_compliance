from django.db import migrations


def create_postgres_audit_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return

    with schema_editor.connection.cursor() as cursor:
        cursor.execute("""
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit_logs are append-only';
            END;
            $$ LANGUAGE plpgsql;
        """)
        cursor.execute("""
            DROP TRIGGER IF EXISTS audit_log_no_update ON audit_auditlog;
            CREATE TRIGGER audit_log_no_update
            BEFORE UPDATE ON audit_auditlog
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
        """)
        cursor.execute("""
            DROP TRIGGER IF EXISTS audit_log_no_delete ON audit_auditlog;
            CREATE TRIGGER audit_log_no_delete
            BEFORE DELETE ON audit_auditlog
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
        """)


def drop_postgres_audit_trigger(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return

    with schema_editor.connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER IF EXISTS audit_log_no_update ON audit_auditlog;")
        cursor.execute("DROP TRIGGER IF EXISTS audit_log_no_delete ON audit_auditlog;")
        cursor.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation();")


class Migration(migrations.Migration):
    dependencies = [
        ('audit', '0002_initial'),
    ]

    operations = [
        migrations.RunPython(create_postgres_audit_trigger, drop_postgres_audit_trigger),
    ]
