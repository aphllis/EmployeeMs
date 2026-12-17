from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.hashers import make_password
from django.views.decorators.http import require_POST
from django.db.models import Q
from django.db import transaction
from django.urls import reverse


from app01 import models
from app01.utils.permission import get_current_account
from app01.utils.project_access import visible_projects_for
from app01.utils.pagination import Pagination
from app01.utils.form import (
    ProfileInfoForm,
    AccountChangePasswordForm,
    ProfileCardUpdateForm,
    ProfileTagForm,
    AvatarUploadForm,
)


def _default_profile_nickname(account):
    base = account.username
    nickname = base
    suffix = 1
    while models.ProfileInfo.objects.filter(nickname=nickname).exists():
        nickname = f"{base}-{suffix}"
        suffix += 1
    return nickname


def _get_or_create_profile_info(account):
    return models.ProfileInfo.objects.get_or_create(
        account=account, defaults={"nickname": _default_profile_nickname(account)}
    )


def profile(req):
    current_account = get_current_account(req)
    if not current_account or not current_account.is_active:
        req.session.flush()
        return redirect("/login/")
    active_tab = req.GET.get("tab", "articles")
    if active_tab not in {"articles", "projects", "settings"}:
        active_tab = "articles"

    # 只接受已知的分类，避免url参数变成任意模版
    settings_section = req.GET.get("section", "basic")
    if settings_section not in {"basic", "security", "notifications"}:
        settings_section = "basic"

    profile_info, _ = _get_or_create_profile_info(current_account)

    # 默认空结果，避免进入其他标签时额外查询项目。
    projects = models.Project.objects.none()
    notification_items = []
    if active_tab == "projects":
        # 个人主页只展示本人作为项目负责人的项目，
        # 或本人作为执行员工参与任务所属的项目。
        involvement = Q(manager=current_account)

        if current_account.employee_id:
            involvement |= Q(tasks__executor_id=current_account.employee_id)

        projects = (
            visible_projects_for(current_account)
            .filter(involvement)
            .select_related("manager")
            .distinct()
            .order_by("-updated_at", "-id")
        )
    if active_tab == "settings" and settings_section == "notifications":
            preferences, _ = models.AccountNotificationPreference.objects.get_or_create(
                account=current_account
            )
            notification_items = [
                {
                    "key": "user_message_enabled",
                    "label": "用户消息",
                    "description": "员工之间的留言和回复",
                    "icon": "bi-chat-dots",
                    "enabled": preferences.user_message_enabled,
                },
                {
                    "key": "system_message_enabled",
                    "label": "系统消息",
                    "description": "账号、安全和平台公告",
                    "icon": "bi-megaphone",
                    "enabled": preferences.system_message_enabled,
                },
                {
                    "key": "task_reminder_enabled",
                    "label": "待办任务",
                    "description": "任务分配、截止日期和进度提醒",
                    "icon": "bi-list-check",
                    "enabled": preferences.task_reminder_enabled,
                },
            ]

    
    can_view_articles = current_account.has_perm("app01.view_article")
    can_add_article=current_account.has_perm("app01.add_article")
    article_queryset=models.Article.objects.none()
    page_str,goto_page_str="",""

    article_view=req.GET.get("view","home")
    if article_view not in {"home","mine"}:
        article_view="home"
    article_search=req.GET.get("q","").strip()

    if active_tab == "articles" and can_view_articles:
        articles=models.Article.objects.select_related("author","project")

        if article_view == "mine":
            # 自己的页面可以看见草稿和已发布文章
            articles=articles.filter(author=current_account)
        else:
            # 企业主页只会公开已发布文章
            articles=articles.filter(status=models.Article.STATUS_PUBLISHED)
        if article_search:
            articles=articles.filter(
                Q(title__icontains=article_search)
                |Q(summary__icontains=article_search)
                |Q(content__icontains=article_search)
                |Q(author__username__icontains=article_search)
                |Q(author__profile_info__nickname__icontains=article_search)
            )
        article_pager=Pagination(req,queryset=articles)
        article_queryset=article_pager.page_queryset
        page_str,goto_page_str=article_pager.html()
    if req.method == "GET":
        form = ProfileInfoForm(instance=profile_info)
    else:
        form = ProfileInfoForm(data=req.POST, instance=profile_info)
        if form.is_valid():
            form.save()
            # redirect 页面重定向，刷新时执行get，render刷新页面会继续执行post提交
            return redirect("/profile/?tab=settings&section=basic")

    content = {
        "current_account": current_account,
        "profile_info": profile_info,
        # Account 与 Employee 是一对一关系；没有关联员工时传 None。
        "employee": (current_account.employee if current_account.employee_id else None),
        "form": form,
        "password_form": AccountChangePasswordForm(),
        "avatar_form": AvatarUploadForm(),
        "active_tab": active_tab,
        "settings_section": settings_section,
        "projects": projects,
        "profile_tags": profile_info.tags.all(),
        "tag_form": ProfileTagForm(),
        "notification_items":notification_items,
        "article_view":article_view,
        "article_search":article_search,
        "article_queryset":article_queryset,
        "page_str":page_str,
        "goto_page_str":goto_page_str,
        "can_add_article":can_add_article,
        "can_view_articles": can_view_articles,
    }
    return render(req, "profile.html", content)

