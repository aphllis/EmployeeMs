from django.urls import reverse
from django.db.models import Q
from django.db import transaction
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST, require_http_methods, require_GET
from django.http import HttpResponseForbidden, JsonResponse


from app01 import models
from app01.utils.form import (
    TaskAssignmentForm,
    TaskCancelForm,
    TaskProgressForm,
    TaskArtifactForm,
)
from app01.utils.pagination import Pagination

from app01.utils.permission import (
    account_permission,
    account_permission_any,
    get_current_account,
)
from app01.utils.notifications import create_notification


def visible_tasks_for(account):
    """按账号权限返回允许看到的任务范围"""
    queryset = models.TaskManage.objects.all()

    # 返回一个空的 QuerySet，并且不会向数据库发送任何真正的 SQL 查询。
    if not account:
        return queryset.none()
    # 拥有通用查看权限的项目负责人可以查看全部任务。
    if account.has_perm("app01.view_taskmanage"):
        return queryset

    # 普通员工只能查看分配给自己记录的任务。
    if account.has_perm("app01.view_own_taskmanage") and account.employee_id:
        return queryset.filter(executor_id=account.employee_id)

    return queryset.none()


def _notify_task_assignee(task, actor):
    """新任务或重新分配时提醒新的执行账号。"""
    recipient = models.Account.objects.filter(
        employee_id=task.executor_id, is_active=True
    ).first()
    if not recipient:
        return

    due_text = (
        f"截止日期：{task.due_date:%Y-%m-%d}" if task.due_date else "尚未设置截止日期"
    )
    create_notification(
        account=recipient,
        actor=actor,
        category=models.Notification.CATEGORY_TASK_REMINDER,
        title=f"新任务：{task.title}",
        body=due_text,
        target_url=reverse("task_detail", kwargs={"task_id": task.pk}),
    )


def _notify_task_creator(task, actor, title, body):
    """任务进度有变化时通知创建者；没有创建者账号时不发送。"""
    if not task.created_by_id:
        return
    creator = models.Account.objects.filter(
        pk=task.created_by_id, is_active=True
    ).first()
    if creator:
        create_notification(
            account=creator,
            actor=actor,
            category=models.Notification.CATEGORY_TASK_REMINDER,
            title=title,
            body=body,
            target_url=reverse("task_detail", kwargs={"task_id": task.pk}),
        )


@account_permission_any(
    "app01.view_taskmanage",
    "app01.view_own_taskmanage",
)
def task_lst(req):
    """任务列表；数据范围由 visible_tasks_for 统一控制"""

    account = get_current_account(req)
    search_data = req.GET.get("q", "").strip()
    status = req.GET.get("status", "").strip()

    # '__' django orm的路径分隔符 可以接上跨表字段或者查询条件。
    queryset = (
        visible_tasks_for(account)
        .select_related(
            "executor",
            "executor__department",
            "project",
            "source_order",
        )
        .order_by("-created_at", "-id")
    )
    # Q条件组合器，可以实现或与非
    if search_data:
        queryset = queryset.filter(
            Q(title__icontains=search_data)
            | Q(detail__icontains=search_data)
            | Q(executor__name__icontains=search_data)
            | Q(executor__employee_no__icontains=search_data)
            | Q(project__project_code__icontains=search_data)
            | Q(project__name__icontains=search_data)
        )

    #
    valid_statuses = {value for value, label in models.TaskManage.STATUS_CHOICES}
    if status in valid_statuses:
        queryset = queryset.filter(status=status)
    else:
        status = ""

    page = Pagination(request=req, queryset=queryset, page_size=10)
    page_queryset = page.page_queryset
    page_str, goto_page_str = page.html()

    can_change_task = account.has_perm("app01.change_taskmanage")
    for task in page_queryset:
        can_edit_task = task.status not in (
            models.TaskManage.STATUS_COMPLETED,
            models.TaskManage.STATUS_CANCELLED,
        )
        task.can_edit = can_change_task and can_edit_task
        task.can_cancel = can_change_task and can_edit_task
    return render(
        req,
        "task_lst.html",
        {
            "queryset": page_queryset,
            "page_str": page_str,
            "goto_page_str": goto_page_str,
            "search_data": search_data,
            "selected_status": status,
            "status_choices": models.TaskManage.STATUS_CHOICES,
            "can_add_task": account.has_perm("app01.add_taskmanage"),
            "can_change_task": can_change_task,
            "can_view_source_order": account.has_perm("app01.view_order"),
        },
    )


