# EmployeeMs——企业员工与项目管理系统
EmployeeMs是一个基于Django开发的企业内部管理系统，以员工为中心，围绕账号权限，员工信息，任务管理，商务管理，数据分析及个人中心等业务场景开发。开发者基于其建筑设计从业背景，完成需求，开发，测试的闭环实践。

项目以 Django 为核心，逐步引入 Django REST Framework、Redis、pytest 和 Docker，实践 Web 应用开发中的接口设计、认证授权、自动化测试和开发环境工程化。
## 1. 技术栈

|分类|技术|
|---|---|
|后端框架|Python 3.13、Django 6.0.6|
|REST API|Django REST Framework 3.18.1|
|数据库|MySQL 8.0|
|缓存|Redis 7|
|ORM|Django ORM|
|自动化测试|pytest、pytest-django|
|数据处理|openpyxl、Pillow|
|配置管理|python-decouple、环境变量|
|容器化|Docker、Docker Compose|

## 2. 核心功能

### 组织与人事管理

- 部门管理及层级组织关系
    
- 职位管理
    
- 员工信息管理
    
- 员工入职、离职状态管理
    
- Excel 员工批量导入

### 账号与权限管理

- Account 统一登录账号模型
    
- 账号与员工信息关联
    
- 基于 Django Group / Permission 的角色权限管理
    
- 账号启用与禁用
    
- 管理员重置账号密码
    
- 角色分配与权限控制

### 项目与业务管理

- 项目台账及项目阶段管理
    
- 项目状态管理
    
- 项目资源及文件路径管理
    
- 项目款项记录
    
- 任务分配、进度更新及成果登记
    
- 商务工单管理

### 个人中心与协作

- 个人资料管理
    
- 密码修改
    
- 头像管理
    
- 站内通知
    
- 通知偏好设置
    
- 技术分享、设计案例及成果文章

### 数据统计

- 管理后台数据统计
    
- 根据角色权限展示相应统计内容

 ## 3. 项目结构

```text
EmployeeMs/
├── app01/
|	|—— management/               # Django自定义管理命令目录
│   │   |── commands/             # 存放可通过 `python manage.py` 调用的命令
│   │       ├── __init__.py    
│   │       ├── init_rbac.py      # 初始化角色、模型权限及角色权限配置
│   │       └── seed_demo_data.py # 生成或清理项目演示数据，支持重复执行
│   ├── migrations/            # 数据库迁移
│   ├── middleware/            # Django 中间件
│   ├── templates/             # 页面模板
│   ├── static/                # 静态资源
│   ├── utils/                 # 公共工具
│   ├── views/                 # 业务视图
│   │   ├── account.py         # 账号与角色管理
│   │   ├── api_views.py       # DRF ViewSet
│   │   ├── employee.py        # 员工管理
│   │   ├── employee_import.py # 员工批量导入
│   │   ├── project.py         # 项目管理
│   │   ├── task.py            # 任务管理
│   │   ├── login.py           # 登录认证
│   │   └── ...
│   ├── api.py                 # Django 原生 REST API
│   ├── authentication.py      # DRF Session 认证
│   ├── backends.py             # 自定义权限后端
│   ├── models.py               # 数据模型
│   ├── permissions.py          # DRF 权限控制
│   └── serializers.py          # DRF 序列化器
│
├── empmngsys0703/
│   ├── settings.py             # Django 配置
│   ├── urls.py                 # 项目路由
│   ├── wsgi.py
│   └── asgi.py
│
├── tests/
│   ├── helpers.py
│   ├── test_authentication.py
│   ├── test_department_api.py
│   ├── test_employee_api.py
│   └── test_exception.py
│
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example
├── pytest.ini
├── requirements.txt
└── manage.py
```
## 4. RESTful API 设计

项目保留了两种 API 实现，用于实践从原生 Django JSON API 到 DRF 的开发方式。

### 4.1 Django 原生 API：v1

统一前缀：`/api/v1/`

主要实现文件：`app01/api.py`

通过 Django 视图手动处理：

- HTTP 请求方法分发
    
- JSON 请求体解析
    
- 请求参数和字段校验
    
- ORM 数据查询及更新
    
- 分页逻辑
    
- HTTP 状态码与 JSON 响应

接口示例：

|HTTP 方法|接口|功能|
|---|---|---|
|GET|`/api/v1/departments/`|部门列表|
|POST|`/api/v1/departments/`|创建部门|
|GET|`/api/v1/departments/{id}/`|部门详情|
|PUT / PATCH|`/api/v1/departments/{id}/`|更新部门|
|DELETE|`/api/v1/departments/{id}/`|删除部门|
|GET|`/api/v1/employees/`|员工列表|
|POST|`/api/v1/employees/`|创建员工|
|GET|`/api/v1/employees/{id}/`|员工详情|
|PUT / PATCH|`/api/v1/employees/{id}/`|更新员工|
|DELETE|`/api/v1/employees/{id}/`|删除员工|

