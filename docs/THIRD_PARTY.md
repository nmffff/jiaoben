# Windows 测试包第三方依赖记录
本记录说明依赖，不授予本仓库代码、商标或游戏素材许可。测试包未签名，无正式发布授权。

- Qt for Python（PySide6 Essentials、Shiboken6）6.9.3 使用动态库。轮子元数据列出 LGPL-3.0-only、GPL-2.0-only、GPL-3.0-only 备选项。按 LGPLv3 路径准备，保留可替换目录结构。见 [Qt 源码归档](https://download.qt.io/archive/qt/6.9/6.9.3/)、[Qt for Python 源码](https://code.qt.io/cgit/pyside/pyside-setup.git/?h=6.9.3) 及随附 GPL、LGPL 文本。
- NumPy 2.2.6 为 BSD 类，另含数值库等第三方声明。OpenCV 4.12 为 Apache 2.0，轮子包装与 FFmpeg 等另有条款。见随包许可证和 [opencv-python](https://github.com/opencv/opencv-python)。
- Pillow 11.3.0 为 MIT-CMU，供独立只读捕获使用。Python 运行时见 PSF 授权。PyInstaller 6.16.0 采用 GPLv2 或更新版本，带引导程序例外。pytest 仅开发测试使用。
- 工具根据实际构建环境复制授权文件并登记版本。清单不等同于完整二进制依赖审计。正式分发前仍需逐项核对 Qt 插件、FFmpeg 构建、源码提供义务及可替换性、字体与平台运行库。不要将第三方授权视为游戏自动化许可。

- 0.3 开发版增加 [PyAV 16.1.0](https://github.com/PyAV-Org/PyAV/tree/v16.1.0) 读取容器索引和帧时间。构建清单收集 av 轮子许可。轮子自带 FFmpeg 动态库，需独立核对各平台实际构建选项、编解码器和再分发义务，暂限内部测试。
