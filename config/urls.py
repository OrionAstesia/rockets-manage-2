"""URL 汇总（文档 11 §2 / 12 §2）。

前台只剩这些「读」入口；增删改没有独立路由，全部是各列表页上的弹窗（POST 回同一条 URL）：

| URL | 说明 |
|---|---|
| `/` | 主页（暂空） |
| `/saves/` | 存档列表 + 存档弹窗增删改 |
| `/saves/<pk>/` 或 `/saves/<name>/` | 存档主页、任务操作及发射日志与航天器的增删改 |
| `/saves/<pk>/{rockets,payloads,sites}/` | 火箭、载荷、发射场，各带弹窗增删改 |
| `/rockets/<pk>/` | 火箭详情 + 级的弹窗增删改 |
| `/reference/{engines,fueltanks,instruments,bodies}/` | 参考数据（天体只读） |
| `/schedule/` | 发射日程 |

`spaceflight` 的发射场与航天器页面入口均由 `ops` 管理。
`/admin/` 保留可用，只是前台不放入口。
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("", include("ops.urls")),
    path("", include("fleet.urls")),
    path("", include("parts.urls")),
]
