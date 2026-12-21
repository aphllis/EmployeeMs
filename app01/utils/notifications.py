from app01 import models


# 将通知类别映射到个人中心的开关，通知创建统一经过此处检查。
PREFERENCE_FIELD_BY_CATEGORY = {
    models.Notification.CATEGORY_USER_MESSAGE: "user_message_enabled",
    models.Notification.CATEGORY_SYSTEM_MESSAGE: "system_message_enabled",
    models.Notification.CATEGORY_TASK_REMINDER: "task_reminder_enabled",
}


def create_notification(
    account,
    category,
    title,
    body="",
    target_url="",
    actor=None,
):
    """按接收账号偏好创建站内通知，并避免提醒触发者自己的操作。"""
    if category not in PREFERENCE_FIELD_BY_CATEGORY:
        raise ValueError(f"未知通知类别：{category}")

    if not account or not account.is_active:
        return None
    if actor and actor.pk == account.pk:
        return None

    preference, _ = models.AccountNotificationPreference.objects.get_or_create(
        account=account
    )
    preference_field = PREFERENCE_FIELD_BY_CATEGORY[category]
    if not getattr(preference, preference_field):
        return None

    return models.Notification.objects.create(
        account=account,
        category=category,
        title=title,
        body=body,
        target_url=target_url,
    )
