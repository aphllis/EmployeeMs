# Generated for the notification center and unread badge.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("app01", "0040_accountnotificationpreference_article"),
    ]

    operations = [
        migrations.CreateModel(
            name="Notification",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("user_message", "用户消息"),
                            ("system_message", "系统消息"),
                            ("task_reminder", "待办任务"),
                        ],
                        max_length=24,
                        verbose_name="通知类别",
                    ),
                ),
                ("title", models.CharField(max_length=160, verbose_name="标题")),
                ("body", models.TextField(blank=True, verbose_name="内容")),
                (
                    "target_url",
                    models.CharField(blank=True, max_length=500, verbose_name="跳转地址"),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="创建时间")),
                (
                    "read_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="已读时间"),
                ),
                (
                    "account",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="notifications",
                        to="app01.account",
                        verbose_name="接收账号",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at", "-id"],
                "indexes": [
                    models.Index(
                        fields=["account", "read_at", "created_at"],
                        name="app01_notif_idx",
                    ),
                ],
            },
        ),
    ]
