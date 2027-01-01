# 安装与构建
普通用户使用 Windows 11 x64 工作流产物，保留 _internal 文件夹，勿单独复制 EXE。无需系统 Python。尚未签名或实机验证，遵守本机安全策略。工作流不创建公开 Release。

开发者可在 Windows PowerShell 进入仓库执行

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller==6.16.0
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m PyInstaller --noconfirm --windowed --name GameVisionAgent --add-data routes:routes --add-data config:config main.py
.venv\Scripts\python scripts/notices.py dist/GameVisionAgent
```

输出为 dist/GameVisionAgent。Linux 使用 python3 -m venv .venv 和 source .venv/bin/activate，随后执行 README 步骤。云端已配 /workspace/gva-env。无显示器时只运行模拟和测试。CI 见 .github/workflows/offline.yml。固定主要依赖版本，未锁传递依赖，不保证二进制逐字节相同。

## 只读状态与文件限制

仅在获许可且无敏感信息的 Windows 测试桌面，执行 `GameVisionAgent.exe --guard-simulation "测试窗口完整标题" --capture-pid 1234 --allow-read-only-capture --cancel-file stop.flag --out runs/guard`。将 1234 换为授权测试进程 ID，采样前后核对 PID 和首次绑定的窗口句柄。启动前须保证目标窗口处于前台。创建 stop.flag 或终端 Ctrl+C 取消。只将窗口状态交给内置模拟，报告图像来自模拟。仍须防范句柄和 PID 复用，同名窗口、遮挡和最小化均须防范。失焦或采样失败会停止。普通 --simulate 不采样。

Linux x86-64 可在 --predict 命令加 --restrict-files，要求 Landlock ABI 3+。仅限制预测子进程安装规则后的文件访问，输入只读、暂存目录可写，不允许外部 OCR。不能隔离已打开句柄、文件元数据、网络或父进程。缺少支持时拒绝预测。Windows 尚无等价边界。

## 0.10 日常操作

1. 解压整个内部测试目录，在主界面调整每步毫秒数，点击“保存步长设置”。下次启动恢复该数值。素材路径、许可、进程和媒体凭据不会随设置保存。
2. 在 Windows 上点“只读测试窗口”，选择自制窗口 A 或 B，勾选本次许可，再点“创建并预览”。只有程序创建的独立窗口能发送自己的渲染像素。保持测试窗口前台且不被覆盖。失焦或可能遮挡时画面清空，窗口退出、身份变化或捕获超时须重新授权。此入口不枚举外部应用，不能选择游戏。关闭对话框释放测试进程。
3. 用“生成示例视频”制作网格输入。要体验完整复核，可重启程序后通过“导入视频”重新选取该 AVI。仅选择有权分析、保存参考帧的素材。点“分析视频”，确认当前素材许可，完成后点“复核关键帧”。程序本次刚生成的示例保留直接载入捷径。
4. 选择片段和时间点，点“保存所选参考图”。分析目录中的 review-*/approved 保存原关键帧 JPEG、以摘要命名的灰度 PNG 和 review.json。PNG 可供后续人工核验，使用前仍需来源审批、独立地图与楼层标注、ROI 和角色锚点。它不会自动加入训练集。保存参考图不授予后续使用许可。
5. 逐项检查候选网格、起点、目标和交互帧。只有时间连续、时钟可靠、地图稳定且存在开启反馈的已知网格才允许确认。勾选复核后载入，再按“开始任务”模拟，Esc 停止。未知画面仅保存参考图，主界面原路线仍独立存在，留意路线栏。模拟结果不证明真实收集。

Windows 可选 --predict 输入目录 --restrict-files，输出使用单独的 --out 目录。预测子进程为白名单文件建立最多 8 GiB 临时副本，仅修改新副本与暂存目录 DACL，随后对当前读写线程应用受限令牌。外部拒读和输入拒写探针、正向可读、实际预测均须通过。任何设置失败均不降级。外部 OCR 禁用。此限制不覆盖整个进程、原生辅助线程、已打开的句柄或网络，不应用来处理不可信程序。
