# KSP PNG 补充选型

本次清单含 985 个 PNG、66 个目录。其中 573 张位于缩略图目录，118 张已在 [SimpleIcons](../simple-icons/README.md) 中筛选，其余 294 张包含原版图标、模组素材、贴图、旗帜和截图。只对照清单中的 PNG，不涵盖其他格式或游戏资源包。

本机打开同目录的 `index.html` 查看精选素材，打开 `catalog.html` 按路径、名称和尺寸筛选全部文件。精选原图放在 `sources/` 并保留原始目录结构。完整目录索引链接本机游戏文件，移动安装目录后链接会失效。Git 只跟踪本文和忽略规则。

## 追踪站图标

首选参考是 `Screenshots/screenshot6.png`。原图 1920 × 1080，顶部类型栏从最左侧的碎片按钮算第 1 个。以下编号只对应这张截图，定位时不要把右下角绿色数量、选中底色和按钮边框画入图标。

| 按钮 | 图形特征 | 网页用途 |
|---|---|---|
| 2 | 斜向双翼 | 探测器 PROBE |
| 3 | 轮组、横梁与桅杆 | 探测车 ROVER |
| 4 | 宽舱体、两侧支腿 | 着陆器 LANDER |
| 5 | 锥形返回舱 | 载人飞船 CREWED、载人舱 CREW_CAPSULE |
| 6 | 斜置中心舱和两组长太阳翼 | 空间站 STATION |
| 9 | 天线与弧形信号 | 通信中继 RELAY_SAT |

探测器与空间站均有斜向翼板。小尺寸优先保留空间站的成对长翼，探测器采用细长单翼轮廓。左侧追踪列表另有放大的探测器和中继图案，可辅助核对。

## 推荐路径

以下以游戏根目录为起点。原版和模组应分别记录来源。

| 目录 | 建议查看 | 用途与限制 |
|---|---|---|
| `GameData/Squad/Alarms/Icons/` | `ap.png`、`pe.png`、`maneuver.png`、`soi.png`、`xfer.png`、`raw.png` | 远拱点、近拱点、机动节点、引力作用范围切换、转移、提醒。它们表达事件，不能等同于环绕、着陆等运行状态。 |
| `GameData/Squad/Props/IVANavBallNoBase/` | `ManeuverNode_vectors.png`、`navBall_vectors_IVA.png`、`navBall_DV_IVA.png` | 导航球标记，多图组合的贴图需按符号分别辨认。 |
| `GameData/Squad/Contracts/Icons/` | `ksc.png` | 航天中心旗帜。 |
| `GameData/Squad/Strategies/Icons/` | `FundraisingCampaign.png`、`UnpaidResearchProgram.png` | 资金与科研入口备选。 |
| `GameData/MechJeb2/Icons/` | `Exec_Node.png`、`Landing_Guidance.png`、`Delta-V_Stats.png` | 模组的机动、着陆和 Δv 标识。部分文件只是文字位图，例如 `Rover_Autopilot.png`，不适合做类型图标。 |
| `GameData/KSCSwitcher/` | `ToolbarButton.png` | 模组发射塔轮廓，适合与 SimpleIcons 的发射场方案对比。 |
| `GameData/Waterfall/UI/` | `icon_general.png` | 模组状态图集，包含热量、压力、电力等图形。 |
| `Ships/@thumbs/SPH/`、`Ships/@thumbs/VAB/` | `Prospector Rover.png`、`Space Station Core.png` | 三维载具缩略图，可参考结构，不适合直接缩为 16 px 分类图标。 |

## 仍缺的素材

没有找到明确对应液体燃料或液体燃料与氧化剂组合的独立 PNG。保留罐体图形与 `LF + Ox` 短标签。运行状态 `Situation` 继续采用文字与通用图标，避免与航天器类型、轨道事件混淆。
