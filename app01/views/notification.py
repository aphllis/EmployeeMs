from django.core.paginator import Paginator
from django.db.models import Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from app01 import models
from app01.utils.permission import get_current_account


def _active_account_or_none(request):
    account = get_current_account(request)
    if account and account.is_active:
        return account
    return None


def _notification_payload(notification):
    return {
        "id": notification.pk,
        "category": notification.get_category_display(),
        "title": notification.title,
        "body": notification.body,
        "created_at": timezone.localtime(notification.created_at).strftime(
            "%Y-%m-%d %H:%M"
        ),
        "is_read": notification.read_at is not None,
        "target_url": notification.target_url,
        "read_url": reverse(
            "notification_mark_read", kwargs={"notification_id": notification.pk}
        ),
    }


@require_GET
def notification_feed(request):
    """为导航下拉菜单和轮询提供最近通知、未读数及新增通知。"""
    account = _active_account_or_none(request)
    if not account:
        return JsonResponse({"success": False, "error": "请先登录"}, status=403)

    notifications = models.Notification.objects.filter(account=account)
    unread_count = notifications.filter(read_at__isnull=True).count()
    latest = list(notifications[:5])
    latest_id = notifications.aggregate(latest_id=Max("id"))["latest_id"] or 0

    after_id = request.GET.get("after_id")
    new_items = []
    if after_id is not None:
        try:
            after_id = int(after_id)
        except (TypeError, ValueError):
            return JsonResponse(
                {"success": False, "error": "通知游标无效"}, status=400
            )
        if after_id < 0:
            return JsonResponse(
                {"success": False, "error": "通知游标无效"}, status=400
            )
        # 限制单次返回数量，避免用户长时间离线后产生过大的轮询响应。
        new_items = list(
            notifications.filter(pk__gt=after_id).order_by("pk")[:10]
        )

    next_after_id = (
        new_items[-1].pk
        if new_items
        else max(latest_id, after_id or 0)
    )
    return JsonResponse(
        {
            "success": True,
            "unread_count": unread_count,
            "latest_id": latest_id,
            "next_after_id": next_after_id,
            "items": [_notification_payload(item) for item in latest],
            "new_items": [_notification_payload(item) for item in new_items],
        }
    )


@require_GET
def notification_center(request):
    """显示当前账号的通知历史，可切换全部和未读视图。"""
    account = _active_account_or_none(request)
    if not account:
        return redirect("login")

    view_mode = request.GET.get("view", "all")
    if view_mode not in {"all", "unread"}:
        view_mode = "all"

    notifications = models.Notification.objects.filter(account=account)
    unread_count = notifications.filter(read_at__isnull=True).count()
    if view_mode == "unread":
        notifications = notifications.filter(read_at__isnull=True)

    page_obj = Paginator(notifications, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "notification_center.html",
        {
            "page_obj": page_obj,
            "view_mode": view_mode,
            "unread_count": unread_count,
        },
    )


@require_POST
def notification_mark_read(request, notification_id):
    """只允许当前账号标记自己的单条通知为已读。"""
    account = _active_account_or_none(request)
    if not account:
        return JsonResponse({"success": False, "error": "请先登录"}, status=403)

    notification = get_object_or_404(
        models.Notification, pk=notification_id, account=account
    )
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])

    unread_count = models.Notification.objects.filter(
        account=account, read_at__isnull=True
    ).count()
    return JsonResponse({"success": True, "unread_count": unread_count})


@require_POST
def notification_mark_all_read(request):
    """批量标记当前账号所有未读通知；支持页面表单和导航异步调用。"""
    account = _active_account_or_none(request)
    if not account:
        return JsonResponse({"success": False, "error": "请先登录"}, status=403)

    models.Notification.objects.filter(
        account=account, read_at__isnull=True
    ).update(read_at=timezone.now())

    if "application/json" in request.headers.get("Accept", ""):
        return JsonResponse({"success": True, "unread_count": 0})
    return redirect("notification_center")
