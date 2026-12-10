from app01 import models

def visible_projects_for(account):
    """按当前账号权限返回允许查看的项目集合。项目负责人、商务人员可完全查看，员工只能看本人任务的项目"""
    queryset = models.Project.objects.all()

    if not account:
        return queryset.none()

    if account.has_perm("app01.view_project"):
        return queryset

    if account.has_perm("app01.view_assigned_project") and account.employee_id:
        return queryset.filter(
            tasks__executor_id=account.employee_id
        ).distinct()

    return queryset.none()