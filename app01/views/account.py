from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.models import Group

from app01 import models
from app01.utils.sorting import apply_sorting
from app01.utils.pagination import Pagination
from app01.utils.form import (
    AccountResetModelForm,
    AccountRoleForm,
)

from app01.utils.permission import (
    account_permission,
    get_current_account,
    can_edit_target_account,
)


@account_permission("app01.view_account")
def account_lst(req):
    search_data = req.GET.get("q", "").strip()
    data_dict = {}
    if search_data:
        data_dict["username__contains"] = search_data

    queryset = (
        models.Account.objects.select_related("employee")
        .prefetch_related("groups")
        .filter(**data_dict)
        .order_by("id")
    )

    # 搜索和过滤逻辑完成后，分页之前调用。
    sort_fields = {
        "id": "id",
        "username": "username",
        "employee_name": "employee__name",
        "is_active": "is_active",
    }

    queryset, sort_context = apply_sorting(req, queryset, sort_fields)
    if queryset.exists():
        query_obj = Pagination(request=req, queryset=queryset)
        page_queryset = query_obj.page_queryset
        page_str, goto_page_str = query_obj.html()[0], query_obj.html()[1]
        search_data = search_data
        goto_page = query_obj.goto_page
    else:
        page_queryset = []
        page_str = ""
        goto_page_str = ""
        goto_page = ""
    # 一般是通过request.user.has_perm(...)判断授权情况，但是因为account是自定义的，不是django的user，
    # 所以request.user拿不到真正的当前管理员，因此利用session保存的info中的id信息找到当前登录管理员
    current_account = get_current_account(req)

    # 当前管理员的全局权限
    can_add_account = current_account.has_perm("app01.add_account")
    can_change_account = current_account.has_perm("app01.change_account")
    # can_delete_account = current_account.has_perm("app01.delete_account")
    can_manage_account_roles = current_account.has_perm("app01.manage_account_roles")
    can_reset_account_password = current_account.has_perm(
        "app01.reset_account_password"
    )

    current_is_superadmin = current_account.groups.filter(name="SuperAdmin").exists()
    # 给分页中的每行对象计算权限以控制按钮的状态
    for obj in page_queryset:
        # 使用已预取的角色列表，同时供角色弹窗和状态权限判断使用。
        role_groups = list(obj.groups.all())
        # 隐式定义了obj对象的属性current_role_ids
        obj.current_role_ids = [group.id for group in role_groups]

        target_is_superadmin = any(group.name == "SuperAdmin" for group in role_groups)
        target_employee_resigned = (
            obj.employee_id
            and obj.employee.employment_status == models.Employee.EMPLOYMENT_RESIGNED
        )

        # 不允许用户停用自己的账号；非 SuperAdmin 不能操作 SuperAdmin；
        # 离职员工的停用账号不能直接重新启用。
        obj.can_change_status = (
            can_change_account
            and obj.id != current_account.id
            and (current_is_superadmin or not target_is_superadmin)
            and not (target_employee_resigned and not obj.is_active)
        )
    # 传给模版
    context = {
        "queryset": page_queryset,
        "page_str": page_str,
        "goto_page_str": goto_page_str,
        "search_data": search_data,
        "goto_page": goto_page,
        # RBAC
        "can_add_account": can_add_account,
        "can_change_account": can_change_account,
        "can_manage_account_roles": can_manage_account_roles,
        "can_reset_account_password": can_reset_account_password,
        # 角色列表
        "role_choices": list(
            Group.objects.exclude(name="RegularEmployee").values("id", "name")
        ),
    }
    # 现有 context 字典末尾加入：sort_context
    context.update(sort_context)
    return render(req, "account_lst.html", context)


@require_POST
@account_permission("app01.change_account")
def account_status(req, nid):
    current_account = get_current_account(req)

    target_account = (
        models.Account.objects.select_related("employee").filter(pk=nid).first()
    )
    if not target_account:
        return JsonResponse({"error": "账号不存在"}, status=404)
    if not can_edit_target_account(current_account, target_account):
        return JsonResponse({"error": "无状态权限"}, status=403)
    is_active = req.POST.get("is_active")
    if is_active not in ["true", "false"]:
        return JsonResponse({"error": "无效状态值"}, status=400)

    new_status = is_active == "true"
    # 不能禁用当前登录管理员
    if target_account.id == current_account.id and not new_status:
        return JsonResponse({"error": "无法自禁用"}, status=400)

    # 已离职员工不能通过普通账号状态按钮重新启用。
    if (
        new_status
        and target_account.employee_id
        and target_account.employee.employment_status
        == models.Employee.EMPLOYMENT_RESIGNED
    ):
        return JsonResponse(
            {"error": "该员工已离职，不能直接启用账号"},
            status=400,
        )

    target_account.is_active = new_status
    target_account.save(update_fields=["is_active"])

    return JsonResponse(
        {"success": True, "id": target_account.id, "is_active": new_status}
    )


@require_POST
@account_permission("app01.reset_account_password")
def account_reset_password(req, nid):
    """管理员强制重置其他管理员密码"""
    target_account = models.Account.objects.filter(id=nid).first()

    if not target_account:
        return JsonResponse({"error": "账号不存在"}, status=404)

    form = AccountResetModelForm(data=req.POST, instance=target_account)
    if form.is_valid():
        form.save()
        return JsonResponse(
            {
                "success": True,
                "id": target_account.id,
            }
        )
    errors = []
    for field_errors in form.errors.values():
        errors.extend(field_errors)
    return JsonResponse(
        {
            "success": False,
            "errors": ";".join(errors),
        },
        status=400,
    )


# 装饰器权限控制
@require_POST
@account_permission("app01.manage_account_roles")
def account_update_roles(req, nid):
    current_account = get_current_account(req)
    row_obj = models.Account.objects.filter(id=nid).first()
    if not row_obj:
        return JsonResponse({"success": False, "error": "账号不存在"}, status=404)

    form = AccountRoleForm(data=req.POST, instance=row_obj)

    if form.is_valid():
        selected_groups = form.cleaned_data["gruops"]

        current_superadmin = row_obj.groups.filter(name="SuperAdmin").exists()
        keeps_superadmin = selected_groups.filter(name="SuperAdmin").exists()
        if (
            row_obj.pk == current_account.pk
            and current_superadmin
            and not keeps_superadmin
        ):
            return JsonResponse(
                {"success": False, "error": "不能移除自己的SuperAdmin权限"},
                status=400,
            )
        form.save()
        return JsonResponse({"success": True, "id": row_obj.id})
    errors = []

    for field_errors in form.errors.values():
        errors.extend(field_errors)
    return JsonResponse({"success": False, "errors": ";".join(errors)}, status=400)
