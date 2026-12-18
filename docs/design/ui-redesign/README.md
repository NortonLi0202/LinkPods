# LinkPods Halo UI 改版文档与原型

- **设计规格**：[spec.md](spec.md)（信息架构、响应式布局、页面与组件规格、用户化文案与开发者入口边界）
- **设计令牌**：[tokens.json](tokens.json)（浅色/深色色板、字阶、间距、圆角、组件尺寸、断点、缓动与时长）
- **交互原型**：[prototype.html](prototype.html)（浏览器直接打开，支持切换手机/平板、浅/深色、10 种场景、型号与减弱动效）
- **参考截图**：`screens/`（16 张手机/平板高保真渲染图）

## 对应 Android 实现文件

| 模块 | 源码位置 |
| --- | --- |
| Halo 令牌与动效曲线 | `apps/android/src/local/airpods/handoffprobe/UiTheme.java` |
| 原生 24dp 线框图标与通用耳机图 | `apps/android/src/local/airpods/handoffprobe/HaloIcons.java` |
| Aura 光晕、电量环、声路桥接、磁贴、提示胶囊 | `apps/android/src/local/airpods/handoffprobe/HaloViews.java` |
| 椭圆开关、降噪胶囊滑块、音量条 | `apps/android/src/local/airpods/handoffprobe/PodControls.java` |
| 四屏界面与底部弹层（含唯一开发者入口） | `apps/android/src/local/airpods/handoffprobe/LinkPodsUi.java` |
| 主页面桥接与设备选择 | `apps/android/src/local/airpods/handoffprobe/MainActivity.java` |
| 桌面小组件 Halo 配色与圆角 | `apps/android/res/values/colors.xml`、`res/values-night/colors.xml`、`res/drawable/widget_*.xml` |