列表接口支持分页：

- `page`：页码，默认 1
    
- `page_size`：每页数量，默认 20，最大 100

员工列表支持姓名和部门筛选。
### 4.2 Django REST Framework：v2

统一前缀：`/api/v2/`

主要实现文件：

- `app01/views/api_views.py`
    
- `app01/serializers.py`
    
- `app01/authentication.py`
    
- `app01/permissions.py`

使用 DRF 的核心组件：

**ModelViewSet**

通过统一的 ViewSet 实现资源的列表、详情、创建、更新和删除操作，减少重复视图代码。

**ModelSerializer**

负责模型数据序列化、反序列化和字段校验。

**DefaultRouter**

自动注册资源路由，减少手动维护 URL 的工作。

**PageNumberPagination**

通过 DRF 全局分页配置统一处理列表分页。

接口示例：

|HTTP 方法|接口|功能|
|---|---|---|
|GET|`/api/v2/employees/`|员工列表|
|POST|`/api/v2/employees/`|创建员工|
|GET|`/api/v2/employees/{id}/`|员工详情|
|PUT / PATCH|`/api/v2/employees/{id}/`|更新员工|
|DELETE|`/api/v2/employees/{id}/`|删除员工|
|GET|`/api/v2/departments/`|部门列表|
|POST|`/api/v2/departments/`|创建部门|
## 5. Session 认证与 RBAC 权限控制

### 5.1 Account 统一账号模型

项目使用独立的 Account 模型作为系统登录账号，主要字段包括：

- username
- password
- email
- phone
- is_active
- employee
- groups
- created_at
- updated_at
Account 通过 OneToOneField 与 Employee 关联，通过 ManyToManyField 与 Django Group 关联。

将登录账号与员工业务资料分离，有利于统一管理系统账号和业务身份。

### 5.2 DRF Session 认证

自定义认证类：`AccountSessionAuthentication`

认证流程：

1. 浏览器携带 Session Cookie 发起 API 请求。
    
2. Django SessionMiddleware 读取 Session。
    
3. 从 Session 的 `info` 中获取 `account_id`。
    
4. 根据 account_id 查询 Account。
    
5. 检查账号是否存在以及是否处于启用状态。
    
6. 返回 Account 对象作为 DRF 的 `request.user`。

该方式将现有 Django Session 登录体系接入 DRF，不需要额外引入 JWT 登录流程。

### 5.3 RBAC 权限模型

项目基于 Django Group 和 Permission 实现角色权限管理。

```text
Account
   │
   └── Groups
          │
          └── Permissions
```

主要实现：

- Account 与 Group 关联。
    
- Group 与 Permission 关联。
    
- 自定义 `AccountPermissionBackend` 根据账号所属角色组查询权限。
    
- Account 实现 `has_perm()` 方法。
    
- 业务视图通过权限装饰器进行访问控制。
    
- DRF 通过 `HasAccountModelPermission` 实施模型级权限检查。

DRF Action 与模型权限映射：

|Action|权限|
|---|---|
|list / retrieve|view|
|create|add|
|update / partial_update|change|
|destroy|delete|

账号管理还定义了角色管理、密码重置等自定义权限。
## 6. 密码安全与兼容迁移

项目登录模块实现了旧密码格式兼容迁移：

- 兼容历史 MD5 密码记录。
    
- 用户使用正确密码登录后，自动使用 Django `make_password()` 更新密码。
    
- 后续登录使用 `check_password()` 验证 Django 密码哈希。

该方案用于在不要求所有历史用户同时重置密码的情况下，逐步迁移旧密码存储格式。

## 7. pytest 自动化测试

测试框架：

- pytest
    
- pytest-django
    
- Django Test Client
    
- DRF APIClient

测试配置位于 `pytest.ini`。

测试目录：

```text
tests/
├── helpers.py
├── test_authentication.py
├── test_department_api.py
├── test_employee_api.py
└── test_exception.py
```

测试覆盖方向：

|测试类型|测试内容|
|---|---|
|API CRUD|员工、部门的增删改查|
|Session 认证|未登录、无效 Session|
|账号状态|禁用或删除账号后的访问控制|
|RBAC 权限|有权限和无权限的接口访问|
|密码迁移|MD5 密码升级为 Django Password Hash|
|异常处理|不存在的资源、缺少必填字段|

测试中使用：

