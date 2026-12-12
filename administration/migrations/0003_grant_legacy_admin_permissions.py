
from django.conf import settings
from django.db import migrations


ADMIN_PERMISSIONS = [
    ("view_admin_dashboard", "Can view administration dashboard"),
    ("view_users", "Can view users"),
    ("manage_users", "Can manage users"),
    ("view_vendors", "Can view vendors"),
    ("manage_vendors", "Can manage vendors"),
    ("view_riders", "Can view riders"),
    ("manage_riders", "Can manage riders"),
    ("view_deliveries", "Can view deliveries"),
    ("manage_deliveries", "Can manage deliveries"),
    ("view_payments", "Can view payments"),
    ("manage_payments", "Can manage payments"),
    ("view_wallets", "Can view wallets"),
    ("manage_wallets", "Can manage wallets"),
    ("view_coupons", "Can view coupons"),
    ("manage_coupons", "Can manage coupons"),
    ("view_notifications", "Can view notifications"),
    ("manage_notifications", "Can manage notifications"),
    ("view_support", "Can view support"),
    ("manage_support", "Can manage support"),
    ("view_disputes", "Can view disputes"),
    ("manage_disputes", "Can manage disputes"),
    ("view_reports", "Can view reports"),
    ("manage_reports", "Can manage reports"),
    ("view_cms", "Can view CMS content"),
    ("manage_cms", "Can manage CMS content"),
    ("view_activity_logs", "Can view administration activity logs"),
]


def grant_legacy_admin_permissions(apps, schema_editor):
    database = schema_editor.connection.alias

    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    content_type, _ = ContentType.objects.using(database).get_or_create(
        app_label="administration",
        model="activitylog",
    )

    permissions = []

    for codename, name in ADMIN_PERMISSIONS:
        permission, _ = Permission.objects.using(database).get_or_create(
            content_type=content_type,
            codename=codename,
            defaults={"name": name},
        )
        permissions.append(permission)

    admin_group, _ = Group.objects.using(database).get_or_create(
        name="SolidTrack Administrators",
    )

    admin_group.permissions.add(*permissions)

    for user in User.objects.using(database).filter(role="ADMIN").iterator():
        user.is_staff = True
        user.save(using=database, update_fields=["is_staff"])
        user.groups.add(admin_group)


class Migration(migrations.Migration):

    dependencies = [
        ("administration", "0002_alter_activitylog_options"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(
            grant_legacy_admin_permissions,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
