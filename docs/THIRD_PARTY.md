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

## 0.5 源码替换实验

Linux 隔离环境使用 [FFmpeg n8.0.1](https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/refs/tags/n8.0.1) 与 [PyAV 16.1.0 源码包](https://pypi.org/project/av/16.1.0/#files)。核对两个压缩包的 SHA-256 后，在装有 requirements.txt、GCC、make、Python 开发头、setuptools ≥77、Cython 3.1.8 的 Python 3.12 环境下从仓库根目录执行

```sh
bash scripts/build_codec_probe.sh /path/ffmpeg.tar.gz /path/av-16.1.0.tar.gz /tmp/new-codec-probe
```

脚本要求新建目录。使用动态库，禁用自动探测、网络、GPL、nonfree、version3 和外部编码器。当前实验不启用 x86 汇编优化。复现脚本省略了首次配置中因缺 zlib 未生效的 PNG 解码器。源码编译与探测仅用于隔离测试，未改默认安装依赖。当前 Windows 测试包仍走原始轮子。

默认环境 python -m scripts.codec_check 发现 libx264 和 libx265，候选环境的 PyAV 报告 FFmpeg 8.0.1、LGPL version 2.1 or later，未注册上述两个编码器，已找到 MJPEG/MPEG-4 编解码及 H.264、HEVC、VP9 解码接口。仅验证注册不能证明每种格式实播成功。探测只覆盖 PyAV 及探测时 Linux 进程已加载的库。OpenCV 另带编解码实现。Windows 后续须在隔离 runner 构建相同功能集的 DLL 和导入库，重新编译 PyAV、验证包内 DLL 来源及无系统回退，再核对 Qt、OpenCV、对应源码、替换测试和其他分发义务。任何 candidate 值均不构成发布许可。

## 0.6 迁移和 OCR 候选

Windows CI 构建时 scripts/notices.py 将目录包复制到独立中文目录，从同版 PyAV 安装文件重置 avcodec DLL。副本启动 --codec-probe，执行 MJPEG 往返并使用 GetModuleFileNameW 核对进程中实际加载的库都在副本内，摘要与构建清单一致。证据保存在 notices/relocation.json。该检查验证同版重装及迁移。尚未编译和验证 Windows 无 x264/x265 的另一套 DLL，不能将 Linux 候选通过视为 Windows 通过。原 Windows 包仅限内部测试。

可选 OCR 采用 [Tesseract](https://github.com/tesseract-ocr/tesseract) 和 [tessdata_fast 简体中文模型](https://github.com/tesseract-ocr/tessdata_fast)，上游项目提供 Apache-2.0 许可文本。实测 tesseract 5.5.0，chi_sim.traineddata SHA-256 为 a5fcb6f0db1e1d6d8522f39db4e848f05984669172e584e8d76b6b3141e1f730。当前程序不捆绑引擎、模型或字体，不自动下载。分发前保留许可与适用声明，核对具体引擎二进制、依赖、字体、模型版本和修改记录。第三方安装程序未审计。

## Windows 最小动态库候选
工作流 minimal-codecs 使用锁定提交的 MSYS2 安装器、MinGW64 和同一 SHA-256 核验的 FFmpeg n8.0.1 源码。构建 avutil、avcodec、avformat 共享库，关闭网络、自动探测、GPL、nonfree 和 version3。只请求 MJPEG 编码。此前尝试启用 MPEG-4 编码时配置额外引入 H.263 编码器，已移除该请求，保留 MPEG-4 解码。

scripts/windows_minimal.sh 按 PE 导入关系从当前工具链补入所需的已列举运行库，记录每个 DLL 的导入名。scripts/windows_minimal.py 核对 SHA-256、配置和许可字符串，枚举编码器并以单项白名单判定，检查五种解码器，通过公开 API 从内存解码原创 JPEG。只保留 Windows-minimal-audit 报告。未固定工具链全部软件包版本，未验证所有容器和编码格式，报告不构成许可判断。

候选与 Windows 内部目录包隔离。现有 PyAV 还需要其他接口，不能直接把候选 DLL 放入目录包。内部包仍使用默认轮子，可能包含受限编码器，OpenCV 视频后端和工具链运行库也需独立审查。不得将此实验当成内部包已去除受限组件的证明。

## 0.9 独立候选目录包

CI 的 minimal-codecs 作业扩展同一锁定的 FFmpeg 8.0.1 配置，额外启用 avdevice、avfilter、swscale、swresample，构建七个动态库。它们和工具链运行库均保留 PE 导入及摘要记录。PyAV 16.1.0 源码包 SHA-256 为 a094b4fd87a3721dacf02794d3d2c82b8d712c85b9534437e82a8a978c175ffd。scripts/windows_candidate.py 从当前构建导出的 .def 生成 MSVC 导入库，在单独 venv 内编译 Python 扩展，不安装官方 av 轮子。安装临时绑定时的 .pth 只用于 CI 构建环境。不要在用户系统安装该文件。

单独验证 PyAV 回放和分析、预测、GUI，再通过 PyInstaller 创建临时目录包。验证进程检查镜像范围、每个实载库的 SHA-256 与构建摘要，并执行合成编解码、GUI 窗口与预测评分入口。Windows-candidate-evidence 只提供核验报告、依赖清单、测试结果及部分许可文本。目录包本身不上传。单独的 Windows-minimal-audit 只证明库级检查，必须同时核对候选目录验证结果。

精简候选仅包含 MJPEG 编码能力，未验证需要 MPEG-4 编码器的测试生成器。没有排除 OpenCV 内部的另一套视频后端，也未审完所有运行库、嵌入组件和再分发义务。不得用候选报告为默认包背书。

## 0.9.1 OpenCV 分项证据
默认包 notices/opencv.json 记录冻结程序的 cv2.getBuildInformation 视频段与完整字符串摘要、强制 CAP_FFMPEG 解码原创 AVI 的结果、实载路径和摘要、相关 PE 普通及延迟导入。PE 解析由构建端 PyInstaller 依赖 pefile 执行。Windows 默认包保留 opencv-python-headless 4.12.0.88 的预编译插件。构建源码参考 https://github.com/opencv/opencv-python 和 https://github.com/opencv/opencv/tree/4.12.0 ，尚未逐文件核验对应源码。

独立目录包构建后移出 opencv_videoio_ffmpeg*.dll 并记录摘要，重新生成清单。verified.json 须单独核实 PyAV 七个 DLL 摘要与 OpenCV FFmpeg 不可用，合成回放和预测走 PyAV。构建字符串仍可显示 YES。候选证据归档轮子 LICENSE、LICENSE-3RD-PARTY 与版本表。默认包和候选均不据此推断静态编码器、DirectShow、Media Foundation、系统 DLL 或所有动态加载路径已审清。尚需审查运行库分发权和从对应源码重链接替换的能力。

## 0.10 依赖图与重链接核对

- 运行 .github/workflows/offline.yml。默认包读取 notices/pe-graph.json，候选证据读取 pe-graph.json。每个包内 PE 节点含相对路径、SHA-256、普通与延迟导入和所有同名候选。external_or_unresolved 需核对系统组件或缺件，ambiguous 不推断加载顺序。distribution_matches 只记录与指定安装分发包二进制逐字节一致的项目，空列表须人工核查。
- scripts/windows_minimal.sh 固定 FFmpeg n8.0.1 源码摘要与配置，编译动态库和 SDK。scripts/windows_candidate.py 从 SDK 的七个 .def 生成 MSVC .lib，以验证过的 PyAV 16.1.0 源码编译新扩展和轮子。link-inputs.json 记录源码地址、摘要、导出定义、导入库和轮子摘要。用 verified.json 的 pyav_direct_imports 与实载七库交叉核验，重建时需保持 ABI、重新跑回放、GUI 与评分测试。
- 这些报告未覆盖动态字符串加载、所有静态嵌入组件、系统运行时版本或每项对应源码。尚未交付允许第三方自行重链接的完整材料。默认轮子与候选目录的义务独立评估。
