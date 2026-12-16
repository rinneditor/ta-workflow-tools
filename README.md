<div align="center">

# TA 工具箱 · TA Workflow Tools

**用于《鸣潮》（Wuthering Waves）角色动画的 Blender 中文插件**

将角色动作与头发、衣摆、飘带的配套动画合并为一个可播放的动作。

[![Release](https://img.shields.io/github/v/release/rinneditor/ta-workflow-tools?label=Release&color=287f83&style=flat-square)](https://github.com/rinneditor/ta-workflow-tools/releases/latest)
![Blender 5.2.1 LTS](https://img.shields.io/badge/Blender-5.2.1%20LTS-e87d0d?style=flat-square&logo=blender&logoColor=white)
![中文界面](https://img.shields.io/badge/UI-简体中文-536789?style=flat-square)

**[下载最新版](https://github.com/rinneditor/ta-workflow-tools/releases/latest)**　·　[使用手册](ta_workflow_tools/README.md)　·　[反馈问题](https://github.com/rinneditor/ta-workflow-tools/issues)

</div>

---

## 《鸣潮》角色动作合并

角色已经导入 Blender，单独播放待机动作时，头发和衣摆却没有跟着动？如果还有一份以 `Rib_` 开头的配套动作，可以用 **批量修复合并** 把两份动画组合起来。

| 角色动作 | 配套物理动作 | 生成的新动作 |
| :--- | :--- | :--- |
| `Stand3` | `Rib_Stand3` | **`Stand3_Merged`** |
| `Walk` | `Rib_Walk` | **`Walk_Merged`** |

插件保留基础动作中的角色通道，从配套动作中读取物理骨骼的变换。两份源动作都会保留，方便对照播放。

> [!NOTE]
> 这是非官方社区工具，处理已导入 Blender 的骨架、动作和贴图。物理骨骼按名称识别，插件不会从游戏中提取资源或读取原始物理配置。

## 安装

1. 打开 [Releases](https://github.com/rinneditor/ta-workflow-tools/releases/latest)，在 **Assets** 中下载 `ta_workflow_tools-版本号.zip`。请保留 ZIP 格式，跳过 GitHub 自动生成的 `Source code`。
2. 在 Blender 中打开 **编辑 → 偏好设置 → 插件 → 右上角菜单 → 从磁盘安装**，选择下载的 ZIP 并启用 **TA工具箱**。
3. 选中角色骨架，将鼠标移到 3D 视图，按 <kbd>N</kbd> 打开侧边栏，选择 **TA工具箱**。

## 第一次合并

1. **检查物理骨骼** — 在「物理」中点击「选择物理骨骼」，核对选中的头发、飘带和裙摆。插件可识别 `Bone_Hair`、`Bone_Piao`、`Bone_Skirt` 等命名，漏选时可补充过滤词。
2. **检查配对** — 在「动作管理器」中搜索 `Stand3`，选择「全部」分类，点击「检查配对」，确认找到了 `Rib_Stand3`。
3. **合并并预览** — 点击「批量修复合并」，切换至「已合并」，选择 `Stand3_Merged` 并播放。

> [!TIP]
> 批量合并适合帧范围一致的成对动作。如果两段动画需要错开时间、缩放或混合，请在 NLA 编辑器中选中两个动作条带，再点击「合并角色与物理动画」。

## 功能速查

| 面板 | 可以做什么 |
| :--- | :--- |
| **动作管理器** | 搜索和分类浏览动作，切换时自动调整播放范围，批量配对与合并 |
| **动作编辑** | 在副本上裁剪、倒放、修复循环，按误差精简线性关键帧 |
| **动画** | 分离角色与物理通道，合并 NLA 条带，烘焙骨骼动画，调整速度 |
| **物理** | 识别物理骨骼，为连续骨骼链添加弹簧摆动并烘焙到新动作 |
| **骨骼与网格** | 按名称选择骨骼，批量移动关键帧，复位姿态，清除形态键动画 |
| **材质与渲染** | 匹配 `*_D` 基础色与 `*_N` 法线贴图，收集贴图，输出 PNG 或 MP4 |

<details>
<summary><strong>常见问题与使用限制</strong></summary>

### 为什么动作列表里找不到某个动作？

动作管理器只列出与当前骨架有同名变换通道的单槽位、单层动作。先确认活动对象是目标骨架，再清空搜索词并切换到「全部」。

### 为什么检查配对成功，合并时却被跳过？

检查配对只核对名称。合并时还会检查帧范围、骨骼名称和可用通道。完整的跳过原因可以在 Blender 系统控制台查看。

### 循环修复适合走路动画吗？

它会将末尾姿态逐渐混合到首帧，包括根骨骼位移。建议用于原地循环。需要保留角色向前移动时，请先检查根骨骼轨迹。

### 支持哪些 Blender 版本？

已在 **Windows · Blender 5.2.1 LTS** 独立后台场景中验证。其他版本尚未实测。插件声明的最低加载版本为 3.6。

</details>

## 项目来源

基于 **ZCode** 的 `dance_workflow_tools 1.1.0` 修改。更多操作细节见[使用手册](ta_workflow_tools/README.md)，[测试脚本](ta_workflow_tools/tests)请在独立工厂场景中运行。
