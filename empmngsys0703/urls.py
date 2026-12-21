"""
URL configuration for empmngsys0703 project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.urls import path, re_path, include
from django.views.static import serve
from django.conf import settings

from rest_framework.routers import DefaultRouter
from app01.views.api_views import EmployeeViewSet, DepartmentViewSet

from app01.views import (
    department,
    notification,
    position,
    login,
    task,
    order,
    chart,
    profile,
    employee_import,
    project,
    account,
    employee,
    path_template,
    article,
)
from app01.api import department_api, employee_api

router = DefaultRouter()
router.register(r"employees", EmployeeViewSet)
router.register(r"departments", DepartmentViewSet)

urlpatterns = [
    # RESTFUL API django原生实现
    path("api/v1/departments/", department_api),
    path("api/v1/departments/<int:department_id>/", department_api),
    path("api/v1/employees/", employee_api),
    path("api/v1/employees/<int:employee_id>/", employee_api),
    re_path(
        r"^media/(?P<path>.*)$",
        serve,
        {"document_root": settings.MEDIA_ROOT},
        name="media",
    ),
    # RESTFUL API DRF实现
    path("api/v2/", include(router.urls)),
    # 部门管理
    path("department/lst/", department.department_lst, name="department_lst"),
    path("department/add/", department.department_add, name="department_add"),
    path(
        "department/<int:nid>/status/",
        department.department_status,
        name="department_status",
    ),
    path("department/edit/", department.department_edit, name="department_edit"),
    # 职位管理
    path("position/lst/", position.position_lst, name="position_lst"),
    path("position/add/", position.position_add, name="position_add"),
    path("position/<int:nid>/edit/", position.position_edit, name="position_edit"),
    path(
        "position/<int:nid>/status/", position.position_status, name="position_status"
    ),
    # 员工管理
    path("employee/lst/", employee.employee_lst, name="employee_lst"),
    path("employee/add/", employee.employee_add, name="employee_add"),
    path("employee/<int:nid>/edit/", employee.employee_edit, name="employee_edit"),
    path(
        "employee/<int:nid>/offboard/",
        employee.employee_offboard,
        name="employee_offboard",
    ),
    # 员工批量导入
    path(
        "employee/import/", employee_import.employee_import_page, name="employee_import"
    ),
    path(
        "employee/import/template/",
        employee_import.employee_import_template,
        name="employee_import_template",
    ),
    path(
        "employee/import/preview/",
        employee_import.employee_import_preview,
        name="employee_import_preview",
    ),
    path(
        "employee/import/confirm/",
        employee_import.employee_import_confirm,
        name="employee_import_confirm",
    ),
    # 账号管理
    path("account/lst/", account.account_lst, name="account_lst"),
    path("account/<int:nid>/status/", account.account_status, name="account_status"),
    path(
        "account/<int:nid>/reset/",
        account.account_reset_password,
        name="account_reset_password",
    ),
    path(
        "account/<int:nid>/role/",
        account.account_update_roles,
        name="account_update_roles",
    ),
    # 登录
    path("login/", login.login_ds, name="login"),
    path("logout/", login.logout_ds, name="logout"),
    path("img/code/", login.img_code, name="login_captcha"),
    # 任务管理
    path("task/lst/", task.task_lst, name="task_lst"),
    path("task/add/", task.task_add, name="task_add"),
    path(
        "task/<int:task_id>/",
        task.task_detail,
        name="task_detail",
    ),
    path(
        "task/<int:task_id>/edit/",
        task.task_edit,
        name="task_edit",
    ),
    path(
        "task/<int:task_id>/progress/",
        task.task_progress,
        name="task_progress",
    ),
    path(
        "task/<int:task_id>/cancel/",
        task.task_cancel,
        name="task_cancel",
    ),
    # 任务成果登记
    path(
        "task/<int:task_id>/artifacts/add/",
        task.task_artifact_add,
        name="task_artifact_add",
    ),
    # 商务工单
    path("order/lst/", order.order_lst, name="order_lst"),
    path("order/add/", order.order_add, name="order_add"),
    path(
        "order/<int:order_id>/",
        order.order_detail,
        name="order_detail",
    ),
    path(
        "order/<int:order_id>/edit/",
        order.order_edit,
        name="order_edit",
    ),
    path(
        "order/<int:order_id>/status/",
        order.order_status,
        name="order_status",
    ),
    # 项目管理
    path("project/lst/", project.project_lst, name="project_lst"),
    path("project/add/", project.project_add, name="project_add"),
    path(
        "project/<int:project_id>/",
        project.project_detail,
        name="project_detail",
    ),
    path(
        "project/<int:project_id>/edit/",
        project.project_edit,
        name="project_edit",
    ),
    path(
        "project/<int:project_id>/resources/add/",
        project.project_resource_add,
        name="project_resource_add",
    ),
    path(
        "project/<int:project_id>/resources/<int:resource_id>/edit/",
        project.project_resource_edit,
        name="project_resource_edit",
    ),
    path(
        "project/<int:project_id>/payments/add/",
        project.project_payment_add,
        name="project_payment_add",
    ),
    # 项目公共路径模版
    path(
        "project/path-templates/",
        path_template.project_path_template_lst,
        name="project_path_template_lst",
    ),
    path(
        "project/path-templates/add/",
        path_template.project_path_template_add,
        name="project_path_template_add",
    ),
    path(
        "project/path-templates/<int:nid>/edit/",
        path_template.project_path_template_edit,
        name="project_path_template_edit",
    ),
    path(
        "project/path-templates/<int:nid>/status/",
        path_template.project_path_template_status,
        name="project_path_template_status",
    ),
    # 数据统计
    path("chart/lst/", chart.chart_lst, name="chart_lst"),
    path("chart/data/", chart.chart_data, name="chart_data"),
    # 个人中心
    path("profile/", profile.profile, name="profile"),
    path("profile/password/", profile.change_password, name="profile_password"),
    path("profile/avatar/", profile.change_avatar, name="profile_avatar"),
    path(
        "profile/card/update/", profile.profile_card_update, name="profile_card_update"
    ),
    path("profile/tags/add", profile.profile_tag_add, name="profile_tag_add"),
    path(
        "profile/tags/<int:tag_id>/delete/",
        profile.profile_tag_delete,
        name="profile_tag_delete",
    ),
    path(
        "profile/tags/<int:tag_id>/edit",
        profile.profile_tag_update,
        name="profile_tag_update",
    ),
    path(
        "profile/notifications/preferences/",
        profile.notification_preference_update,
        name="notification_preference_update",
    ),
    # 站内通知
    path("notifications/", notification.notification_center, name="notification_center"),
    path("notifications/feed/", notification.notification_feed, name="notification_feed"),
    path(
        "notifications/<int:notification_id>/read/",
        notification.notification_mark_read,
        name="notification_mark_read",
    ),
    path(
        "notifications/read-all/",
        notification.notification_mark_all_read,
        name="notification_mark_all_read",
    ),
    # 文章
    path("articles/add/", article.article_add, name="article_add"),
    path(
        "articles/<int:article_id>/",
        article.article_detail,
        name="article_detail",
    ),
    path(
        "articles/<int:article_id>/edit/",
        article.article_edit,
        name="article_edit",
    ),
]