@require_POST
def change_password(req):
    current_account = get_current_account(req)
    if not current_account or not current_account.is_active:
        req.session.flush()
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"}, status=403
        )
    form = AccountChangePasswordForm(data=req.POST, current_account=current_account)
    if form.is_valid():
        current_account.password = make_password(form.cleaned_data["new_password"])
        current_account.save(update_fields=["password"])
        return JsonResponse({"success": True})
    errors = []
    for field_errors in form.errors.values():
        errors.extend(field_errors)
    return JsonResponse({"success": False, "errors": ";".join(errors)}, status=400)


@require_POST
def profile_card_update(req):
    """保存个人名片中的签名或个人简介"""
    account = get_current_account(req)
    if not account or not account.is_active:
        req.session.flush()
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"},
            status=403,
        )
    profile_info, _ = _get_or_create_profile_info(account)
    form = ProfileCardUpdateForm(data=req.POST)

    if not form.is_valid():
        errors = {
            field: [str(error) for error in field_errors]
            for field, field_errors in form.errors.items()
        }
        return JsonResponse({"success": False, "errors": errors}, status=400)

    field_name = form.cleaned_data["field_name"]
    value = form.cleaned_data["value"]

    # 因为不是modelform，所以需要手动给字段赋值
    setattr(profile_info, field_name, value)
    # model级的保存
    profile_info.save(update_fields=[field_name])
    return JsonResponse(
        {
            "success": True,
            "field_name": field_name,
            "value": value,
        }
    )


@require_POST
def change_avatar(req):
    account = get_current_account(req)
    if not account or not account.is_active:
        req.session.flush()
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"},
            status=403,
        )

    profile_info, _ = _get_or_create_profile_info(account)
    form = AvatarUploadForm(data=req.POST, files=req.FILES)

    if not form.is_valid():
        errors = {
            field: [str(error) for error in field_errors]
            for field, field_errors in form.errors.items()
        }
        return JsonResponse(
            {"success": False, "errors": errors},
            status=400,
        )
    old_avatar_name = profile_info.avatar.name if profile_info.avatar else None

    # 保存新头像路径
    profile_info.avatar = form.cleaned_data["avatar"]
    profile_info.save(update_fields=["avatar"])

    new_avatar_name = profile_info.avatar.name

    # storage.delete() 只删除旧文件，不会改动数据库中刚保存的新头像路径。
    if old_avatar_name and old_avatar_name != new_avatar_name:
        profile_info.avatar.storage.delete(old_avatar_name)

    return JsonResponse(
        {
            "success": True,
            "avatar_url": profile_info.avatar.url,
            "message": "头像更新成功",
        }
    )


