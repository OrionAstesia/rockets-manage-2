# KSP SimpleIcons 选型清单

从游戏安装目录 `GameData/Squad/PartList/SimpleIcons/` 的 118 张 PNG 中筛选。按轮廓和网页用途配对，名称表示建议用途。首选 14 张，另有 8 张备选。原文件名保留大小写。

本机打开同目录的 `index.html` 即可查看深色背景下的 16、20、24 px 对比。原图在 `png/`，与预览页及预览截图一起由 Git 忽略。换机器时可按下表从对应游戏目录取回。当前只做选型，未接入网页。

## 导航与部件

| 用途 | 原文件名 | 说明 |
|---|---|---|
| 火箭 | `R&D_node_icon_advrocketry.png` | 火箭列表与型号链接 |
| 发射场 | `R&D_node_icon_heavierrocketry.png` | 发射塔与箭体 |
| 载荷 · 货运舱 | `inventory_part.png` | 载荷入口 / CARGO |
| 引擎 | `R&D_node_icon_highaltitudepropulsion.png` | 喷流轮廓，适合部件库 |
| 燃料罐 | `RDicon_largeVolumeContainment.png` | 罐体轮廓，适合部件库 |
| 科学仪器 | `R&D_node_icon_advsciencetech.png` | 烧瓶，适合通用分类 |

## 航天器与载荷

| 用途 | 原文件名 | 说明 |
|---|---|---|
| 载人飞船 · 载人舱 | `RDicon_commandmodules.png` | CREWED / CREW_CAPSULE |
| 探测器 | `R&D_node_icon_unmannedtech.png` | 航天器和载荷共用 PROBE |
| 着陆器 | `R&D_node_icon_landing.png` | 航天器和载荷共用 LANDER |
| 卫星 | `R&D_node_icon_largeprobes.png` | SATELLITE · 双翼卫星 |
| 中继卫星 | `deployable_comms_part.png` | RELAY_SAT · 天线与信号 |

## 燃料类型

| 用途 | 原文件名 | 说明 |
|---|---|---|
| 单元推进剂 | `fuels_monopropellant.png` | MONO · 建议保留短标签 |
| 固体燃料 | `fuels_solidfuel.png` | SOLID · 燃料类型 |
| 氙气 | `fuels_xenongas.png` | XENON · Xe 元素符号 |

## 备选与局部用途

| 用途 | 原文件名 | 说明 |
|---|---|---|
| 执行发射 | `R&D_node_icon_basicrocketry.png` | 竖直升空，配合操作文字 |
| 乘员 | `R&D_node_icon_evatech.png` | 乘员数或载人条件 |
| 直径 | `cs_main.png` | 箭体与部件直径，保留 m |
| 推力 | `RDicon_propulsion-precision.png` | 性能指标，保留 kN |
| 氧化剂 | `fuels_oxidizer.png` | 仅代表氧化剂，不单独代表 LF_OX |
| 望远镜 | `RDicon_telescope.png` | 具体设备或天文仪器 |
| 通信天线 | `deployable_antenna.png` | 中继卫星的小尺寸备选 |
| 货箱 | `cargo_part.png` | 单件货物，货运舱备选 |

## 补充选型

- **空间站、探测车**　已在追踪站截图中找到对应图形，见 [PNG 补充选型](../png-review/README.md)。
- **液体燃料和氧化剂组合**　只有单独的氧化剂图标，建议用罐体加 `LF + Ox` 短标签。
- **天体、通用操作与状态**　沿用 [Spec 15](../../../spec/15-UI设计与视觉重构.md) 的 Tabler 方案。级序由数字动态渲染，避免限制在游戏目录提供的 1 至 9。