- `@pytest.mark.django_db` 管理数据库访问
    
- `APIClient` 模拟 DRF API 请求
    
- 测试 Session 模拟登录状态
    
- `monkeypatch` 模拟 Redis 验证码读取
    
- `refresh_from_db()` 验证数据库持久化结果
    
- `helpers.py` 中的辅助函数创建测试角色和权限

运行测试：

```bash
pytest
```
## 8. Docker 容器化开发环境

项目使用 Docker Compose 管理 Django、MySQL 和 Redis。

```text
             EmployeeMs
                  │
            Docker Compose
                  │
       ┌──────────┼──────────┐
       │          │          │
      web       mysql      redis
       │          │          │
     Django     MySQL       Redis
       │          │
       └──────────┘
```

### 8.1 Dockerfile

主要实践：

- 基于 `python:3.13-slim` 构建应用镜像。
    
- 安装 mysqlclient 所需系统编译依赖。
    
- 先复制 requirements.txt 并安装 Python 依赖，利用 Docker 构建缓存。
    
- 再复制项目代码。
    
- 暴露 Django 开发服务端口 8000。

### 8.2 Docker Compose

包含三个服务：

|服务|镜像/构建|端口|
|---|---|---|
|web|Dockerfile|8000:8000|
|mysql|mysql:8.0|3307:3306|
|redis|redis:7|6379:6379|

主要实践：

- 多容器服务编排。
    
- MySQL 健康检查。
    
- Web 服务等待 MySQL 健康后启动。
    
- 使用命名 Volume 持久化 MySQL 数据。
    
- 使用环境变量管理数据库配置。
    
- 开发阶段通过 bind mount 同步本地代码。

**注意：当前 Dockerfile 使用 Django runserver，Compose 配置面向本地开发与演示，不应直接作为生产部署方案。**

## 9. 环境配置

复制环境变量模板：

```bash
# Windows PowerShell
Copy-Item .env.example .env
```

根据实际环境修改 `.env`。

### Docker 环境

至少需要配置：

```env
SECRET_KEY=replace-with-your-secret-key
DEBUG=True

DB_NAME=your_db_name
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_HOST=mysql
DB_PORT=3306

REDIS_HOST=redis
REDIS_PORT=6379
```

项目路径配置根据实际文件服务器环境填写。

注意：

- Docker Compose 内部连接 MySQL 使用服务名 `mysql` 和容器端口 `3306`。
    
- Docker Compose 内部连接 Redis 使用服务名 `redis` 和容器端口 `6379`。
    
- `.env.example` 中的占位值不能直接用于真实部署。
    
- 不要将真实 `.env`、数据库密码或 SECRET_KEY 提交到 Git 仓库。

### 本地非 Docker 环境

如果直接在 Windows 本地运行 Django：

- MySQL HOST 通常设置为 `127.0.0.1`。
    
- Redis HOST 通常设置为 `127.0.0.1`。
    
- 根据本机实际端口调整数据库和 Redis 配置。
- ## 10. 本地运行

### 10.1 克隆项目

```bash
git clone https://github.com/aphllis/EmployeeMs.git
cd EmployeeMs
```

### 10.2 创建虚拟环境

```bash
python -m venv .venv
```

Windows PowerShell：

```powershell
.venv\Scripts\Activate.ps1
```

### 10.3 安装依赖

```bash
pip install -r requirements.txt
```

### 10.4 配置环境变量

复制 `.env.example` 为 `.env`，配置 MySQL、Redis 和 Django 环境变量。

### 10.5 数据库迁移

```bash
python manage.py migrate
```

### 10.6 启动开发服务器

```bash
python manage.py runserver
```

浏览器访问：

```text
http://127.0.0.1:8000/
```

## 11. Docker 启动

确保已经准备好 Docker Desktop 和 Docker Compose，并完成 `.env` 配置。

构建并启动：

```bash
docker compose up -d --build
```

查看容器：

```bash
docker compose ps
```

查看 Web 日志：

```bash
docker compose logs -f web
```

执行数据库迁移：

```bash
docker compose exec web python manage.py migrate
```

停止服务：

```bash
docker compose down
```

停止服务但保留 MySQL 数据卷。

如需删除数据卷，必须明确确认数据不再需要后再执行：

```bash
docker compose down -v
```
## 12. Django 自定义管理命令

项目使用 Django Management Commands 实现系统初始化和演示数据管理，将重复性的初始化、数据准备及清理操作封装为可复用的命令行工具。

命令位于：

```
app01/
└── management/
    └── commands/
        ├── __init__.py
        ├── init_rbac.py
        └── seed_demo_data.py
```

