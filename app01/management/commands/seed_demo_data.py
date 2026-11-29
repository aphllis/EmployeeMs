from datetime import date, timedelta
from decimal import Decimal

from decouple import config
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from app01 import models

DEMO_TAG = "DEMO-SEED"

# 演示账号只会加入这些已存在的角色组。
ROLE_NAMES = {
    "superadmin": "SuperAdmin",
    "hr": "HRAdmin",
    "business": "BusinessAdmin",
    "manager": "ProjectManager",
    "designer": "RegularEmployee",
}


class Command(BaseCommand):
    help = "创建或更新一组可重复运行的演示数据"

    def handle(self, *args, **options):
        # 密码从项目.env 或容器环境变量获取，不写入代码和命令输出
        demo_password = config("DEMO_SEED_PASSWORD", default="")
        if len(demo_password) < 8:
            raise CommandError(
                "请在本地 .env 中设置 DEMO_SEED_PASSWORD，且至少包含 8 个字符。"
            )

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

        # 已存在但没有权限的角色组通常表示还没有正确初始化 RBAC。
        empty_groups = [
            name for name, group in groups.items() if not group.permissions.exists()
        ]
        if empty_groups:
            raise CommandError(
                "以下角色组没有权限，请先运行init_rbac："
                + ", ".join(sorted(empty_groups))
            )

        self.created_count = 0
        self.updated_count = 0

        # 整批数据要么全部写入，要么全部回滚，避免只生成一半
        with transaction.atomic():
            self._seed(demo_password, groups)

        self.stdout.write(
            self.style.SUCCESS(
                f"演示数据完成:新建 {self.created_count} 条，"
                f"更新 {self.updated_count} 条。"
            )
        )
        self.stdout.write("演示账号用户名以demo_seed_开头;密码使用.env配置值。")

    def _upsert(self, model, lookup, defaults):
        """按稳定标识更新演示记录,首次运行时才创建。"""
        obj, created = model.objects.update_or_create(**lookup, defaults=defaults)
        if created:
            self.created_count += 1
        else:
            self.updated_count += 1
        return obj

    def _seed(self, demo_password, groups):
        today = timezone.localdate()
        year = today.year

        # 使用演示编码，避免和现有数据混杂

        # 更新或创建部门
        department_specs = {
            "info": ("DEMO-INFO", "演示信息部"),
            "hr": ("DEMO-HR", "演示人事部"),
            "business": ("DEMO-BIZ", "演示商务部"),
            "design": ("DEMO-DESIGN", "演示设计部"),
        }
        departments = {}
        for key, (code, title) in department_specs.items():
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

        # 更新或创建职位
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
                {"department": departments[department_key], "name": name},
                {
                    "description": f"{DEMO_TAG} 示例职位",
                    "is_active": True,
                },
            )

        # 所有演示账号都有对应员工
        employee_specs = {
            "superadmin": ("DEMO-E001", "演示系统管理员", "info", 1, 35),
            "hr": ("DEMO-E002", "演示人事专员", "hr", 2, 31),
            "business": ("DEMO-E003", "演示商务经理", "business", 2, 38),
            "manage": ("DEMO-E004", "演示项目负责人", "design", 1, 42),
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
                    "position": position[key],
                    "employment_status": models.Employee.EMPLOYMENT_ACTIVE,
                    "employment_end_date": None,
                    "entry_date": date(year, entry_month, 10),
                    "gender": gender,
                    "age": age,
                },
            )

        # 更新或创建账号
        accounts = {}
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
            accounts[key].groups.set([groups[group_name]])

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

        # 两个项目对应的商务工单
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
            # 工单状态变更记录
            self._upsert(
                models.OrderProgressLog,
                {
                    "order": orders[key],
                    "account": accounts["business"],
                    "note": f"{DEMO_TAG}|order-log|{key}",
                },
                {"status": status},
            )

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
            template = templates[key]
            project = projects["contracted"]
            # 项目资源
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

        # 更新或创建任务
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

        # 两条成果记录演示员工和项目负责人都能登记共享盘路径。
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
