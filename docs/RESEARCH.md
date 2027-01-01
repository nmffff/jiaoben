# 阶段 0 调研

2026-12-31（云实例 UTC）。通过 GitHub API 核查仓库说明、license.spdx_id 和相关文件树。以下为架构参考，未移植代码、权重或游戏资源。

|来源|许可|可借鉴与限制|
|---|---|---|
|[MaaFramework](https://github.com/MaaXYZ/MaaFramework)|LGPL-3.0|黑盒图像任务，控制器抽象有用，原生集成成本高|
|[MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights)|AGPL-3.0|任务流水线，游戏不同|
|[BetterGI](https://github.com/babalae/better-genshin-impact)|GPL-3.0|自动拾取等交互设计，不沿用原神动作|
|[March7thAssistant](https://github.com/moesnow/March7thAssistant)、[ALAS](https://github.com/LmeSzinc/AzurLaneAutoScript)|GPL-3.0|日常任务编排，不能直接证明能学习攻略|
|[StarRailOneDragon](https://github.com/OneDragon-Anything/StarRailOneDragon)|GPL-3.0|cal_pos_utils、YOLO/ONNX 模块。屏幕分类不代表能检测宝箱|
|[StarRailCopilot](https://github.com/LmeSzinc/StarRailCopilot/blob/master/tasks/map/minimap/minimap.py)|GPL-3.0|核读多尺度 matchTemplate 及箭头方向匹配。分楼层地图与交互模板提示需区分楼层、朝向、靠近与实际开启。重复纹理会误定位|
|[VPT](https://github.com/openai/Video-Pre-Training)|MIT（代码）|视频学习先例，跨游戏域及计算成本限制直接复用|
|[LightGlue](https://github.com/cvg/LightGlue)|Apache-2.0（代码）|稀疏匹配候选，另核权重授权，弱纹理需回退|
|[OpenCV](https://github.com/opencv/opencv)|Apache-2.0|CPU 解码、场景差异和几何匹配，需另查编解码器分发条件|

GitHub 搜索 starrail chest detect 返回 0，不能推断模型不存在。尚未核实可复用的宝箱权重、地图坐标或路线许可。目标流程假设为地图选锚点、按层移动、接近触发提示、交互后核验，战斗及加载中暂停。待实测。先用 Python 3.12、NumPy、OpenCV、四邻域 A*（单位代价，曼哈顿启发）、有限状态决策和 PySide6 Essentials（分发前复核 LGPLv3 等条款）。用合成网格隔离视觉误差与控制误差。后续比较 ORB+RANSAC 与模板多尺度检索，再考虑 OCR 和本地 ONNX。

[官方站](https://hsr.hoyoverse.com/en-us/)、[服务条款](https://www.hoyoverse.com/en-us/company/terms)、[论文](https://arxiv.org/abs/2206.11795)、[OpenCV 教程](https://docs.opencv.org/4.x/dc/dc3/tutorial_py_matcher.html) 代理返回 403。未核实目标区服最新第三方软件限制，有封号风险。无明确许可不接入客户端。素材详见 DATA_SOURCES.md。

## 0.2 时间戳实验
[OpenCV 视频属性](https://docs.opencv.org/4.x/d4/d15/group__videoio__flags__base.html) 中的帧率不足以表达变帧率。用本机 FFmpeg 从 10 fps 测试源选择第 0、1、5、9 帧并以 vfr 输出 MPEG-4，平均为 4 fps，OpenCV FFmpeg 后端逐帧读取 POS_MSEC 得到 0、100、500、900。因而按时间戳而非帧号跳转。依赖清单和许可边界见 THIRD_PARTY.md。
