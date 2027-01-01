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
