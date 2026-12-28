# rockets-manage-2 · Kerbal 航天计划管理器

《坎巴拉太空计划》(Kerbal Space Program) 玩家的**发射计划与任务记录管理工具**。

> **状态**：v1 已实现（`docs/spec/00-最小系统.md` 的 S1–S4），并已完成「写操作从 Admin 移到前台」（`10-前台内联编辑改造.md`）、「左侧导航 + 每类数据独立成页」（`11-界面导航重构.md`）、**「增删改改弹窗 + 右下角悬浮新增按钮」**（`12-弹窗增删改.md`、`13-新增入口悬浮按钮.md`）。存档主页支持发射任务管理及航天器登记。

---

## 这是什么

记录你在 KSP 里造过什么、打算发射什么、在轨有什么。它回答四个问题：

| 我想知道 | 系统提供 |
|---|---|
| 我造过哪些火箭和载荷？级是怎么配的？ | 部件库 + 火箭/载荷的**级结构**（级序、引擎、燃料罐） |
| 带上载荷后还有多少 Δv？能否垂直起飞？ | **逐级 Δv、总 Δv 与起飞推重比** |
| 我接下来该发射什么？ | **发射日程**（尚未执行的任务按计划时间排列） |
| 我在轨有哪些资产？轨道和周期是多少？ | **在轨航天器**（轨道六要素 + 周期） |
| 这一堆东西是为了哪个存档在忙？ | **玩家存档**（1 个存档统辖 n 个火箭/载荷/发射/发射场/航天器） |

---

## 存档列表与存档主页