@require_http_methods(["GET", "POST"])
@account_permission("app01.add_taskmanage")
def task_add(req):
    """项目负责人创建任务并分配执行员工"""
    form = TaskAssignmentForm(data=req.POST or None)

    if req.method == "POST" and form.is_valid():
        account = get_current_account(req)
        with transaction.atomic():
            task = form.save(commit=False)
            task.created_by = account
            # 状态和进度从模型默认值开始：待开始、0%。
            task.save()

            # 创建一条初始记录，之后可在详情页看到任务创立时间
            models.TaskProgressLog.objects.create(
                task=task,
                account=account,
                status=task.status,
                progress=task.progress,
                note="任务创建并分配",
            )
        _notify_task_assignee(task, actor=account)
        return redirect("task_detail", task_id=task.pk)
    return render(
        req,
        "form.html",
        {
            "form": form,
            "page_title": "新建任务",
            "submit_label": "创建任务",
            "cancel_url": reverse("task_lst"),
            "cancel_label": "返回任务列表",
            "form_max_width": "65rem",
        },
    )


@require_http_methods(["GET", "POST"])
@account_permission("app01.add_taskartifact")
def task_artifact_add(req, task_id):
    """成果登记"""
    account = get_current_account(req)
    task = get_object_or_404(
        visible_tasks_for(account).select_related("executor"),
        pk=task_id,
    )

    # 成果归属执行员工；负责人也只有在任务分配给自己时才能登记。
    if account.employee_id != task.executor_id:
        return HttpResponseForbidden("只能为自己执行的任务登记成果路径")

    # 取消的任务不再接收新成果；已完成任务仍可补登记或修正路径。
    if task.status == models.TaskManage.STATUS_CANCELLED:
        return HttpResponseForbidden("已取消的任务不能登记成果")

    form = TaskArtifactForm(data=req.POST or None)

    if req.method == "POST" and form.is_valid():
        artifact = form.save(commit=False)
        artifact.task = task
        artifact.submitted_by = account
        artifact.save()
        return redirect("task_detail", task_id=task.pk)

    return render(
        req,
        "form.html",
        {
            "form": form,
            "page_title": "登记任务成果路径",
            "submit_label": "保存路径",
            "cancel_url": reverse("task_detail", kwargs={"task_id": task.pk}),
            "cancel_label": "返回任务详情",
            "form_max_width": "55rem",
        },
    )


@require_http_methods(["GET", "POST"])
@account_permission("app01.change_taskmanage")
def task_edit(request, task_id):
    """项目负责人修改任务内容或重新分配执行员工"""
    task = get_object_or_404(
        models.TaskManage.objects.select_related("executor"),
        pk=task_id,
    )

    # 已完成或取消的任务保留历史，不再允许修改分配信息。
    if task.status in (
        models.TaskManage.STATUS_COMPLETED,
        models.TaskManage.STATUS_CANCELLED,
    ):
        return HttpResponseForbidden("已完成或已取消的任务不能修改")

    form = TaskAssignmentForm(
        data=request.POST or None,
        instance=task,
    )

    if request.method == "POST" and form.is_valid():
        previous_executor_id = task.executor_id
        form.save()
        if task.executor_id != previous_executor_id:
            _notify_task_assignee(task, actor=get_current_account(request))
        return redirect("task_detail", task_id=task.pk)

    return render(
        request,
        "form.html",
        {
            "form": form,
            "page_title": "编辑任务",
            "submit_label": "保存修改",
            "cancel_url": reverse("task_lst"),
            "cancel_label": "返回任务列表",
            "form_max_width": "65rem",
        },
    )


def _task_detail_context(account, task, progress_form=None):
    """详情页共用的权限判断和模板数据"""
    owns_task = account.employee_id == task.executor_id

    can_update_progress = (
        owns_task
        and account.has_perm("app01.update_own_taskmanage")
        and task.status
        not in (
            models.TaskManage.STATUS_COMPLETED,
            models.TaskManage.STATUS_CANCELLED,
        )
    )
    can_add_artifact = (
        account.has_perm("app01.add_taskartifact")
        and owns_task
        and task.status != models.TaskManage.STATUS_CANCELLED
    )
    artifacts = (
        task.artifacts.select_related("submitted_by").all()
        if account.has_perm("app01.view_taskartifact")
        else models.TaskArtifact.objects.none()
    )
    return {
        "task": task,
        "logs": task.progress_logs.select_related("account").all(),
        "can_update_progress": can_update_progress,
        "artifacts": artifacts,
        "can_add_artifact": can_add_artifact,
        "progress_form": progress_form
        or (
            TaskProgressForm(
                initial={
                    "status": (
                        models.TaskManage.STATUS_IN_PROGRESS
                        if task.status == models.TaskManage.STATUS_PENDING
                        else task.status
                    ),
                    "progress": task.progress,
                }
            )
            if can_update_progress
            else None
        ),
        "can_edit_task": (
            account.has_perm("app01.change_taskmanage")
            and task.status
            not in (
                models.TaskManage.STATUS_COMPLETED,
                models.TaskManage.STATUS_CANCELLED,
            )
        ),
        "can_view_source_order": account.has_perm("app01.view_order"),
    }


