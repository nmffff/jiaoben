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

## 0.3 离线开发版
Debian 13.7 x86_64、Python 3.12.14、PyAV 16.1.0。43c2282 执行 QT_QPA_PLATFORM=offscreen python -m pytest -q --junitxml=/tmp/gva03.xml，57 通过，0 失败或跳过，4.13 秒。ruff check 与 pip check 通过。python main.py --gui-smoke --out "/tmp/进程 示例" 成功。压力配置仍为 65 条动作、3 个反馈收集。GUI 测试在 1、1.25、1.5、2 倍 QT_SCALE_FACTOR 离屏运行，不能替代混合 DPI 物理屏幕。

- b40e0a4 增加索引与预算，[双平台通过](https://github.com/nmffff/jiaoben/actions/runs/52950936579)。01d3e32 增加中文示例、下载清理、性能脚本。6c36633 窗口适配 [双平台通过](https://github.com/nmffff/jiaoben/actions/runs/52951217171)。72e0e4c 处理截断 MKV，ff6b9f4 增加几何指标，43c2282 隔离分析进程。最终 Windows EXE 结果以该提交之后的 PR 检查为准。
- python -m scripts.bench_seek 生成 320×180 MPEG-4 MP4，6000 帧、2476597 字节，100 毫秒间隔，每 100 帧增加 250 毫秒停顿。请求 598.17 秒，顺序与索引均返回 598.2 秒，像素完全相同。各 5 次本机中位数 675.256 与 2.021 毫秒，分别解码 5838、18 帧。顺序对照会将每帧转成 BGR，使用同一版 PyAV，未对比旧 OpenCV。resource.getrusage(RUSAGE_SELF).ru_maxrss 在生成和测试同一进程内峰值 62000 KiB，不代表 4K 或 GUI 占用。
- 实际编码 MP4、AVI 和 MKV 均来自本地合成。无帧数单轨 MKV 取前半字节后能解出部分帧，时长预警阻止路线导出。重复、缺失和倒退时间戳由时钟单元用例注入。网络响应使用内存替身，未访问真实下载源。
- 5 种输出尺寸各 2 组仿射参数，包含局部遮挡。归一化画面平移各轴误差不超过 0.6 像素，角度误差不超过 0.3 度，比例误差不超过 0.01。只验证合成纹理，未验证真实录屏、Windows 11 实际桌面、游戏或输入设备。

## 0.4 离线开发版
Debian 13.7 x86_64，Python 3.12.14，QT_QPA_PLATFORM=offscreen python -m pytest -q 共 75 项通过。1105116 视频与资源基准，2236e92 原生窗口回归，521f519 依赖清单 [中间双平台 CI](https://github.com/nmffff/jiaoben/actions/runs/52952489118)，fafa170 数据和纹理，31eccbc 修复取消时的管道关闭顺序。最终检查以 PR 最新 HEAD 为准。

- 双视频轨 MKV 第一轨 8 秒、第二轨 12 秒，正常时按第一轨判定，截半后可疑。直播模式无时长判未知，跳到 6.31 秒顺序返回 6.4 秒。早期倒退包由测试注入。模拟阻塞 30 秒的播放进程在取消后 3 秒测试期限内退出。
- python -m scripts.bench_seek 同时运行 4K 压测时，5 次中位数顺序 1249.463 ms、前缀检查加索引 46.082 ms，像素一致。与上版负载不同。
- ffmpeg -f lavfi -i testsrc2=size=3840x2160:rate=30:duration=4 -c:v mpeg4 -q:v 5 -threads 2 -g 15 clip.mp4，随后 python -m scripts.bench_4k clip.mp4。4 秒片段循环 90 次，10800 帧用时 231.29 秒，每 1800 帧进程峰值 RSS 依次为 221724、221732、221732、221784、221784、221784 KiB。随后分析单段 120 帧，图片 7355703 字节，目录共 7357315 字节，进程峰值 260284 KiB。未测数小时单文件或全程 4K 分析。
- python -m scripts.evaluate_scene 在种子 470 的 40 张独立合成图上，整图单独匹配接受 20 张，分块投票后接受 40 张，最大位置误差 0 像素，最低接受分数 0.7672。固定图标 20 个正例、20 个负例，TP 20、FP 0、FN 0。另用种子 818 回归 12 张，重复纹理拒识。仅测同尺度平移，分数未校准，不能代表游戏识别率。
- Qt 子进程以 125%、175% 强制缩放和中文路径执行，Windows runner 选择原生后端。跨屏只验证模拟工作区坐标。GUI 冒烟含示例定位、关闭、分析和压力模拟。未接入真实游戏、授权录屏、物理多屏或操作设备。
