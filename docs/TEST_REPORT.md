# 0.1 离线测试记录
Debian 13 x86_64，Python 3.12.14。执行 QT_QPA_PLATFORM=offscreen python -m pytest -q --junitxml=runs/junit.xml，23 通过，0 失败，0 跳过。

|测试文件|数量|证据范围|
|---|---:|---|
|test_core|15|最短路、非法输入、五种合成缩放、遮挡、失帧、多标记、偏移、跳过、超时、卡住、碰撞|
|test_capture|2|纯函数坐标与冻结判定|
|test_video|3|合成 MJPEG 回放、导出再执行、切镜、无效输入|
|test_motion|2|随机纹理位移和周期纹理拒识|
|test_gui|1|Qt 离屏暂停、恢复、Esc、再启动和收集|

python main.py --simulate --out runs/smoke 在示例地图用 26 条记录处理 3 个目标，均出现开启反馈。PyInstaller 6.16.0 Linux 目录包运行同一命令，cmp 确认报告相同。Ruff 检查通过。结果不代表任何真实游戏准确率。

未测真实录屏、游戏、真实下载、Windows 捕获、GPU、Windows 11 安装与实际显示效果。远端工作流结果另见 GitHub Actions。当前仅覆盖单一合成视觉协议。

## 远端首轮
[运行 52947933358](https://github.com/nmffff/jiaoben/actions/runs/52947933358) 的 Windows 托管 runner 通过 pytest、源码模拟、EXE 构建和启动后报告断言。Ubuntu pytest 退出 2，代理拒绝日志下载，无法断定原因。后续工作流显式安装 Qt 图形动态库。Windows 托管 runner 不等于 Windows 11 游戏实机。

## 0.2 回归
复核 [0.1 最终双平台成功](https://github.com/nmffff/jiaoben/actions/runs/52948156666)。0.2 [中间构建](https://github.com/nmffff/jiaoben/actions/runs/52949079093) 通过 Ubuntu 与 Windows，Windows 以 windows Qt 后端启动 EXE，压力场景结束并保存预览。最终提交另见 PR #1 检查。

本地 python -m pytest -q --junitxml=runs/junit.xml 得到 32 通过，0 失败或跳过。相比基线新增 4 项时钟与故障调度、3 项视频时间戳/截断/批处理和 2 项 Qt 回放与示例往返。独立 FFmpeg 变帧率文件从 0.2 秒开始返回 0.5、0.9 秒。压力配置生成 65 条记录，模拟收集 3 个目标。QT_QPA_PLATFORM=offscreen python main.py --gui-smoke --out runs/gui-v2 通过，包含示例视频编码、分析和 Qt 模拟。未测真实录屏、Windows 11 交互桌面、真实游戏或输入设备。