@require_GET
@account_permission_any(
    "app01.view_taskmanage",
    "app01.view_own_taskmanage",
)
def task_detail(req, task_id):
    """详情查询可见任务范围，其他任务编号无法越权查看"""
    account = get_current_account(req)
    task = get_object_or_404(
        visible_tasks_for(account).select_related(
            "executor", "executor__department", "created_by", "project", "source_order"
        ),
        pk=task_id,
    )
    # 默认从任务列表进入，返回时回到任务列表。
    context = _task_detail_context(account, task)
    context["detail_back_url"] = reverse("task_lst")
    context["detail_back_label"] = "返回任务列表"

    # 只有入口项目确实是当前任务所属项目时，才生成项目返回地址。
    # 这样不会把用户提交的任意 URL 当作跳转目标。
    from_project = req.GET.get("from_project")
    if task.project_id and from_project == str(task.project_id):
        context["detail_back_url"] = (
            # project/1/#project-tasks的url会让页面跳转到project/1/并滚动到html中id=project-tasks的区域显示
            f"{reverse('project_detail',kwargs={'project_id':task.project_id})}"
            "?tab=tasks#project-tasks"
        )

        context["detail_back_label"] = "返回项目"
    return render(req, "task_detail.html", context)


@require_POST
@account_permission("app01.update_own_taskmanage")
def task_progress(req, task_id):
    """ajax请求员工只更新自己被分配任务的状态和进度，并新增历史记录"""
    account = get_current_account(req)
    form = TaskProgressForm(data=req.POST)
    form_is_valid = form.is_valid()

    # 即使账号有自助更新权限，也必须再次确认任务执行人是本人。
    task_queryset = models.TaskManage.objects.filter(executor_id=account.employee_id)

    # select_for_update提供排他锁，必须在事务中实现，常解决高并发下的竟态
    previous_status = None
    previous_progress = None
    with transaction.atomic():
        task = task_queryset.select_for_update().filter(pk=task_id).first()
        if task is None:
            return JsonResponse(
                {"success": False, "error": "任务不存在或无权限更新"}, status=404
            )
        if task.status in (
            models.TaskManage.STATUS_COMPLETED,
            models.TaskManage.STATUS_CANCELLED,
        ):
            return JsonResponse(
                {"success": False, "error": "该任务已结束,不能更新进度"}, status=409
            )
        if form_is_valid:
            previous_status = task.status
            previous_progress = task.progress
            log = form.save(commit=False)
            log.task = task
            log.account = account

            # 当前状态保存在任务行上，历史说明保存在日志行里。
            task.status = log.status
            task.progress = log.progress
            task.save(update_fields=["status", "progress", "updated_at"])
            log.save()

    # 校验失败时重新显示错误，不写入任务或日志。
    if not form_is_valid:
        errors = {
            field: [str(error) for error in error_list]
            for field, error_list in form.errors.items()
        }
        return JsonResponse({"success": False, "errors": errors}, status=400)

    if (task.status, task.progress) != (previous_status, previous_progress):
        _notify_task_creator(
            task,
            actor=account,
            title=f"任务进度更新：{task.title}",
            body=f"当前状态：{task.get_status_display()}；完成进度：{task.progress}%",
        )
    return JsonResponse(
        {"success": True, "message": "进度已登记", "task_id": task.pk},
    )


@require_POST
@account_permission("app01.change_taskmanage")
def task_cancel(request, task_id):
    """从任务列表 AJAX 取消任务，并将取消原因写入进度日志"""
    account = get_current_account(request)
    form = TaskCancelForm(data=request.POST)

    # 先校验用户提交的数据，不占用任务行锁。
    form_is_valid = form.is_valid()

    with transaction.atomic():
        task = models.TaskManage.objects.select_for_update().filter(pk=task_id).first()
        if task is None:
            return JsonResponse({"success": False, "error": "任务不存在"}, status=404)
        if task.status in (
            models.TaskManage.STATUS_COMPLETED,
            models.TaskManage.STATUS_CANCELLED,
        ):
            return JsonResponse({"success": False, "error": "该任务已结束"}, status=409)

        if form_is_valid:
            task.status = models.TaskManage.STATUS_CANCELLED
            task.save(update_fields=["status", "updated_at"])

            # 状态更新和日志创建在同一事务中，确保同时成功或同时回滚。
            models.TaskProgressLog.objects.create(
                task=task,
                account=account,
                status=task.status,
                progress=task.progress,
                note=form.cleaned_data["reason"],
            )

    # 表单无效时没有写入数据，事务已结束，返回json给弹窗显示错误
    if not form_is_valid:
        errors = {
            field: [str(error) for error in error_list]
            for field, error_list in form.errors.items()
        }
        return JsonResponse({"success": False, "errors": errors}, status=400)

    recipient = models.Account.objects.filter(
        employee_id=task.executor_id, is_active=True
    ).first()
    if recipient:
        create_notification(
            account=recipient,
            actor=account,
            category=models.Notification.CATEGORY_TASK_REMINDER,
            title=f"任务已取消：{task.title}",
            body=form.cleaned_data["reason"],
            target_url=reverse("task_detail", kwargs={"task_id": task.pk}),
        )
    return JsonResponse({"success": True, "message": "任务已取消", "task_id": task.pk})