@require_POST
def profile_tag_add(req):
    """给当前账号的个人名片新增标签"""
    account = get_current_account(req)
    if not account or not account.is_active:
        req.session.flush()
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"},
            status=403,
        )

    form = ProfileTagForm(data=req.POST)
    if not form.is_valid():
        errors = {
            field: [str(error) for error in field_errors]
            for field, field_errors in form.errors.items()
        }
        return JsonResponse(
            {
                "success": False,
                "errors": errors,
            },
            status=400,
        )

    profile_info, _ = _get_or_create_profile_info(account)
    name = form.cleaned_data["name"]

    with transaction.atomic():
        # 锁住个人资料行，避免两个并发请求同时突破标签数量上限。
        profile_info = models.ProfileInfo.objects.select_for_update().get(
            pk=profile_info.pk
        )
        if profile_info.tags.count() >= 10:
            return JsonResponse(
                {"success": False, "error": "最多添加10个标签"}, status=400
            )
        tag, created = models.ProfileTag.objects.get_or_create(
            profile_info=profile_info, name=name
        )
        if not created:
            return JsonResponse(
                {"success": False, "error": "该标签已经存在"},
                status=400,
            )
    return JsonResponse(
        {
            "success": True,
            "tag": {
                "id": tag.pk,
                "name": tag.name,
                "delete_url": reverse("profile_tag_delete", kwargs={"tag_id": tag.pk}),
                "edit_url": reverse("profile_tag_update", kwargs={"tag_id": tag.pk}),
            },
            "tag_count": profile_info.tags.count(),
            "max_tags": 10,
        }
    )


@require_POST
def profile_tag_update(req, tag_id):
    """只允许当前账号修改自己名片上的标签。"""
    account = get_current_account(req)
    if not account or not account.is_active:
        req.session.flush()
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"},
            status=403,
        )

    tag = get_object_or_404(
        models.ProfileTag,
        pk=tag_id,
        profile_info__account=account,
    )

    form = ProfileTagForm(data=req.POST)
    if not form.is_valid():
        errors = {
            field: [str(error) for error in field_errors]
            for field, field_errors in form.errors.items()
        }
        return JsonResponse(
            {"success": False, "errors": errors},
            status=400,
        )

    new_name = form.cleaned_data["name"]
    duplicate = (
        models.ProfileTag.objects.filter(
            profile_info=tag.profile_info,
            name=new_name,
        )
        .exclude(pk=tag.pk)
        .exists()
    )

    if duplicate:
        return JsonResponse(
            {"success": False, "error": "该标签已经存在"},
            status=400,
        )

    tag.name = new_name
    tag.save(update_fields=["name"])

    return JsonResponse({"success": True, "name": tag.name})


@require_POST
def profile_tag_delete(req, tag_id):
    """只允许删除当前账号个人名片下的标签"""
    account = get_current_account(req)
    if not account or not account.is_active:
        req.session.flush()
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"},
            status=403,
        )
    tag = get_object_or_404(models.ProfileTag, pk=tag_id, profile_info__account=account)
    tag.delete()
    return JsonResponse({"success": True})



@require_POST
def notification_preference_update(request):
    """消息通知偏好保存"""
    account = get_current_account(request)
    if not account or not account.is_active:
        return JsonResponse(
            {"success": False, "error": "账号不存在或已禁用"},
            status=403,
        )

    allowed_fields = {
        "user_message_enabled",
        "system_message_enabled",
        "task_reminder_enabled",
    }
    field_name = request.POST.get("key")
    raw_value = request.POST.get("enabled")

    if field_name not in allowed_fields or raw_value not in {"true", "false"}:
        return JsonResponse(
            {"success": False, "error": "通知设置参数无效"},
            status=400,
        )

    preferences, _ = models.AccountNotificationPreference.objects.get_or_create(
        account=account
    )
    setattr(preferences, field_name, raw_value == "true")
    preferences.save(update_fields=[field_name, "updated_at"])

    return JsonResponse({
        "success": True,
        "key": field_name,
        "enabled": getattr(preferences, field_name),
    })

