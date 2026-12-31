# GameVisionAgent

面向《崩坏：星穹铁道》研究的离线视觉实验室。0.1 原型可以在合成地图里自动找路、收集并核验反馈。**不能操作真实游戏，不能从真实攻略自动生成可执行路线。**

Windows 用户可在成功的 Offline 工作流下载 GameVisionAgent-Windows-x64，完整解压，双击 GameVisionAgent.exe，点“开始任务”。若尚无成功构建，请参考[安装](docs/INSTALLATION.md)。

开发环境使用 Python 3.12。仓库根目录执行以下命令。

```sh
python -m pip install -r requirements.txt
python main.py --simulate --out runs/demo
python -m pytest -q
python main.py
```

[使用教程](docs/USER_GUIDE.md) · [架构](docs/ARCHITECTURE.md) · [调研](docs/RESEARCH.md) · [素材](docs/DATA_SOURCES.md) · [测试](docs/TEST_REPORT.md) · [实机门槛](docs/REAL_TEST.md) · [进度](PROGRESS.md)
