from decimal import Decimal
from datetime import date, timedelta

from decouple import config
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.models import Group
from django.db.models.deletion import ProtectedError
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError

from app01 import models

# 演示命名空间
DEMO_TAG = "DEMO-SEED"

# 演示账号只会加入这些已存在的角色组。
ROLE_NAMES = {
    "superadmin": "SuperAdmin",
    "hr": "HRAdmin",
    "business": "BusinessAdmin",
    "manager": "ProjectManager",
    "designer": "RegularEmployee",
}


# 自定义管理命令
class Command(BaseCommand):
    help = "创建、更新或清理一组可重复运行的演示数据"

    # add_arguments() 是 Django 自定义管理命令的扩展方法，用来定义命令行可接受的参数。
    # 这里定义了一个可选开关 --clear，这段代码只是声明参数，不会执行删除。具体删除逻辑通常写在命令的 handle() 中
    # Django 调用这个方法时，会把命令行解析器 parser 传进来。它基于 Python 的 argparse。
    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            # 用户在命令行写了--clear，解析结果就是True,否则是False
            action="store_true",
            # 显示在命令帮助说明里的文字
            help="只删除演示命名空间的数据，不生成新数据",
        )

    def handle(self, *args, **options):
        if options["clear"]:
            self._clear_demo_data()
            return
        # 密码从项目.env 或容器环境变量获取，不写入代码和命令输出
        demo_password = config("DEMO_SEED_PASSWORD", default="")
        if len(demo_password) < 8:
            raise CommandError(
                "请在本地 .env 中设置 DEMO_SEED_PASSWORD，且至少包含 8 个字符。"
            )
        # 定义角色组
        groups = {
            group.name: group
            for group in Group.objects.filter(name__in=ROLE_NAMES.values())
        }
        missing_groups = set(ROLE_NAMES.values()) - set(groups)
        if missing_groups:
            raise CommandError(
                "缺少角色组:"
                + ", ".join(sorted(missing_groups))
                + ";请先运行init_rbac。"
            )

        # 已存在但没有权限的角色组通常表示还没有正确初始化RBAC。
        empty_groups = [
            name for name, group in groups.items() if not group.permissions.exists()
        ]
        if empty_groups:
            raise CommandError(
                "以下角色组没有权限，请先运行init_rbac："
                + ", ".join(sorted(empty_groups))
            )
        # 统计本次执行创建演示数据的新建条数以及更新条数
        self.created_count = 0
        self.updated_count = 0

        # 整批数据要么全部写入，要么全部回滚，避免只生成一半
        with transaction.atomic():
            self._seed(demo_password, groups)

        # 标准输出打印执行后的结果
        self.stdout.write(
            self.style.SUCCESS(
                f"演示数据完成:新建 {self.created_count} 条，"
                f"更新 {self.updated_count} 条。"
            )
        )
        self.stdout.write("演示账号用户名以demo_seed_开头;密码使用.env配置值。")

    def _upsert(self, model, lookup, defaults):
        """按稳定标识更新演示记录,首次运行时才创建。"""
        # 调用更新或创建方法,同时统计创建和更新条数
        obj, created = model.objects.update_or_create(**lookup, defaults=defaults)
        if created:
            self.created_count += 1
        else:
            self.updated_count += 1
        return obj

    def _seed(self, demo_password, groups):
        """写入演示数据的核心方法,使用演示编码，避免和现有数据混杂"""
        today = timezone.localdate()
        year = today.year

        # 更新或创建部门Department
        department_specs = {
            "info": ("DEMO-INFO", "演示信息部"),
            "hr": ("DEMO-HR", "演示人事部"),
            "business": ("DEMO-BIZ", "演示商务部"),
            "design": ("DEMO-DESIGN", "演示设计部"),
        }
        departments = {}
        for key, (code, title) in department_specs.items():
            # 根据部门编码查询，如果存在相同编码部门则更新数据，否则创建该编码的新部门
            departments[key] = self._upsert(
                models.Department,
                {"code": code},
                {
                    "title": title,
                    "description": f"{DEMO_TAG} 示例部门",
                    "sort_order": 900,
                    "is_active": True,
                },
            )

        # 更新或创建职位Position
        position_specs = {
            "superadmin": ("info", "演示系统管理员"),
            "hr": ("hr", "演示人事专员"),
            "business": ("business", "演示商务经理"),
            "manager": ("design", "演示项目负责人"),
            "designer": ("design", "演示建筑设计师"),
        }
        position = {}
        for key, (department_key, name) in position_specs.items():
            position[key] = self._upsert(
                models.Position,
                # 部门是position外键，作为查询条件之一，同时也说明建立演示数据顺序与模型之间的关系有关。
                {"department": departments[department_key], "name": name},
                {
                    "description": f"{DEMO_TAG} 示例职位",
                    "is_active": True,
                },
            )

        # 所有演示账号都有对应员工
        # 更新或创建员工Employee
        # specs中定义统一的key便于在相互关联关系同引用
        employee_specs = {
            "superadmin": ("DEMO-E001", "演示系统管理员", "info", 1, 35),
            "hr": ("DEMO-E002", "演示人事专员", "hr", 2, 31),
            "business": ("DEMO-E003", "演示商务经理", "business", 2, 38),
            "manager": ("DEMO-E004", "演示项目负责人", "design", 1, 42),
            "designer": ("DEMO-E005", "演示建筑设计师", "design", 2, 39),
        }
        employees = {}
        for index, (key, spec) in enumerate(employee_specs.items()):
            employee_no, name, department_key, gender, age = spec
            entry_month = max(1, today.month - index)
            employees[key] = self._upsert(
                models.Employee,
                {"employee_no": employee_no},
                {
                    "name": name,
                    "department": departments[department_key],
                    # specs中定义统一的key便于在相互关联关系同引用
                    "position": position[key],
                    "employment_status": models.Employee.EMPLOYMENT_ACTIVE,
                    "employment_end_date": None,
                    "entry_date": date(year, entry_month, 10),
                    "gender": gender,
                    "age": age,
                },
            )

        # 更新或创建账号Account
        accounts = {}
        # 利用角色组，与specs中的相同key创建账号群
        # specs中定义统一的key便于在相互关联关系同引用
        for key, group_name in ROLE_NAMES.items():
            username = f"demo_seed_{key}"
            email = f"{username}@example.invalid"

            accounts[key] = self._upsert(
                models.Account,
                {"username": username},
                {
                    "password": make_password(demo_password),
                    "email": email,
                    "email_verified": False,
                    "phone": None,
                    "phone_verified": False,
                    "employee": employees[key],
                    "is_active": True,
                },
            )

            # 演示账号角色有命令明确设定：不会修改其他账号角色
            # 为账号的角色赋予对应的角色组，账号与角色是多对多关系
            accounts[key].groups.set([groups[group_name]])

            # 利用账号与个人资料一对一关系，创建个人资料
            self._upsert(
                models.ProfileInfo,
                {"account": accounts[key]},
                {
                    "nickname": f"演示-{key}",
                    "signature": f"{DEMO_TAG} 示例个人资料",
                    "department": employees[key].department,
                    "position": employees[key].position.name,
                    "age": employees[key].age,
                    "gender": employees[key].gender,
                    "email": email,
                },
            )

            # 为演示账号准备通知偏好；重跑种子命令时保留用户已调整的开关。
            _, created = models.AccountNotificationPreference.objects.get_or_create(
                account=accounts[key]
            )
            if created:
                self.created_count += 1

        # 创建或更新项目公共路径模版
        # 模板是共享盘上的逻辑规则，不会真的在磁盘上创建目录。
        template_specs = {
            "brief": ("项目输入资料目录", "brief", "design", "DEMO-SEED/01_项目输入"),
            "contract": (
                "合同资料目录",
                "contract",
                "business",
                "DEMO-SEED/02_合同资料",
            ),
            "drawing": ("图纸目录", "drawing", "design", "DEMO-SEED/03_图纸目录"),
        }
        templates = {}
        for key, (name, category, share_root, relative_path) in template_specs.items():
            templates[key] = self._upsert(
                models.ProjectPathTemplate,
                {
                    "share_root": share_root,
                    "relative_path": relative_path,
                },
                {
                    "name": f"{DEMO_TAG} {name}",
                    "category": category,
                    "resource_type": "folder",
                    "note": f"{DEMO_TAG} 演示路径模板",
                    "sort_order": 900,
                    "is_active": True,
                    "created_by": accounts["business"],
                },
            )

        # 两个项目分别展示已签约和商务跟进中的状态。
        signed_month = max(1, today.month - 3)
        # 以商务阶段为键，项目模型示例为值构建项目字典
        projects = {
            "contracted": self._upsert(
                models.Project,
                {"project_code": "DEMO-PRJ-001"},
                {
                    "name": "演示项目：办公楼改造",
                    "customer_name": "演示客户甲",
                    "project_type": "architecture",
                    "business_stage": "contracted",
                    "contract_signed_at": date(year, signed_month, 5),
                    "stage": "schematic",
                    "status": "active",
                    "design_requirements": f"{DEMO_TAG} 示例设计要求",
                    "contract_amount": Decimal("1200000.00"),
                    "manager": accounts["manager"],
                    "planned_start": today - timedelta(days=20),
                    "planned_end": today + timedelta(days=60),
                    "created_by": accounts["business"],
                },
            ),
            "proposal": self._upsert(
                models.Project,
                {"project_code": "DEMO-PRJ-002"},
                {
                    "name": "演示项目：社区公共空间",
                    "customer_name": "演示客户乙",
                    "project_type": "landscape",
                    "business_stage": "proposal",
                    "contract_signed_at": None,
                    "stage": "concept",
                    "status": "active",
                    "design_requirements": f"{DEMO_TAG} 方案报价阶段示例",
                    "contract_amount": Decimal("0.00"),
                    "manager": accounts["manager"],
                    "planned_start": today,
                    "planned_end": today + timedelta(days=90),
                    "created_by": accounts["business"],
                },
            ),
        }

        # 两个项目对应的商务工单Order
        order_specs = {
            "quote_1": (
                "DEMO-ORD-001",
                projects["contracted"],
                "办公楼改造项目报价",
                1,
                Decimal("1200000.00"),
                models.Order.STATUS_COMPLETED,
            ),
            "payment_1": (
                "DEMO-ORD-002",
                projects["contracted"],
                "办公楼改造项目收款/开票",
                4,
                Decimal("400000.00"),
                models.Order.STATUS_COMPLETED,
            ),
            "quote_2": (
                "DEMO-ORD-003",
                projects["proposal"],
                "社区公共空间方案报价",
                1,
                Decimal("650000.00"),
                models.Order.STATUS_PROCESSING,
            ),
        }
        orders = {}
        for key, spec in order_specs.items():
            oid, project, title, order_type, price, status = spec
            orders[key] = self._upsert(
                models.Order,
                {"oid": oid},
                {
                    "project": project,
                    "title": title,
                    "type": order_type,
                    "price": price,
                    "status": status,
                    "expected_payment_date": today + timedelta(days=30),
                    "assignee": accounts["business"],
                    "created_by": accounts["business"],
                    "detail": f"{DEMO_TAG} 示例商务工单",
                },
            )
            # 工单状态变更记录OderProgressLog
            self._upsert(
                models.OrderProgressLog,
                {
                    "order": orders[key],
                    "account": accounts["business"],
                    "note": f"{DEMO_TAG}|order-log|{key}",
                },
                {"status": status},
            )

        # 演示文章使用稳定的键关联作者和项目，重复运行时更新原记录。
        article_specs = {
            "design_decisions": {
                "author": "designer",
                "title": "[DEMO-SEED] 设计方案如何形成可追溯的决策记录",
                "category": models.Article.CATEGORY_TECHNICAL,
                "summary": "整理设计方案讨论、依据和变更记录的方法。",
                "content": (
                    "设计方案评审时，应记录问题、决策依据、责任人和后续动作。\n"
                    "这有助于团队成员理解方案为什么这样确定，也便于后续复核。"
                ),
                "project": "contracted",
                "days_ago": 12,
            },
            "task_breakdown": {
                "author": "manager",
                "title": "[DEMO-SEED] 项目负责人如何拆解阶段任务",
                "category": models.Article.CATEGORY_DESIGN_CASE,
                "summary": "从项目阶段目标拆解到可跟踪的任务。",
                "content": (
                    "先明确阶段交付物，再按专业和依赖关系拆分任务。\n"
                    "任务需要有负责人、截止时间和可检查的完成标准。"
                ),
                "project": "contracted",
                "days_ago": 8,
            },
            "business_records": {
                "author": "business",
                "title": "[DEMO-SEED] 工单、项目与回款信息如何关联",
                "category": models.Article.CATEGORY_SHOWCASE,
                "summary": "说明商务工单与项目台账之间的对应关系。",
                "content": (
                    "工单记录商务事项和状态，项目记录整体合同信息，"
                    "回款记录实际到账。\n"
                    "把三者关联起来后，才能按项目汇总合同额和累计到账。"
                ),
                "project": "proposal",
                "days_ago": 4,
            },
        }
        # 保存后的文章对象也放入字典，后续如需建立关联可直接使用。
        articles = {}
        for key, spec in article_specs.items():
            articles[key] = self._upsert(
                models.Article,
                {
                    # 作者和标题组成稳定查询条件，重复运行不会重复创建文章。
                    "author": accounts[spec["author"]],
                    "title": spec["title"],
                },
                {
                    "category": spec["category"],
                    "summary": spec["summary"],
                    "content": spec["content"],
                    "project": projects[spec["project"]],
                    "status": models.Article.STATUS_PUBLISHED,
                    # 使用相对当前日期的发布时间，让演示列表看起来有时间先后。
                    "published_at": timezone.now() - timedelta(days=spec["days_ago"]),
                },
            )

        # 项目到账ProjectPayment
        # 实际到账记录总和为 40 万；低于演示项目的合同金额 120 万。
        first_payment_month = max(1, today.month - 2)
        second_payment_month = max(1, today.month - 1)
        for marker, amount, payment_month in (
            ("first", Decimal("250000.00"), first_payment_month),
            ("second", Decimal("150000.00"), second_payment_month),
        ):
            self._upsert(
                models.ProjectPayment,
                {
                    "project": projects["contracted"],
                    "note": f"{DEMO_TAG}|payment|{marker}",
                },
                {
                    "source_order": orders["payment_1"],
                    "amount": amount,
                    "received_on": date(year, payment_month, 15),
                    "recorded_by": accounts["business"],
                },
            )

        # 项目资料通过公共模板生成项目内路径；不会访问或创建共享盘文件。
        for key, display_name in (
            ("brief", "演示项目输入资料目录"),
            ("contract", "演示合同资料目录"),
            ("drawing", "演示图纸目录"),
        ):
            # 获取公共路径模版
            template = templates[key]
            # 获取项目
            project = projects["contracted"]
            # 项目资源ProjectResource
            self._upsert(
                models.ProjectResource,
                {
                    "project": project,
                    "display_name": f"{DEMO_TAG} {display_name}",
                },
                {
                    "path_template": template,
                    "category": template.category,
                    "resource_type": template.resource_type,
                    "share_root": template.share_root,
                    "relative_path": (
                        f"{project.project_code}/{template.relative_path}"
                    ),
                    "note": f"{DEMO_TAG} 项目资料路径示例",
                    "is_active": True,
                    "created_by": accounts["business"],
                },
            )

        # 更新或创建任务TaskManage
        task_specs = {
            "design": {
                "project": projects["contracted"],
                "executor": employees["designer"],
                "source_order": orders["quote_1"],
                "title": f"{DEMO_TAG} 办公楼方案设计",
                "status": models.TaskManage.STATUS_IN_PROGRESS,
                "progress": 45,
                "due_date": today + timedelta(days=5),
            },
            "manager_work": {
                "project": projects["contracted"],
                "executor": employees["manager"],
                "source_order": orders["quote_1"],
                "title": f"{DEMO_TAG} 办公楼成果复核",
                "status": models.TaskManage.STATUS_COMPLETED,
                "progress": 100,
                "due_date": today - timedelta(days=3),
            },
            "concept": {
                "project": projects["proposal"],
                "executor": employees["designer"],
                "source_order": orders["quote_2"],
                "title": f"{DEMO_TAG} 社区空间概念方案",
                "status": models.TaskManage.STATUS_PENDING,
                "progress": 0,
                "due_date": today + timedelta(days=20),
            },
        }
        tasks = {}
        for key, spec in task_specs.items():
            tasks[key] = self._upsert(
                models.TaskManage,
                {
                    "project": spec["project"],
                    "executor": spec["executor"],
                    "title": spec["title"],
                },
                {
                    "source_order": spec["source_order"],
                    "level": 2,
                    "detail": f"{DEMO_TAG} 示例任务说明",
                    "status": spec["status"],
                    "progress": spec["progress"],
                    "due_date": spec["due_date"],
                    "created_by": accounts["manager"],
                },
            )
            # 任务进度日志
            executor_key = "manager" if key == "manager_work" else "designer"
            self._upsert(
                models.TaskProgressLog,
                {
                    "task": tasks[key],
                    "account": accounts[executor_key],
                    "note": f"{DEMO_TAG}|task-log|{key}",
                },
                {
                    "status": spec["status"],
                    "progress": spec["progress"],
                },
            )

        # 两条成果记录演示员工和项目负责人都能登记共享盘路径。TaskArtifact
        artifact_specs = (
            (
                "design",
                "designer",
                "方案初稿",
                "DEMO-PRJ-001/06_工作成果/方案设计/方案初稿.pdf",
            ),
            (
                "manager_work",
                "manager",
                "复核意见",
                "DEMO-PRJ-001/06_工作成果/成果复核/复核意见.docx",
            ),
        )
        for task_key, account_key, display_name, relative_path in artifact_specs:
            self._upsert(
                models.TaskArtifact,
                {
                    "task": tasks[task_key],
                    "display_name": f"{DEMO_TAG} {display_name}",
                },
                {
                    "resource_type": "file",
                    "share_root": "design",
                    "relative_path": relative_path,
                    "note": f"{DEMO_TAG} 示例成果路径",
                    "submitted_by": accounts[account_key],
                },
            )

    def _clear_demo_data(self):
        """只删除演示命名空间数据；遇到非演示数据引用时整体回滚。"""
        deleted_count = 0
        retained_template_count = 0
        retained_org_count = 0
        try:
            with transaction.atomic():
                # 先收集相关主键，后续清理子表时使用。
                demo_tasks = models.TaskManage.objects.filter(
                    title__startswith=f"{DEMO_TAG} "
                )
                task_ids = list(demo_tasks.values_list("pk", flat=True))

                demo_orders = models.Order.objects.filter(oid__startswith="DEMO-ORD-")
                order_ids = list(demo_orders.values_list("pk", flat=True))

                demo_projects = models.Project.objects.filter(
                    project_code__startswith="DEMO-PRJ-"
                )
                project_ids = list(demo_projects.values_list("pk", flat=True))

                # TaskArtifact 和 TaskProgressLog 对任务、账号都有保护性外键，
                # 所以先删除带有演示标记的成果和进度日志。

                # delete()方法返回的是一个二元组(删除总数, 按模型分类的删除数量)
                # 如果删除的对象存在因外键 on_delete=CASCADE 而连带删除的其他对象，删除总数也会包括
                # 如果想要按模型分类删除的数量，需要拆开deleted_total, deleted_by_model = queryset.delete()，其中deleted_by_model 是按模型分类的字典
                # 例如{"app01.TaskArtifact": 3}
                deleted_count += models.TaskArtifact.objects.filter(
                    task_id__in=task_ids,
                    display_name__startswith=f"{DEMO_TAG} ",
                    note__startswith=DEMO_TAG,
                ).delete()[0]

                deleted_count += models.TaskProgressLog.objects.filter(
                    task_id__in=task_ids,
                    note__startswith=f"{DEMO_TAG}|",
                ).delete()[0]

                # 项目资料、回款和工单进度日志都使用 PROTECT 外键，
                # 必须先于项目或工单删除。
                deleted_count += models.ProjectResource.objects.filter(
                    project_id__in=project_ids,
                    display_name__startswith=f"{DEMO_TAG} ",
                    note__startswith=DEMO_TAG,
                ).delete()[0]

                deleted_count += models.ProjectPayment.objects.filter(
                    project_id__in=project_ids,
                    note__startswith=f"{DEMO_TAG}|payment|",
                ).delete()[0]

                deleted_count += models.OrderProgressLog.objects.filter(
                    order_id__in=order_ids,
                    note__startswith=f"{DEMO_TAG}|order-log|",
                ).delete()[0]

                # 再删除任务、工单和项目。若还有非演示数据引用它们，
                # PROTECT 会阻止删除并使整个事务回滚。
                deleted_count += demo_tasks.delete()[0]
                deleted_count += demo_orders.delete()[0]
                deleted_count += demo_projects.delete()[0]

                # 公共模板可能被其他真实项目引用。只有完全没有项目资料使用的演示模板才删除，避免把真实资料的模板外键置空。
                demo_templates = models.ProjectPathTemplate.objects.filter(
                    name__startswith=f"{DEMO_TAG} ",
                    relative_path__startswith=f"{DEMO_TAG}/",
                )
                for template in demo_templates:
                    if template.project_resources.exists():
                        retained_template_count += 1
                        continue
                    deleted_count += template.delete()[0]

                # 清理文章要早于演示账号；文章作者外键会保护账号记录。
                deleted_count += models.Article.objects.filter(
                    title__startswith="[DEMO-SEED] "
                ).delete()[0]

                # 删除演示账号前，所有由它们登记或创建的演示业务记录 已经处理完毕。ProfileInfo 会随 Account 级联删除。
                demo_usernames = [f"demo_seed_{key}" for key in ROLE_NAMES]
                deleted_count += models.Account.objects.filter(
                    username__in=demo_usernames
                ).delete()[0]

                # 如果某个演示员工后来被其他账号关联，则保留该员工。
                demo_employee_numbers = [
                    "DEMO-E001",
                    "DEMO-E002",
                    "DEMO-E003",
                    "DEMO-E004",
                    "DEMO-E005",
                ]
                deleted_count += models.Employee.objects.filter(
                    employee_no__in=demo_employee_numbers,
                    login_account__isnull=True,
                ).delete()[0]

                # 仅清理命令创建的职位；若仍有员工使用该职位，则保留。
                demo_department_codes = [
                    "DEMO-INFO",
                    "DEMO-HR",
                    "DEMO-BIZ",
                    "DEMO-DESIGN",
                ]
                demo_positions = models.Position.objects.filter(
                    department__code__in=demo_department_codes,
                    description=f"{DEMO_TAG} 示例职位",
                )
                for position in demo_positions:
                    if position.employees.exists():
                        retained_org_count += 1
                        continue
                    deleted_count += position.delete()[0]

                # 部门若仍被员工、职位、资料或子部门引用，就保留。
                demo_departments = models.Department.objects.filter(
                    code__in=demo_department_codes
                )
                for department in demo_departments:
                    is_referenced = (
                        department.employees.exists()
                        or department.positions.exists()
                        or department.profiles.exists()
                        or department.children.exists()
                    )
                    if is_referenced:
                        retained_org_count += 1
                        continue
                    deleted_count += department.delete()[0]
        # ProtectedError：当删除一个被其他模型关联引用的对象时，如果该关联字段设置了级联保护（on_delete=models.PROTECT），
        # Django 就会主动抛出这个异常，以防止关键数据被意外级联删除。
        except ProtectedError as exc:
            raise CommandError(
                "清理失败：有数据库记录仍引用演示数据，本次删除已整体回滚。"
                "请检查是否有非演示任务、工单或项目引用了演示员工、工单或项目。"
            ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"演示数据清理完成，共删除数据库记录 {deleted_count} 条。"
            )
        )

        if retained_template_count:
            self.stdout.write(
                self.style.WARNING(
                    f"保留了 {retained_template_count} 个仍被项目资料使用的演示路径模板。"
                )
            )

        if retained_org_count:
            self.stdout.write(
                self.style.WARNING(
                    f"保留了 {retained_org_count} 个仍被其他数据引用的演示部门或职位。"
                )
            )

        self.stdout.write(
            "本操作只处理数据库演示记录，不删除头像文件或共享盘中的文件。"
        )
