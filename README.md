# GameVisionAgent

面向《崩坏：星穹铁道》研究的离线视觉实验室。0.11 开发版可以在合成地图里自动找路、收集并核验反馈。**不能操作真实游戏，不能从真实攻略自动生成可执行路线。**

操作指南见 [安装与离线复核](docs/INSTALLATION.md) 和 [分项验收](docs/ACCEPTANCE.md)。只读 GUI 只显示自制测试窗口。

Windows 用户可在成功的 Offline 工作流下载 GameVisionAgent-Windows-x64，完整解压，双击 GameVisionAgent.exe，点“开始任务”。若尚无成功构建，请参考[安装](docs/INSTALLATION.md)。

开发环境使用 Python 3.12。仓库根目录执行以下命令。

```sh
python -m pip install -r requirements.txt
python main.py --simulate --out runs/demo
python -m pytest -q
python main.py
```

[使用教程](docs/USER_GUIDE.md) · [架构](docs/ARCHITECTURE.md) · [调研](docs/RESEARCH.md) · [素材](docs/DATA_SOURCES.md) · [测试](docs/TEST_REPORT.md) · [实机门槛](docs/REAL_TEST.md) · [进度](PROGRESS.md)

无需素材体验完整合成流程。点「生成示例视频」→「本地回放」→ Esc →「分析视频」→「载入分析路线」→「开始任务」。可查看 [第三方依赖说明](docs/THIRD_PARTY.md)。

0.8 支持独立目录小视图离线推理。用 `python -m scripts.blind_demo runs/example08` 创建全新原创示例，再运行 `python main.py --predict runs/example08/inbox --out runs`。配套评分和输入规范见[预测操作说明](docs/USER_GUIDE.md#独立小视图预测)。只输出参考图中的画面中心及视频画面内的图标，不生成游戏操作。