[Spec 14](docs/spec/14-三阶段改造计划.md) 第一阶段（8/8）和第二阶段（5/5）已完成。旧存档升级后可运行 `python manage.py audit_flights`，只读核查火箭级序、发射日志及航天器来源。处理方法见[旧存档核查与修正](docs/spec/14-三阶段改造计划.md#旧存档核查与修正)。

在 `/saves/` 查看各存档的模式、开始日期、火箭和发射日志数量。下方汇总所有存档的在役航天器，按计划日期从晚到早列出五条近期任务。点击任务名可直接定位并高亮对应日志。

点击存档名称进入 `/saves/<pk>/`，也可用 `/saves/<存档名>/` 访问单段名称。数字优先匹配存档 ID。左侧先列待发计划，再列历史记录。最早有日期的待发计划标为「下次发射」，日期未定的排在待发计划末尾。右侧按在役、退役顺序列出航天器，分别显示在役状态与运行状态。窄屏上下排列，点顶部的「航天器」可跳过日志直接查看航天器。

- 任务名旁的卫星图标和数字表示关联航天器数量。悬停或用 Tab 聚焦任务名、来源链接可预览关联。点击、轻触或用 Enter / 空格选中任务名，可同时标出该任务登记的所有航天器。再次选择可取消高亮。
- 点击航天器的「来源任务」或日程中的任务名会定位到对应日志。同名任务按记录区分，来源为空或指向其他存档的航天器不参与关联。
- 点击「计划」安排发射。计划中可改期、执行发射或从「更多」中取消计划。已取消的计划可以恢复。
- 执行时填写实际日期和结果。成功后可登记航天器，失败后可复制配置重新计划，原记录保留。
- 点击「日志」可补录历史任务，点击「＋ 航天器」可独立登记。两列的每条记录都支持编辑和删除。从「更多」中删除发射日志会清空关联航天器的来源，航天器仍保留。

## 火箭设计

在存档的「火箭」列表点击型号名称，进入 [火箭详情页](docs/spec/14-三阶段改造计划.md#火箭详情页操作)。

1. 选择已有载荷或手填测试质量，选择起飞天体并点击「计算」。两项质量来源都留空即空载。上方集中显示起飞质量、可用推力、起飞推重比和总 Δv。修改参数后，先重新计算才能用新结果创建计划。
2. 「级序与 Δv」从底部第 1 级向上累加。悬停或用 Tab 聚焦可预览，点击示意图或表格级号、轻触或按 Enter / 空格可固定选择。下方显示该级部件、质量和 Δv。单级 Δv 下的横条显示该级占总量的比例，总量不可用时隐藏。
3. 用方向按钮移动火箭级，点击「更多」可编辑、复制或删除该级。批量调整和删除后从底部第 1 级连续编号。旧存档中若有第 0 级，请先核对后编辑或确认「重新编号」。
4. 「复制火箭」在同一存档内创建独立型号，共享部件库，首飞日期留空，不复制任务记录。
5. 「创建发射计划」带入计算时的火箭和载荷。手动测试质量需要先登记为载荷再选择，或明确改为空载重新计算。

推重比按所选天体表面重力和第 1 级全推力估算。有大气时采用海平面推力，无大气时采用真空推力。Δv 仍使用标准重力。缺失数据会标明原因。页面底部可展开查看计算说明、型号参数和备注。

## 日程与设备目录

- 在「发射日程」按年月查看所有存档的待发任务。同一天共用一个日期刻度，日期未定的计划单独排在末尾。点击任务名或存档标签可定位到对应日志，在存档主页执行、改期或取消。点击火箭名查看型号详情。
- 在「参考数据」对照引擎的海平面与真空参数，查看燃料罐干重、单罐满载燃料质量和科学设备参数。目录中的质量以吨显示，至少保留三位小数。天体页只读，示意图的虚线外圈表示有大气。
- 在存档内查看火箭构型与复用能力、载荷所需的最小整流罩直径及对接端口、发射场坐标与最大起飞质量。窄屏按对象分组，缺值显示「—」。

## 技术栈

| 项 | 选择 |
|---|---|
| 框架 | **Django 5.2**（前台页面负责增删改；Admin 保留作兜底，不放入口） |
| 数据库 | **SQLite**（单文件 `db.sqlite3`，可直接拷贝备份） |
| Python | **3.10**，conda 环境名 **`rocket`** |
| 其他依赖 | **无**（不用 numpy、不用 DRF、不用 JS 库） |
| 前端 | Django 模板 + 本地 Tabler UI 1.8.6、Tabler Icons 3.62.0、自绘 SVG + 原生 JS |
| 测试 | `manage.py test` |

---

## 仓库当前状态

**[Spec 16](docs/spec/16-工业航天控制中心视觉深化.md#ui-13-实施记录) 已完成 UI-8 至 UI-13（6/6）。** 主导航和二级导航用青色竖线标出当前位置。存档主页突出下一次发射，支持联动查看任务和航天器档案。火箭详情支持在级序示意图和性能表之间联动选级。发射日程采用纵向时间轴，设备目录按属性分组。开启系统的「减少动态效果」后，页面直接显示最终状态，保留焦点与选中标记。查看[整体验收与截图](docs/spec/16-工业航天控制中心视觉深化.md#ui-13-实施记录)。

**[Spec 15](docs/spec/15-UI设计与视觉重构.md) 已完成 UI-1 至 UI-7（7/7）。** 前台默认深色，右上角可切换主题。样式、图标和字体全部随项目提供，无需联网或前端构建。鼠标悬停或键盘聚焦可查看操作名称，触屏和窄屏显示行内操作文字。页面加载后按 Tab 再按 Enter 可跳过导航，Esc 关闭弹窗并返回触发控件。表单校验失败后保留输入并定位错误。详见[整体验收与深浅主题截图](docs/spec/15-UI设计与视觉重构.md#ui-7-实施记录)。

```
manage.py
config/                  settings（zh-hans / Asia-Shanghai / 根 templates / STATICFILES_DIRS）+ urls
core/                    Body 模型、constants.py（常量）、forms.py（表单基类 + program 注入）、
                         views.py（DialogCrudMixin + SaveScopedCrudView + CrudListView + 主页 + 存档列表）
parts/                   三种部件模型 + 表单 + /reference/<四类>/ 列表页（带弹窗）
fleet/                   火箭、级、载荷与性能模拟，design.py 负责重排与复制
spaceflight/             Site / Spacecraft 模型与表单（没有自己的 URL，页面在 ops 里）
ops/                     Save / FlightLog + 存档主页、三个独立列表和发射日程
services/orbital.py      周期 / 拱点 / 高度 / 逐级 Δv / 起飞推重比
core/templatetags/icons.py   业务名称、航天器与载荷类型到本地 SVG 的映射
core/templatetags/navigation.py   当前模块、二级入口、面包屑和页面标题
static/vendor/           Tabler 样式、通用图标、Inter 和 JetBrains Mono 字体及许可
static/icons/space/      手绘航天器分类与追踪站扩展图标
static/css/app.css       深浅色板、字体、页面与弹窗样式
static/css/saves.css     存档列表与存档主页的分栏、任务和航天器样式
static/css/rocket.css    火箭性能指标、模拟表单与逐级数据布局
static/css/catalog.css   参考数据、存档内列表和跨存档日程的响应式布局
static/js/theme.js       首屏主题选择与本地偏好
static/js/navigation.js  桌面侧栏折叠、窄屏抽屉和键盘焦点
static/js/actions.js     图标提示与「更多」菜单定位
static/js/performance.js 模拟参数改变时提示重新计算
static/js/modal.js       开关弹窗、点遮罩关闭、失败后自动重开、提示条到时滑出
templates/
  base.html              共用侧栏、顶部栏、二级导航、提示条和右下角悬浮「+」按钮
  includes/_dialog.html  通用弹窗骨架（所有增删改弹窗都用它）
  includes/_field.html   弹窗与性能模拟的表单字段、帮助和校验信息
  includes/_row_actions.html、_status.html   行内操作和状态标签
  includes/_catalog_{header,empty,dialogs}.html   列表范围与计数、空状态、增删改弹窗
  includes/_flight_summary.html   近期发射与存档日志共用的任务摘要
  core/home.html         空主页（占位）
  core/save_list.html    存档列表 /saves/（存档的增删改弹窗）
  ops/save_base.html     存档二级导航骨架
  ops/save_home.html     发射日志、航天器与任务操作弹窗
  ops/save_{rockets,payloads,sites}.html   三个独立列表与弹窗
  ops/schedule.html      发射日程（只读）
  fleet/rocket_detail.html   火箭详情 + 级的弹窗增删改
  fleet/_performance.html、_stage_table.html   性能模拟与逐级数据
  parts/reference_base.html  参考数据二级导航骨架
  parts/{engine,fueltank,instrument,body}_list.html          每类一页（天体只读）
fixtures/bodies.json     6 个天体的种子数据（规格 §5.1），已随仓库提供
docs/spec/00-最小系统.md           数据模型 / 计算 / 种子数据（权威）
docs/spec/10-前台内联编辑改造.md    前台可写（权威）
docs/spec/11-界面导航重构.md        初版导航结构与页面拆分
docs/spec/12-弹窗增删改.md          弹窗增删改 + 单端点 POST 协议（权威）
docs/spec/13-新增入口悬浮按钮.md    右下角悬浮「+」按钮（权威）
docs/spec/14-三阶段改造计划.md    三阶段任务清单、进度与验收标准
docs/spec/15-UI设计与视觉重构.md  Tabler UI 设计方案、图标与逐页验收计划
docs/spec/16-工业航天控制中心视觉深化.md  青色主题与工程视图的设计及实施记录
README.md  requirements.txt  .gitignore
```

## 怎么跑

```powershell
# 1. 环境
#    ★ 本机已就绪：conda 环境 rocket 已存在（F:\Anaconda\envs\rocket，Python 3.10.21 + Django 5.2.17），无需重建
#    换机器时才需要下面三行：
conda create -n rocket python=3.10 -y
conda activate rocket
pip install -r requirements.txt

# 2. 初始化或升级数据库（已有存档也需执行迁移）
python manage.py migrate
python manage.py audit_flights          # 只读检查旧存档

# 以下两行仅在首次初始化时按需执行
python manage.py loaddata fixtures/bodies.json
python manage.py createsuperuser        # 只在想用 /admin/ 兜底时才需要

# 3. 运行与自测
python manage.py test
python manage.py runserver 127.0.0.1:8000
```

- 应用界面 <http://127.0.0.1:8000/>（**增删改都在前台**，不需要登录）
- 管理后台 <http://127.0.0.1:8000/admin/>（保留作兜底，前台导航里没有入口）

> 第一次使用时，在 `/saves/` 新建存档，在参考数据中录入引擎与燃料罐。进入存档后先添加火箭和发射场，再回存档主页安排发射。

> ⚠️ **环境陷阱**：本机 PATH 上的 `python` 是 `D:\MinGW\bin\python.exe`（**无 Django**）。跑本项目**必须先 `conda activate rocket`**，或直接用 `F:\Anaconda\envs\rocket\python.exe manage.py ...`。另本机 `conda` 不在 PATH 中，可执行文件在 `F:\Anaconda\Scripts\conda.exe`。

---

## 页面一览

主导航提供存档、参考数据和发射日程三个入口。桌面端点击侧栏底部按钮可收起或展开，鼠标悬停或键盘聚焦可查看图标名称。浏览器会记住侧栏和主题偏好。宽度小于 992 px 时，点击左上角菜单打开导航抽屉，按 Esc、点击遮罩或关闭按钮即可返回。

顶部面包屑可逐级返回。进入存档后，二级导航提供存档主页、火箭、载荷和发射场。火箭详情页也保留这组入口，点击「火箭」回到该型号所属存档的火箭列表。

参考数据跨存档共用，天体只读。存档内的火箭、载荷和发射场只展示当前存档的数据。宽屏按列比较参数，窄屏按对象分组显示字段和单位。

增删改弹窗向当前页面提交表单。独立列表使用右下角的悬浮「+」新增记录。存档主页在两列顶部分别提供新增入口，用 `entity` 区分发射日志与航天器，用 `action` 区分操作。

| 页面 | 路径 | 作用 |
|---|---|---|
| 主页（暂空） | `/` | 点击主导航顶部的应用名或面包屑中的「主页」进入 |
| 存档列表 | `/saves/` | 全部存档 + 全局统计 + 近期发射；存档的增删改弹窗 |
| 存档主页 | `/saves/<pk>/` 或 `/saves/<存档名>/` | 发射日志和航天器增删改、发射任务操作 |
| 存档内列表 | `/saves/<pk>/{rockets,payloads,sites}/` | 火箭、载荷、发射场各一页 |
| 火箭详情 | `/rockets/<pk>/` | 载荷模拟、起飞推重比、级结构编辑、复制火箭、创建发射计划 |
| 参考数据 | `/reference/{engines,fueltanks,instruments,bodies}/` | 三类部件弹窗增删改；天体只读（无悬浮按钮） |
| 旧参考数据入口 | `/reference/` | 302 → `/reference/engines/`（只为旧书签不 404） |
| 发射日程 | `/schedule/` | 跨存档只列待发任务，日期未定排最后。任务名与存档标签定位到对应日志，火箭名进入型号详情 |

---

## 文档

- [`docs/spec/00-最小系统.md`](docs/spec/00-最小系统.md) —— **数据模型 / 计算 / 种子数据**的权威源（11 张表 / 5 个 app / 8 个计算函数）。
- [`docs/spec/10-前台内联编辑改造.md`](docs/spec/10-前台内联编辑改造.md) —— **前台可写**的权威源（`00` 里「前台只读、写操作全在 Admin」的说法已作废）。
- [`docs/spec/11-界面导航重构.md`](docs/spec/11-界面导航重构.md) —— 导航设计基线。发射日志与航天器的入口以规格 14 为准。
- [`docs/spec/12-弹窗增删改.md`](docs/spec/12-弹窗增删改.md) —— **弹窗增删改与单端点 POST 协议**的权威源（删掉 31 条 CRUD 路由，引入弹窗脚本）。
- [`docs/spec/13-新增入口悬浮按钮.md`](docs/spec/13-新增入口悬浮按钮.md) —— **右下角悬浮「+」按钮**的权威源（哪个页面有、哪个没有、文案同步）。
- [三阶段改造计划](docs/spec/14-三阶段改造计划.md) —— 任务清单、进度与验收标准。
- [UI 设计与视觉重构](docs/spec/15-UI设计与视觉重构.md) —— 深色航天控制中心方案与 [KSP 图标参考截图说明](docs/assets/ksp/screenshots/README.md)。
- [工业航天控制中心视觉深化](docs/spec/16-工业航天控制中心视觉深化.md) —— 已完成青色主题、导航与通用组件、火箭级序示意图、存档内关联高亮、日程时间轴与设备目录。动效、可访问性与整体回归已验收。

`docs/archive/` 是设计过程存档（早期更庞大、已作废的设计），只在想知道「为什么这样定」时翻。

**边界**：无 AJAX（模拟使用 GET，写入使用 POST，服务端校验）、无多态外键、无 1:1 继承、无嵌套 FormSet、无 JS 库、无新 Python 依赖（只要 Django）。

---

## 关于原型

本项目是 **`OrionAstesia/rockets-manage`**（Flask + MySQL 的火箭发射管理系统原型）的**重构继任者**。

- **原型仓库已归档，保持不动**，作为历史参考。它包含旧 Flask 代码（`manage.py` / `mysql_util.py` / `forms.py` / `arock.sql` / `templates/` 等）。
- **本仓库不包含旧代码**，是从文档重建的新实现（Django 5.2 + SQLite）。
- 设计决策的由来（为什么换技术栈、为什么废弃旧字段、为什么取消「族」表）见 `docs/archive/`。

---

## 六个最容易出错的地方

1. **`stage_order` 方向**：`1` = 最先点火的最下面一级（起飞级）；页面**降序**渲染（最上级在顶部），Δv **升序**累加（第 1 级的 `m₀` 要含上方所有级 + 载荷）。质量闭合要用 `vehicle_delta_v(...)[0]`（起飞级），不是 `[-1]`。
2. **`sma` 不是高度**：高度 = `sma − Body.radius`（Kerbin 600 km）。混淆会产生 600 km 量级误差。
3. **Δv 用 `G0 = 9.80665` 常数，不用所在天体的重力**：用当地重力在 Kerbin 上只差 0.03%（测不出来），在 Mun 上差 83%。防护办法是 `stage_delta_v()` 的签名里不出现任何重力参数。
4. **存档外键叫 `program`，不能叫 `save`**：`save` 与 Django 的 `Model.save()` 同名，会遮蔽方法，让 `objects.create()` / Admin 保存直接抛 `TypeError: 'Save' object is not callable`（`manage.py check` 和 `makemigrations` 都查不出来）。
5. **删存档要先清航天器与发射日志**：`FlightLog` 以 `PROTECT` 引用火箭/载荷/发射场，直接删存档会被 Django 拒绝。顺序写在 `ops.Save.delete()`，前台删除页另有 `get_deleted_objects()` 配套（Admin 侧同理）。
6. **`program` 必须从 URL/实例取，不能做成隐藏字段**：否则改一下 URL 就能把火箭写进别人的存档。表单里干脆不出现该字段（`core.forms.ProgramScopedFormMixin`）。

完整说明见 [`docs/spec/00-最小系统.md`](docs/spec/00-最小系统.md) §4.6 / §4.11 / §7 与 [`docs/spec/10-前台内联编辑改造.md`](docs/spec/10-前台内联编辑改造.md) §5。**注意：v1 里没有多态外键**（级直接挂火箭，火箭/载荷等用普通外键归属存档），所以「不用 `GenericForeignKey`」不再是本项目的注意事项。

---

## 遗留待裁决

无。**数据迁移路线已定为 A**：本仓库是全新实现，原型数据不迁移（规格 §11 明确「数据迁移脚本」不做）。

---

## 协议

仅供学习与个人使用。
