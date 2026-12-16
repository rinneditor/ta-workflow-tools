# TA工具箱 · TA Workflow Tools

面向 Blender 游戏角色和舞蹈动画的中文工具箱。支持动作搜索、Rib 动作自动配对、批量合并、NLA 合并、动作裁剪与倒放、骨骼弹簧模拟、材质和贴图管理。

**[下载最新版本](https://github.com/rinneditor/ta-workflow-tools/releases/latest)** · [详细使用说明](ta_workflow_tools/README.md)

## 安装

1. 在 Releases 的 Assets 中下载 `ta_workflow_tools-版本号.zip`。GitHub 自动生成的 Source code 压缩包包含整个仓库，不能直接安装。
2. 在 Blender 的编辑 → 偏好设置 → 插件中选择“从磁盘安装”，选取插件 ZIP 并启用 TA工具箱。
3. 选中骨架，在 3D 视图按 N 打开 TA工具箱。

## 兼容性

已在 Blender 5.2.1 LTS（Windows）独立后台场景中验证。其他版本未实测。插件元数据声明的最低版本 3.6 仅代表加载门槛。

## 快速开始

1. 在“物理”区选择物理骨骼，核对头发、衣摆等识别范围。
2. 在“动作管理器”检查配对，例如 Walk 和 Rib_Walk。
3. 点击“批量修复合并”，切换至“已合并”查看 Walk_Merged。需要条带混合或时间偏移时，使用 NLA 合并。

动作管理器支持单槽位、单层动作。批量合并要求帧范围一致。循环修复会处理根骨骼位移，适合原地动画。

## 来源

基于 ZCode 的 dance_workflow_tools 1.1.0 修改。测试脚本位于 [tests](ta_workflow_tools/tests)，请在独立工厂场景中运行。