### 12.1 RBAC 权限初始化

命令：`init_rbac`

```
python manage.py init_rbac
```

主要功能：

- 自动创建或获取系统角色组。
    
- 根据角色配置获取对应 Django Model Permission。
    
- 分配模型级权限和自定义业务权限。
    
- 使用 `group.permissions.set()` 同步角色权限配置。
    
- 清除不在当前角色配置中的旧权限，避免重复初始化造成权限累积。

通过将角色和权限规则集中维护在管理命令中，减少手动配置数据库权限的工作，并使开发环境能够快速恢复统一的 RBAC 初始配置。

### 12.2 演示数据生成与更新

命令：`seed_demo_data`

```
python manage.py seed_demo_data
```

生成的数据包括：

- 部门、职位和员工；
    
- Account 演示账号及角色关联；
    
- 个人资料和通知偏好；
    
- 项目及项目路径模板；
    
- 商务工单及进度记录；
    
- 项目回款和项目资源；
    
- 任务、任务进度及成果记录；
    
- 文章及相关业务数据。

工程实现：

**幂等性处理**

使用 `update_or_create()` 和稳定业务标识创建或更新数据，避免重复运行命令时不断生成重复记录。

**事务管理**

使用 `transaction.atomic()` 包裹整批数据写入，发生异常时回滚本次事务，避免产生不完整的演示数据。

**演示数据隔离**

使用统一的 `DEMO-SEED` 标识、演示员工编号和演示账号前缀，将演示数据与真实业务数据区分。

**角色关联**

演示账号使用已初始化的 Django Group，并在生成数据前检查角色组和权限是否存在，避免创建缺少权限配置的演示账号。

**敏感配置管理**

演示账号密码从 `DEMO_SEED_PASSWORD` 环境变量读取，不在代码中硬编码密码。

### 12.3 演示数据清理

```
python manage.py seed_demo_data --clear
```

清理操作只处理命令创建的演示数据，不清理正常业务记录。

主要实现：

- 按外键依赖顺序清理子记录和关联业务数据。
    
- 使用 `DEMO-SEED` 标识限制删除范围。
    
- 对仍被其他数据引用的演示模板、部门和职位进行保留。
    
- 遇到 `ProtectedError` 时终止清理并回滚整个事务。
    
- 不删除头像文件或共享盘中的实际文件。

该命令提供了演示数据的可重复生成与安全清理能力，方便项目初始化、功能演示和测试环境准备。

> 注意：`init_rbac` 会按照代码中定义的角色规则重新同步对应角色组权限。修改角色配置后执行前，应确认权限变更符合预期；演示数据清理命令也应仅在确认目标数据库后使用。
## 13. 项目工程化实践总结

本项目重点实践了以下内容：

1. 从 Django 原生 JSON API 到 DRF ViewSet / Serializer 的接口开发方式演进。
    
2. 将已有 Django Session 登录体系接入 DRF 自定义认证。
    
3. 基于 Django Group / Permission 构建 RBAC 角色权限管理。
    
4. 使用自定义权限后端和 DRF Permission 控制接口访问。
    
5. 通过 pytest、pytest-django 和 APIClient 编写接口、认证、权限及异常测试。
    
6. 通过密码兼容迁移实现历史 MD5 密码向 Django Password Hash 的升级。
    
7. 使用 Dockerfile 和 Docker Compose 构建 Django + MySQL + Redis 开发环境。
8. Django自定义管理命令的实践应用，幂等性权限配置和安全添加与删除演示数据
    
9. 使用环境变量分离应用配置，并使用 Docker Volume 持久化数据库数据。
## 14. 后续改进方向
1. **邮箱与手机验证登录**

- 支持通过邮箱或手机号登录系统。
    
- 增加邮箱验证码、短信验证码校验机制。
    
- 完善验证码有效期、发送频率限制及错误次数控制。

2. **个人中心联系方式绑定**

- 支持用户在个人中心绑定、修改邮箱和手机号。
    
- 修改联系方式时进行验证码验证。
    
- 展示邮箱、手机号的绑定状态，完善联系方式变更的安全校验。

3. **AI 助手集成**

- 集成大语言模型 API，构建系统内的 AI 助手。
    
- 支持通过自然语言查询员工、部门、项目等业务信息。
    
- 探索业务数据分析、报表解读及管理辅助功能。
    
- 结合现有 RBAC 权限体系，确保 AI 助手只能访问当前用户有权查看的业务数据。

4. **系统安全与性能优化**

- 进一步完善认证、授权及接口安全机制。
    
- 优化数据库查询、缓存策略和接口响应性能。
    
- 补充自动化测试覆盖率，完善持续集成与部署流程。