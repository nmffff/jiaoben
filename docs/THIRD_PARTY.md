# Windows 测试包第三方依赖记录
本记录说明依赖，不授予本仓库代码、商标或游戏素材许可。测试包未签名，无正式发布授权。

- Qt for Python（PySide6 Essentials、Shiboken6）6.9.3 使用动态库。轮子元数据列出 LGPL-3.0-only、GPL-2.0-only、GPL-3.0-only 备选项。按 LGPLv3 路径准备，保留可替换目录结构。见 [Qt 源码归档](https://download.qt.io/archive/qt/6.9/6.9.3/)、[Qt for Python 源码](https://code.qt.io/cgit/pyside/pyside-setup.git/?h=6.9.3) 及随附 GPL、LGPL 文本。
- NumPy 2.2.6 为 BSD 类，另含数值库等第三方声明。OpenCV 4.12 为 Apache 2.0，轮子包装与 FFmpeg 等另有条款。见随包许可证和 [opencv-python](https://github.com/opencv/opencv-python)。
- Pillow 11.3.0 为 MIT-CMU，供独立只读捕获使用。Python 运行时见 PSF 授权。PyInstaller 6.16.0 采用 GPLv2 或更新版本，带引导程序例外。pytest 仅开发测试使用。
- 工具根据实际构建环境复制授权文件并登记版本。清单不等同于完整二进制依赖审计。正式分发前仍需逐项核对 Qt 插件、FFmpeg 构建、源码提供义务及可替换性、字体与平台运行库。不要将第三方授权视为游戏自动化许可。

- 0.3 开发版增加 [PyAV 16.1.0](https://github.com/PyAV-Org/PyAV/tree/v16.1.0) 读取容器索引和帧时间。构建清单收集 av 轮子许可。轮子自带 FFmpeg 动态库，需独立核对各平台实际构建选项、编解码器和再分发义务，暂限内部测试。

## 0.4 内部测试审计
PyAV 16.1.0 的 LICENSE.txt 为三条款 BSD 形式，随包复制。独立下载并离线检查 av-16.1.0-cp312-cp312-win_amd64.whl，SHA-256 为 f49243b1d27c91cd8c66fdba90a674e344eb8eb917264f36117bf2b6879118fd。avcodec-62 DLL 内嵌声明为 LGPL version 3 or later，配置含 --enable-version3、--enable-libx264、--enable-libx265，轮子含 libx264 和 libx265 DLL。Linux 轮子的运行时元数据亦报告这些开关和 FFmpeg 8.0.1。

**正式分发待审。** [FFmpeg 官方许可清单](https://ffmpeg.org/legal.html) 提醒单独检查外部库，特别是 libx264。不能根据 PyAV 许可或 avcodec 单个声明推断整个包可按 LGPL 分发。须核验具体构建的源码、补丁、各外部库授权以及源码提供和可替换性，或替换为经核实的构建再回归。OpenCV 自带的 FFmpeg 另行核查。

构建脚本在 notices/binary-audit.json 登记构建环境的 PyAV 运行时元数据、目录包内常用动态库及 Windows 可执行文件的相对路径和 SHA-256，跳过符号链接。review 列出重点核查项，release_approved 固定为 false。未识别静态链接内容，不能代替逐项授权。仅供内部测试，不创建 Release。
