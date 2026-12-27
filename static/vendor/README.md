# 前台离线资源

以下文件随 Django 静态资源提供。运行项目无需 npm、前端构建或外部网络。

| 发布包 | 取用的文件 | 许可 |
|---|---|---|
| [@tabler/core 1.8.6](https://www.npmjs.com/package/@tabler/core/v/1.8.6) | `dist/css/tabler.min.css`，仅移除末尾的源映射引用 | [MIT](tabler-core/LICENSE)，取自 [CSS 注明的上游许可](https://github.com/tabler/tabler/blob/master/LICENSE) |
| [@tabler/icons 3.62.0](https://www.npmjs.com/package/@tabler/icons/v/3.62.0) | `icons/outline/` 中的 45 个 SVG，保留原文件名 | [MIT](tabler-icons/LICENSE) |
| [@fontsource-variable/inter 6.0.0](https://www.npmjs.com/package/@fontsource-variable/inter/v/6.0.0) | `files/inter-latin-wght-normal.woff2` | [OFL 1.1](inter/LICENSE) |
| [@fontsource-variable/jetbrains-mono 6.0.0](https://www.npmjs.com/package/@fontsource-variable/jetbrains-mono/v/6.0.0) | `files/jetbrains-mono-latin-wght-normal.woff2` | [OFL 1.1](jetbrains-mono/LICENSE) |

升级时从对应版本的 npm 发布包中提取上述文件，保留各自的许可，重新验证深浅主题和断网加载。项目样式放在 [app.css](../css/app.css)，弹窗与主题使用项目原生脚本，无需 Tabler JS。

[航天器图标](../icons/space/) 是参照本机追踪站截图手绘的项目素材，未套用第三方图标库的许可。7 枚航天器图标和通用图标的实际用途见 [模板映射](../../core/templatetags/icons.py)。其余 7 枚仅用于[设计预览](../../docs/assets/ksp/craft-icons/index.html)。发布前按 [Spec 15](../../docs/spec/15-UI设计与视觉重构.md) 核对素材可用范围。
