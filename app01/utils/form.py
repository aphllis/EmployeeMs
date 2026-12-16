from pathlib import PureWindowsPath, PurePosixPath
from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError

# from django.core.validators import RegexValidator
from django.db.models import Q, Sum
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import Group

from app01 import models
from app01.utils.bootstrap import BootstrapModelForm, BootstrapForm
from app01.utils.shared_paths import normalize_relative_share_path
from app01.utils.project_access import visible_projects_for

class DepartModelForm(BootstrapModelForm):
    title = forms.CharField(label="部门名")

    class Meta:
        model = models.Department
        fields = [
            "code",
            "title",
            "parent",
            "description",
            "sort_order",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["parent"].queryset = models.Department.objects.filter(
            is_active=True
        ).order_by("sort_order", "title")

        # 编辑时，不能出现自己是自己的上级
        if self.instance.pk:
            self.fields["parent"].queryset = self.fields["parent"].queryset.exclude(
                pk=self.instance.pk
            )

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()

    def clean_parent(self):
        parent = self.cleaned_data.get("parent")
        current = parent

        # 防止把本部门或自己的下级部门设为上级，造成循环层级。
        while current:
            if self.instance.pk and current.pk == self.instance.pk:
                raise ValidationError("不能将本部门或下级部门设为上级部门")
            current = current.parent

        return parent


class PositionModelForm(BootstrapModelForm):
    class Meta:
        model = models.Position
        fields = ["department", "name", "description"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].required = True
        self.fields["department"].queryset = models.Department.objects.filter(
            is_active=True
        ).order_by("title")


class EmployeeModelForm(BootstrapModelForm):
    name = forms.CharField(min_length=2, label="姓名")
    gender=forms.TypedChoiceField(
        label="性别",
        choices=models.Employee.gender_choices,
        coerce=int,
        required=False,
        empty_value=None,
        widget=forms.RadioSelect,
    )
    class Meta:
        model = models.Employee
        fields = [
            "name",
            "employee_no",
            "age",
            "gender",
            "entry_date",
            "department",
            "position",
        ]
        # 插件添加样式的手动写法（不利用源码）
        widgets = {"entry_date": forms.DateInput(attrs={"type": "date"})}

    # 下面的构造方法配置表单字段对象的属性，可以负责什么样的数据可以有效
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["department"].required = True
        self.fields["position"].required = True
        self.fields["department"].queryset = models.Department.objects.filter(
            is_active=True
        ).order_by("title")
        # department__is_active=True跨关联模型查询，默认条件为exact
        # Q,组合查询条件
        position_filter = Q(is_active=True, department__is_active=True)

        # 编辑员工时，保留当前职位选项，即使这个职位后来被停用了。self是当前表单实例，self.instance是关联的Employee模型对象
        if self.instance.pk and self.instance.position_id:
            position_filter |= Q(pk=self.instance.position_id)
        self.fields["position"].queryset = (
            models.Position.objects.filter(position_filter)
            .select_related("department")
            .order_by("department__title", "name")
        )

    # 多字段校验一般卸载clean方法中，单字段检验写在clean_字段名方法中。
    def clean(self):
        cleaned_data = super().clean()
        department = cleaned_data.get("department")
        position = cleaned_data.get("position")
        if department and position and position.department_id != department.pk:
            self.add_error("position", "所选职位不属于所选部门")
        return cleaned_data


class ProjectBusinessForm(BootstrapModelForm):
    """商务人员创建项目并维护客户、合同和负责人信息"""

    class Meta:
        model = models.Project
        fields = [
            "name",
            "customer_name",
            "project_type",
            "business_stage",
            "contract_signed_at",
            "contract_amount",
            "manager",
            "planned_start",
            "planned_end",
        ]
        widgets = {
            "contract_signed_at": forms.DateInput(attrs={"type": "date"}),
            "planned_start": forms.DateInput(attrs={"type": "date"}),
            "planned_end": forms.DateInput(attrs={"type": "date"}),
        }
        labels = {
            "contract_amount": "合同金额",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["manager"].required = False
        self.fields["manager"].queryset = (
            models.Account.objects.filter(
                is_active=True, employee__isnull=False, groups__name="ProjectManager"
            )
            .distinct()
            .order_by("username")
        )

    def clean_contract_amount(self):
        contract_amount = self.cleaned_data["contract_amount"]

        if self.instance.pk:
            received_total = self.instance.payments.aggregate(total=Sum("amount"))[
                "total"
            ] or Decimal("0.00")
            if contract_amount < received_total:
                raise ValidationError("合同金额不能低于项目累计到账金额")

        return contract_amount


class ProjectDesignForm(BootstrapModelForm):
    """项目负责人维护项目阶段和设计要求"""

    class Meta:
        model = models.Project
        fields = ["stage", "status", "design_requirements"]
        widgets = {
            "design_requirements": forms.Textarea(attrs={"rows": 6}),
        }


class ProjectResourceForm(BootstrapModelForm):
    """共享盘资料表单。用户只录入共享盘键和相对路径，禁止填写绝对路径"""

    class Meta:
        model = models.ProjectResource
        fields = [
            "display_name",
            "path_template",
            "category",
            "resource_type",
            "share_root",
            "relative_path",
            "note",
            "is_active",
        ]
        widgets = {
            "note": forms.Textarea(attrs={"rows": 3}),
        }
    # 此时project是强制关键字参数
    def __init__(self, *args, project,**kwargs):
        super().__init__(*args, **kwargs)
        self.project=project

        # 只允许新路径选择启用模板；编辑时保留原来使用的停用模板选项。
        template_filter=Q(is_active=True)
        if self.instance.path_template_id:
            template_filter|= Q(pk=self.instance.path_template_id)
        self.fields["path_template"].queryset=(
            models.ProjectPathTemplate.objects.filter(template_filter)
            .order_by("sort_order","name")
        )

        # 留空相对路径时，可由模板生成；类别和共享盘也由模板带入。
        for field_name in ("relative_path", "category", "resource_type", "share_root"):
            self.fields[field_name].required = False
        
    def clean_relative_path(self):
        # ProjectResourceForm 允许用户选择模板、暂时不填写实际路径，
        # 之后在 clean() 中用“项目编号 + 模板路径”生成它。因此要先让空值通过字段清洗
        raw_path = self.cleaned_data.get("relative_path", "").strip()
        if not raw_path:
            return ""
        # normalize_relative_share_path("") 不会返回空字符串，而是触发 ValidationError：这个函数规定传入路径必须非空。
        return normalize_relative_share_path(raw_path)

    def clean(self):
        cleaned_data=super().clean()
        template=cleaned_data.get("path_template")
        relative_path=cleaned_data.get("relative_path")
        if template:
            # 模板提供类别、资源类型和共享盘默认值。
            cleaned_data["category"] = template.category
            cleaned_data["resource_type"] = template.resource_type
            cleaned_data["share_root"] = template.share_root

            # 相对路径为空时，以项目编号作为项目目录，再接模板路径。
            if not relative_path:
                generated_path = (
                    f"{self.project.project_code}/{template.relative_path}"
                )
                try:
                    cleaned_data["relative_path"] = (
                        normalize_relative_share_path(generated_path)
                    )
                except ValidationError as exc:
                    self.add_error("relative_path", exc)
        else:
            # 不使用模板时，这些值必须由用户手动填写。
            for field_name, label in (
                ("category", "资料类别"),
                ("resource_type", "资源类型"),
                ("share_root", "共享盘"),
                ("relative_path", "实际相对路径"),
            ):
                if not cleaned_data.get(field_name):
                    self.add_error(field_name, f"请选择或填写{label}")

        return cleaned_data
class ProjectPathTemplateForm(BootstrapModelForm):
    class Meta:
        model = models.ProjectPathTemplate
        fields = [
            "name",
            "category",
            "resource_type",
            "share_root",
            "relative_path",
            "note",
            # "sort_order",
            # "is_active",
        ]
        widgets = {"note": forms.Textarea(attrs={"rows":3}),}

    def clean_relative_path(self):
        return normalize_relative_share_path(self.cleaned_data["relative_path"])

class ProjectPaymentForm(BootstrapModelForm):
    amount = forms.DecimalField(
        label="到账金额", min_value=0.01, max_digits=14, decimal_places=2
    )

    class Meta:
        model = models.ProjectPayment
        fields = ["source_order", "amount", "received_on", "note"]
        widgets = {
            "received_on": forms.DateInput(attrs={"type": "date"}),
            "note": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, project, received_total=Decimal("0.00"), **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project
        self.received_total = received_total or Decimal("0.00")

        # Project 不在表单字段中，但 ProjectPayment.clean() (模型对象的clean方法)需要它。
        self.instance.project = project

        self.fields["source_order"].required = False
        self.fields["source_order"].queryset = models.Order.objects.filter(
            project=project, type=4
        ).order_by("-created_at")

    def clean(self):
        cleaned_data = super().clean()
        source_order = cleaned_data.get("source_order")
        amount = cleaned_data.get("amount")

        if source_order and source_order.project_id != self.project.pk:
            self.add_error("source_order", "请选择当前项目的收款/开票工单")

        if (
            amount is not None
            and self.received_total + amount > self.project.contract_amount
        ):
            self.add_error(
                "amount",
                "本次到账会使项目累计回款超过合同金额",
            )

        return cleaned_data


class TaskAssignmentForm(BootstrapModelForm):
    """项目负责人使用：维护任务内容和分配对象"""

    class Meta:
        model = models.TaskManage
        fields = [
            "project",
            "source_order",
            "level",
            "title",
            "detail",
            "executor",
            "due_date",
        ]
        widgets = {
            "detail": forms.Textarea(attrs={"rows": 4}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
        }

        labels = {
            "level": "优先级",
            "title": "任务名称",
            "detail": "任务说明",
            "executor": "执行员工",
            "due_date": "截止日期",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["project"].required = False
        self.fields["project"].queryset = models.Project.objects.exclude(
            status__in=["completed", "terminated"]
        ).order_by("project_code")

        self.fields["source_order"].required = False
        self.fields["source_order"].queryset = models.Order.objects.exclude(
            status__in=[
                models.Order.STATUS_COMPLETED,
                models.Order.STATUS_REJECTED,
                models.Order.STATUS_CANCELLED,
            ]
        ).order_by("-created_at")

        # 只允许把任务分配给有启用登录账号的员工。
        self.fields["executor"].queryset = (
            models.Employee.objects.filter(login_account__is_active=True)
            .select_related("department")
            .order_by("name")
        )

    def clean(self):
        cleaned_data = super().clean()
        project = cleaned_data.get("project")
        source_order = cleaned_data.get("source_order")

        if source_order and source_order.project_id != (
            project.pk if project else None
        ):
            self.add_error(
                "source_order",
                "任务项目必须和来源工单所属项目一致",
            )
        return cleaned_data

class TaskArtifactForm(BootstrapModelForm):
    """任务成果表单"""
    class Meta:
        model = models.TaskArtifact
        fields = [
            "display_name",
            "resource_type",
            "share_root",
            "relative_path",
            "note",
        ]
        widgets = {
            "note": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_relative_path(self):
        return normalize_relative_share_path(
            self.cleaned_data["relative_path"]
        )

class TaskProgressForm(BootstrapModelForm):
    """员工使用：不能从表单修改任务标题、执行人等字段。"""

    # ChoiceField 是一个用于处理“下拉选择框”（Select）或单选列表的字段。
    # 限制用户只能从预先定义好的选项列表中选择一个值，如果用户提交了不在列表中的选项，表单验证就会报错。
    status = forms.ChoiceField(
        label="任务状态",
        choices=(
            (models.TaskManage.STATUS_IN_PROGRESS, "进行中"),
            (models.TaskManage.STATUS_BLOCKED, "受阻"),
            (models.TaskManage.STATUS_COMPLETED, "已完成"),
        ),
    )

    progress = forms.IntegerField(label="完成进度(%)", min_value=0, max_value=100,widget=forms.NumberInput(
        attrs={
            "min":"0",
            "max":"100",
            "step":"1",#只允许整数
        }
    ))

    class Meta:
        model = models.TaskProgressLog
        fields = ["status", "progress", "note"]
        widgets = {
            "note": forms.Textarea(attrs={"rows": 4}),
        }
        labels = {
            "note": "进度说明",
        }

    def clean(self):
        cleaned_data = super().clean()

        # 标记完成时，进度必须达到 100%。
        if (
            cleaned_data.get("status") == models.TaskManage.STATUS_COMPLETED
            and cleaned_data.get("progress") != 100
        ):
            self.add_error("progress", "状态为已完成时，进度必须是 100%。")

        return cleaned_data


class TaskCancelForm(BootstrapForm):
    """项目负责人取消任务时原因说明"""

    reason = forms.CharField(
        label="撤销说明",
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class OrderForm(BootstrapModelForm):
    """商务人员编辑工单资料和指派对象"""

    price = forms.DecimalField(
        label="事项金额",
        min_value=0,
        max_digits=12,
        decimal_places=2,
    )

    class Meta:
        model = models.Order
        fields = [
            "project",
            "title",
            "type",
            "price",
            "expected_payment_date",
            "assignee",
            "detail",
        ]
        widgets = {
            "expected_payment_date": forms.DateInput(attrs={"type": "date"}),
            "detail": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 负责人必须是启用账号，且关联员工，并属于商务或项目负责人角色。
        self.fields["assignee"].required = True
        self.fields["assignee"].queryset = (
            models.Account.objects.filter(
                is_active=True,
                employee__isnull=False,
                groups__name__in=["BusinessAdmin", "ProjectManager"],
            )
            .distinct()
            .order_by("username")
        )
        # 项目如果存在,要排除已完成和已终止的状态的
        self.fields["project"].required = False
        self.fields["project"].queryset = models.Project.objects.exclude(
            status__in=["completed", "terminated"]
        ).order_by("project_code")


class OrderProgressForm(BootstrapModelForm):
    """工单负责人更新处理状态并留下说明"""

    status = forms.TypedChoiceField(
        label="处理状态",
        choices=models.Order.STATUS_CHOICES,
        coerce=int,
    )

    class Meta:
        model = models.OrderProgressLog
        fields = ["status", "note"]
        # 前端渲染控件
        widgets = {
            "note": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {"note": "处理说明"}


class LoginForm(BootstrapForm):
    username = forms.CharField(
        label="用户名", widget=forms.TextInput(attrs={"autocomplete": "off"})
    )
    password = forms.CharField(
        label="密码", widget=forms.PasswordInput(render_value=True), required=True
    )
    code = forms.CharField(
        label="验证码",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
        required=True,
    )

    # 取消旧的md5的密码加密模式，后续渐进改成django支持的新的加密模式譬如PBKDF2等
    # def clean_password(self):
    #     pwd = md5(self.cleaned_data["password"])
    #     return pwd


# 当前登录账号修改自己密码
class AccountChangePasswordForm(BootstrapForm):
    old_password = forms.CharField(
        label="旧密码",
        widget=forms.PasswordInput,
    )
    new_password = forms.CharField(
        label="新密码",
        widget=forms.PasswordInput,
    )
    confirm_password = forms.CharField(
        label="确认密码",
        widget=forms.PasswordInput(render_value=True),
    )

    def __init__(self, *args, current_account=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_account = current_account

    def clean_old_password(self):
        old_password = self.cleaned_data.get("old_password")

        if not self.current_account:
            raise ValidationError("账号不存在")

        if not check_password(old_password, self.current_account.password):
            raise ValidationError("旧密码错误")

        return old_password

    def clean_confirm_password(self):
        new_password = self.cleaned_data.get("new_password")
        confirm_password = self.cleaned_data.get("confirm_password")

        if new_password != confirm_password:
            raise ValidationError("两次密码不一致")

        return confirm_password


class ProfileInfoForm(BootstrapModelForm):
    introduction=forms.CharField(
        label="个人简介",
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"rows":4,"placeholder":"简单介绍你的专业方向，工作经验或兴趣"})
    )
    class Meta:
        model = models.ProfileInfo
        fields = ["nickname", "signature","introduction"]
        labels={"signature":"个性签名"}

class ProfileCardUpdateForm(BootstrapForm):
    """左侧个人名片局部编辑表单"""
    field_name=forms.ChoiceField(
        choices=(
            ("signature","个性签名"),
            ("introduction","个人简介")
        )
    )
    value=forms.CharField(
        label="内容",
        required=False,
        max_length=500,
        widget=forms.Textarea(attrs={'rows':4}),
    )
    def clean(self):
        cleaned_data=super().clean()
        field_name=cleaned_data.get("field_name")
        value=cleaned_data.get("value","")
        # 个性签名模型字段最多128字，简介最多500字
        max_lengths={
            "signature":128,
            "introduction":500
        }
        max_length=max_lengths.get(field_name)
        if max_length and len(value)>max_length:
            self.add_error("value",f"该内容最多填写{max_length}个字符")
        return cleaned_data

class ProfileTagForm(BootstrapForm):
    """个人主页标签"""
    name=forms.CharField(
        label="标签名称",
        max_length=20,
        # 去掉字符串开头结尾的空白字符
        strip=True
    )
class AvatarUploadForm(BootstrapForm):
    avatar = forms.ImageField(label="头像",widget=forms.FileInput(attrs={'accept':"image/*"}))

    def clean_avatar(self):
        avatar=self.cleaned_data["avatar"]
        if avatar.size>5*1024*1024:
            raise ValidationError("头像不能超过 5MB")
        return avatar

class AccountModelForm(BootstrapModelForm):
    confirm_password = forms.CharField(
        label="确认密码",
        widget=forms.PasswordInput(render_value=True),
    )
    password = forms.CharField(
        label="密码",
        max_length=128,
        widget=forms.PasswordInput(),
    )
    is_active = forms.TypedChoiceField(
        label="是否启用",
        choices=((True, "是"), (False, "否")),
        coerce=lambda value: value == "True",
        widget=forms.RadioSelect,
    )

    class Meta:
        model = models.Account
        fields = ["username", "password", "confirm_password", "is_active"]

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if not password:
            raise ValidationError("密码不能为空")
        return password

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm_password = cleaned.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "密码不一致")
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.password = make_password(self.cleaned_data["password"])
        if commit:
            obj.save()
        return obj


class AccountResetModelForm(BootstrapModelForm):
    password = forms.CharField(
        label="新密码",
        max_length=128,
        widget=forms.PasswordInput(),
    )
    confirm_password = forms.CharField(
        label="确认密码",
        widget=forms.PasswordInput(render_value=True),
    )

    class Meta:
        model = models.Account
        fields = ["password", "confirm_password"]

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password")
        confirm_password = cleaned.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "密码不一致")
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.password = make_password(self.cleaned_data["password"])
        if commit:
            obj.save(update_fields=["password", "updated_at"])
        return obj


class AccountRoleForm(forms.ModelForm):

    # ModelMultipleChoiceField专门用来处理 “多对多（ManyToManyField）” 或 “外键（ForeignKey，反向多选）” 关系的表单字段。
    # 配合不同的 Widget（小部件） 来改变它的外观：
    # 复选框组（CheckboxSelectMultiple）：最常见，渲染成一排并排的复选框，方便用户直接勾选多个。
    groups = forms.ModelMultipleChoiceField(
        label="角色",
        queryset=Group.objects.all(),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = models.Account
        fields = ["groups"]

    def clean_groups(self):
        groups = self.cleaned_data.get("groups")
        if groups is None or groups.filter(name="SuperAdmin").exists():
            return groups

        other_superadmin_count = (
            models.Account.objects.filter(groups__name="SuperAdmin")
            .exclude(pk=self.instance.pk)
            .distinct()
            .count()
        )

        if other_superadmin_count == 0:
            raise ValidationError("系统至少需要保留一个 SuperAdmin")
        return groups

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["groups"].queryset = Group.objects.exclude(name="RegularEmployee")

    def save(self, commit=True):
        account = super().save(commit)
        if account.employee_id:
            regular_employee_group = Group.objects.get(name="RegularEmployee")
            account.groups.add(regular_employee_group)
        return account





class EmployeeCreateForm(EmployeeModelForm):
    account_username = forms.CharField(
        label="登录用户名",
        max_length=32,
    )
    initial_password = forms.CharField(
        label="初始密码",
        widget=forms.PasswordInput,
        strip=False,
    )
    confirm_password = forms.CharField(
        label="确认初始密码", widget=forms.PasswordInput, strip=False
    )

    def clean_account_username(self):
        username = self.cleaned_data["account_username"].strip()
        if models.Account.objects.filter(username__iexact=username).exists():
            raise ValidationError("登录用户名已存在")
        return username

    # 跨字段校验
    def clean(self):
        # 显示调用父类clean方法的原因是，可以启用后续模型唯一性校验
        # 实际super().clean()就是self.cleaned_data
        cleaned_data = super().clean()
        password = cleaned_data.get("initial_password")
        confirm_password = cleaned_data.get("confirm_password")

        if password and confirm_password and password != confirm_password:
            self.add_error("confirm_password", "两次输入密码不一致")
        return cleaned_data


class ArticleForm(BootstrapModelForm):
    class Meta:
        model = models.Article
        fields = ["title", "category", "summary", "content", "project"]
        widgets = {
            "summary": forms.Textarea(attrs={"rows": 3}),
            "content": forms.Textarea(
                attrs={
                    "rows": 14,
                    "placeholder": "分享技术经验，设计巧思或成果说明",
                }
            ),
        }

    def __init__(self, *args, account,**kwargs):
        super().__init__(*args, **kwargs)

        # 只能把当前账号有权查看的项目关联到文章，避免通过表单泄露项目
        self.fields["project"].queryset=(
            visible_projects_for(account).order_by("project_code")
        )
        self.fields["project"].required=False


