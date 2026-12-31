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

输出为 dist/GameVisionAgent。Linux 使用 python3 -m venv .venv 和 source .venv/bin/activate，随后执行 README 步骤。云端已配 /workspace/gva-venv。无显示器时只运行模拟和测试。CI 见 .github/workflows/offline.yml。固定主要依赖版本，未锁传递依赖，不保证二进制逐字节相同。
