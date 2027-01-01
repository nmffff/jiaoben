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

## 0.5 离线开发版
Debian 13.7 x86_64、Python 3.12.14，4bff0a4，QT_QPA_PLATFORM=offscreen python -m pytest -q。默认 PyAV 轮子 95 通过、0 跳过，33.66 秒。自编译 FFmpeg 8.0.1 和 PyAV 16.1.0 隔离环境同样 95 通过，26.27 秒。系统负载不同，不据此比较性能。Ruff 通过。源码 GUI 冒烟和压力配置通过，65 条动作、3 个反馈收集。中间提交 19e0bc0 的 [双平台工作流](https://github.com/nmffff/jiaoben/actions/runs/52954185306) 已通过，最新提交与内部产物见 PR #1。

### 独立合成留出
执行 python main.py --evaluate --out runs/eval。校准种子 736、最终留出 8421 各 96 个样本，地图纹理和楼层来源分离，共用程序生成规则和图标。中心距离 ≤4 像素且地图楼层正确才算定位正确。角度是视图到地图的图像变换，不代表角色朝向。目标以中心距离 ≤4 像素一对一匹配。每类 12 张，均有连续随机视图缩放和旋转，类别表示主要干扰。P95 在已接受且地图楼层匹配的样本上统计。风险为错误接受数除以接受数，无接受用 —。详见 [原始结果](HOLDOUT_05.json)。

|类别|正确/误识/拒识|P95 像素/度/比例绝对差|目标 TP/FP/FN|Brier 原始/校准|选择性风险|
|---|---|---|---|---|---|
|错误地图|0/0/12|—|18/0/0|0.000000/0.000000|—|
|重复纹理|0/0/12|—|18/0/0|0.000000/0.000000|—|
|暗光|12/0/0|0.160429/0.017709/0.000279|18/0/0|0.000000/0.000183|0.00%|
|遮挡|12/0/0|0.176007/0.008269/0.000169|18/0/0|0.000000/0.000183|0.00%|
|强光|12/0/0|0.182841/0.014068/0.000199|18/0/0|0.000064/0.000183|0.00%|
|尺度|12/0/0|0.154701/0.011757/0.000140|18/0/0|0.000000/0.000183|0.00%|
|旋转|12/0/0|0.165637/0.007463/0.000155|18/0/0|0.000019/0.000183|0.00%|
|模糊|12/0/0|0.199530/0.038303/0.000648|18/0/0|0.004403/0.000183|0.00%|
|合计|72/0/24|0.186634/0.016126/0.000371|144/0/0|0.000561/0.000137|0.00%|

覆盖率 72/96，24 个负场景全拒识。Brier 目标为候选是否正确，无候选按概率零计。中间分箱缺少样本，不能外推概率。初次 735/1539 的模糊类拒绝 10/12，加入平滑地图后在不同种子 736/1540 的模糊类接受 12/12。种子不同，不能仅据此估算因果增益。图标加密采样前后在种子 1540 上从 128/144 提升到 144/144，均无误检。

**专项失败**。python -m scripts.challenge_icons 在种子 27551 的连续尺度组命中 24/24，矩形负例 0/24 误报。半遮挡、旋转 34–50 度、缩小至 0.45–0.60 倍三组各漏检 24/24。没有据此调整阈值。OCR 仅测试区域和注入回调，未测真实中文识别。未验证真实游戏画面、输入、授权实机或物理混合 DPI。

### 单文件与损坏流
用 FFmpeg 本地生成 10 秒 testsrc2，经复用形成 600 秒单一容器。非 600 秒独立内容。执行以下命令，分析基准已完成，顺序像素比对在中断后以独立 PyAV 顺序解码补验。

```sh
ffmpeg -f lavfi -i testsrc2=size=1920x1080:rate=15:duration=10 -c:v mpeg4 -bf 2 -g 30 -q:v 4 -threads 2 seed.mp4
ffmpeg -stream_loop 59 -i seed.mp4 -c copy -movflags +faststart large.mp4
python -m scripts.bench_file large.mp4 runs/large
```

667654205 字节，9000 帧，完整分析 365.056 秒，峰值 RSS 136644 KiB，输出 79835949 字节。8100 个事件只保存 500 张图，7600 条保留元数据。无时间戳修正，未导出路线。跳转到 558 秒时扫描 8403 个包，首帧像素与从零计数第 8370 帧相同。仅保留原片前 16 MiB 时已解 224 帧后报告损坏，输出目录为空。另有自动生成的 100 帧 B 帧文件覆盖关键帧前后与截断。未测多小时单文件、全程 4K 分析。

## 0.6 离线增量

基线 5354530。692d644 扩展模板与多参考检查，8b25d44 增加同版 DLL 迁移 [双平台通过](https://github.com/nmffff/jiaoben/actions/runs/52988899043)，646771c 引入可选中文 OCR，a534c9f 接入路线恢复，b3c5332 细化小图标。最终 CI 与对应测试包由 PR #1 记录。

### 4K 单文件与路线
本机 Debian 13.7 x86_64、Python 3.12.14。按 0.3 方式以 FFmpeg testsrc2 生成原创 3840×2160、30 fps、4 秒、MPEG-4 片段，再执行

```sh
ffmpeg -i clip.mp4 -vf fps=5 -threads 2 -c:v mpeg4 -bf 2 -g 10 -q:v 6 four.mp4
ffmpeg -stream_loop 149 -i four.mp4 -c copy -movflags +faststart long.mp4
python -m scripts.bench_file long.mp4 runs/long
```

600 秒，5 fps，561732913 字节。完整分析 3000 帧耗时 174.323 秒，进程峰值 RSS 235528 KiB，输出 260429372 字节。601 个事件保存 500 张图，其余 101 条只含元数据。时间戳未修正，时长和帧数吻合。558 秒跳转扫描 2823 个包，索引失败后顺序读取 2791 帧，逐像素比对通过。该测试复用短片内容，未测连续多小时高帧率录屏。

开启离线恢复后，压力路线 71 条动作、3 个反馈收集，较上版多出重定位确认与等待。Linux PyInstaller 目录包和源码压力报告逐字节相同，中文路径 Qt 冒烟通过。

### 地图与 OCR
[完整地图指标](HOLDOUT_06.json)。地图校准 40061，留出 83192。新增 96 个局部纹理样本，五箱计数 76、8、18、33、57。72 个有效定位正确，12 个错误地图、12 个周期纹理全部拒绝。另加 12 个共享局部纹理的相似楼层，接受 0 个。覆盖率 75%，接受后的错误率 0/72，原始 Brier 0.020864，校准后 0.000282。中心、旋转、比例绝对误差 P95 分别为 0.2101 像素、0.0268 度、0.000365。中间箱主要由稀疏的正样本补足，仍需复杂负样本验证。地图指标与双类别图标专项分开统计。

执行 python -m scripts.ocr_trials /path/to/tessdata NotoSansCJK-Regular.ttc NotoSerifCJK-Bold.ttc，Tesseract 5.5.0 离线简体中文模型真实推理。两种字体和极性共 24 行，21 行文字完全正确，3 行为空。6 个正例接受 4 个，两次“交互”文字正确但低分拒绝，18 个负例均未触发。Linux 测试包 --ocr-line 识别原创“打开”，词分数 96.36。[逐项输出](OCR_06.json)。未验证真实游戏字体和录屏，未在 Windows 捆绑引擎。

### 双类别图标专项
开发种子 31051 每类 6 张，首版 42 个目标全命中但 3 个负例误报。提高整图接受门槛至 0.84，采用可见面复核与类别竞争。首轮独立种子 876431 命中 165/168，零误报。发现小图标采样取整问题后增加局部相位细化，冻结后另取种子 960013。两个不同留出集不能直接作为同样本消融实验。旧 scripts.challenge_icons 同一组 24 张小图标在局部细化前后分别命中 20、24 个。三类旧失败项均从 0/24 提升至 24/24，旧矩形负例 0 误报。

最终执行 python -m scripts.icon_trials 960013 24。112×152 灰度小图，共 144 张。以中心距离 ≤4 像素且类别相同一对一匹配。[原始指标](ICONS_06.json)

|场景|TP|FP|FN|
|---|---:|---:|---:|
|半遮挡|23|0|1|
|小图标|24|0|0|
|大角度|24|0|0|
|近邻|48|0|0|
|重叠|47|0|1|
|相似负例|0|0|0|
|总计|166|0|2|

方盒和菱形各 83 正确、1 漏检，互相错分 0。正确中心偏差 P95 为 1 像素。双类别每张中位 853.33 ms，P95 为 1491.26 ms，云端双核并行运行其他回归，非实时性能。留出图像未用于选择阈值，但形状来自同一组原始模板。真实纹理、复杂动态遮挡和游戏图标仍未验证。

默认环境与隔离编解码环境分别运行 QT_QPA_PLATFORM=offscreen python -m pytest -q，b3c5332 各 107 通过，0 失败和跳过，33.26 秒和 43.72 秒。Windows 迁移测试仅针对同版动态库，未验证另一套 Windows 构建或真实桌面。

## 0.7 离线复测

图标实验使用 Debian x64、Python 3.12、OpenCV 单线程，两个原创类别，112×152 灰度图。执行 python -m scripts.icon_trials SEED 24。不同轮次有 CPU 争用，绝对耗时不能推算实时帧率。

|提交和种子|TP/FP/FN|中位 ms|P95 ms|原始记录|
|---|---|---:|---:|---|
|14ca0b7 冻结 960013|166/0/2|452|1133|BASE_07.json|
|86596c5 同冻结|166/0/2|445|1276|ICONS_07.json|
|86596c5 独立 7824391|166/0/2|427|880|NEW_07.json|
|局部细化后 同冻结|166/0/2|314|662|FINAL_ICONS_07.json|
|局部细化后 新留出 9341767|167/0/1|363|981|FINAL_NEW_07.json|

所有组中心误差 P95 为 1 像素，无错类。冻结集半遮挡及重叠各漏一个。7824391 重叠漏两个。9341767 半遮挡漏一个。未根据新留出调整检测参数。旧 853 ms 为历史运行。PAIRED_07.txt 取冻结各组前 3 张，交替先后调用 14ca0b7 和细化实现，列为组别、旧毫秒、新毫秒。中位 740→582 ms，近邻和重叠部分变慢。全图搜索由每模板 475 次降至 175 次，局部复核另计。没有实时保证。

中文复核用本机 Tesseract 及原有 chi_sim 模型，执行 python -m scripts.ocr_trials /tmp /usr/share/fonts/opentype/noto/Noto{SansCJK-Regular,SerifCJK-Bold}.ttc --faint。36 张含灰度差 22 及噪声的原创行，逐字正确 13→31，正例接受 0→4/6，30 个负例均未触发，见 OCR_FAINT_07.json。去掉 --faint 后原 24 张仍为 21 正确、4 接受、零误接受。实际 --review --tessdata 读取两段自制 MJPEG 清单，正例“打开”得到建议，“打开商店”拒绝。单行指标不包含区域定位。

Linux 隔离 PyAV 17.1.0 / FFmpeg 8.1.1 通过 tests/test_bframes.py 两项。Windows CI 对默认与替代包分别生成并解码合成视频，校验加载路径与清单，比较版本及实载 avcodec SHA-256。仅验证独立重建，未证明原位跨版本替换或再分发许可。真实录屏、游戏控制和物理多屏均未验证。

b6b3d1b 本地 QT_QPA_PLATFORM=offscreen python -m pytest -q 共 114 项通过，34.40 秒。ruff check 通过。main.py --simulate 确认 3 个网格目标，--gui-smoke 离屏运行。python -m scripts.oblique 在细化前后均为斜向遮挡 24/24，错位内纹 0 误报、两楼层拼接 0/24 接受，见 OBLIQUE_07.json。样本量有限，不能保证开放场景零误识。

## 0.7.1 独立留出评分
5efc1db 本地 QT_QPA_PLATFORM=offscreen python -m pytest -q 通过 115 项，25.05 秒，ruff check 通过。python -m pytest -q tests/test_dataset.py 通过 15 项。test_independent_score 生成两个独立 MJPEG 来源，经 main --score 导入。4 帧留出外部预测乱序提交，定位正确、拒识、错层、超差各一，目标 TP/FP/FN 为 1/3/3。空预测、缺帧、重复预测、训练来源混入、重复目标、同帧冲突和缺失位置均返回 2，无部分分数。只验证评分流程，未采用授权实录或游戏输入。命令及格式见 USER_GUIDE.md。

## 0.7.2 留出索引
b73580d 本地 ruff check、数据集 15 项、全量 python -m pytest -q 115 项通过（25.04 秒）。test_independent_score 经 --blind-tasks 导出原创 MJPEG 留出源四条任务，逐项严格比较三个字段，排除训练源、标注及路径。回填预设预测并乱序提交 --score 得到预期计数。冲突标注返回 2 且无 tasks.json。未检验真实游戏录屏或外部模型训练历史。
0.7.3 本地 ruff check 和 tests/test_dataset.py 16 项通过。原创四帧预设预测覆盖率 0.75，错误接受占全部帧 0.5，占接受帧 2/3，目标 precision、recall、F1 各 0.25。另测空计数、全部拒绝、无预测和无真值目标。未验证真实录屏或实机。

## 0.8 离线端到端

4471480，Linux Python 3.12.14，OpenCV 4.12.0。QT_QPA_PLATFORM=offscreen python -m pytest -q 共 124 项通过（55.29 秒），ruff check 通过。test_isolated_prediction 在预测期间移走审核目录，验证 --review、--blind-tasks、--predict、--score 的真实入口，并验证多余文件、真值字段、摘要篡改、重复任务和不存在时刻不会生成预测文件。scripts.packaged_predict.smoke 另用四个独立 Python 子进程复跑。

- 按 USER_GUIDE.md 复现，SCORE_08.json 为原创样本评分。三个留出来源各 3 帧，已知区域 6 帧定位均在 0.02 容差内，原始分数 0.802–0.844。无参考区域 3 帧拒识，定位覆盖率 2/3。完整图标命中 3 个，遮挡右侧 75% 的 3 个全漏，TP/FP/FN 为 3/0/3，F1 为 2/3。目标检测独立于定位。使用同源生成的底图和模板，不能推断游戏识别能力。
- 生成器额外传入 /usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc，并在预测时加 --tessdata /tmp 使用此前核验的 chi_sim。真实本机 Tesseract 在原创视频中接受“调查”，漏“打开”，拒绝“打开商店”。OCR 仅提供复核建议。
- python -m scripts.icon_trials 960013 24 冻结集 TP/FP/FN 为 166/0/2，半遮挡和重叠各漏一个。新种子 38249721 同参数得 168/0/0。中位耗时分别 160 和 156 ms，P95 分别 329 和 223 ms，中心误差 P95 均为 1 像素。见 ICONS_08.json、NEW_08.json。python -m scripts.oblique 斜向遮挡 24/24，错位内纹和混合楼层均无误接受，见 OBLIQUE_08.json。
- python -m scripts.bench_neighbors 交替测试 12 张近邻与重叠图，默认局部相关与局部关闭 IPP 的中位为 581/149 ms，P95 为 707/180 ms，类别和中心无变化，见 NEIGHBORS_08.json。另一轮高负载交替测得 P95 为 1622/490 ms。半分辨率候选方案在开发样本中 P95 从 746 增至 1705 ms，已弃用。不同时间 CPU 争用差别明显，不作实时保证。
- 复用 0.6 原创短片循环封装的 600 秒 3840×2160、5 fps、561732913 字节文件，在 0.5 Linux 隔离编解码环境运行 python -m scripts.bench_file。完整分析 3000 帧、208.754 秒，进程峰值 RSS 222584 KiB，输出 259152129 字节。601 事件中 101 个未写图，达到 500 张上限。完整性 consistent，无缺失、重复或倒序时间戳。计时不含额外跳转和对照解码。
- Windows 窗口采集中途移动由替身测试验证。lost、unfocused、geometry_changed、frozen 和未知状态均在模拟动作到期前清空队列。未采集真实游戏或桌面，未验证物理多 DPI 或真实输入。
- 558 秒跳转回退顺序读取，最终与独立顺序解码帧的时间和像素完全一致。python -m scripts.challenge_icons 固定四个正例组各 24/24，零误报。附加留出种子 28713495 的 168 个目标命中 165 个，半遮挡漏两个、重叠漏一个，无误报（EXTRA_08.json）。不同种子不合并报告。
- 4471480 托管实测发现 Windows avutil 依赖 libwinpthread-1.dll，按导入表补齐后审计通过。fed4386 增加单帧探针时安装命令末尾冒号导致 YAML 无效，已为整行命令加引号并用 PyYAML 复核。

## 0.9 多尺寸与相邻证据

原创生成器执行 python -m scripts.blind_demo runs/demo09 --wide --series 6538102，随后 --predict、--score。独立留出三个来源，分辨率 1920×1080、2560×1440、3840×2160，分别取 320×224、480×336、640×448 区域缩放到 160×112，每帧区域外另有干扰图标。角色锚点为人工指定的 (0.625, 0.375)。两张已知参考图分别来自不同地图及楼层。标注依据生成器的裁切起点与物体几何计算，不读取预测。

- SERIES_09.json 覆盖 21 帧。定位命中 14，未知区域拒绝 7，错层与超差均为 0。TP/FP/FN 为 11/0/4。9 个完整目标命中，6 个遮挡 75% 的目标仅在两个有可靠前帧的时刻补回，第二连续遮挡及无参考帧拒绝。三组消失和三组切镜帧均未误接受。预测端总耗时 6.736 秒，含启动和解码。未估计实时帧率。
- TEXT_09.json 用独立种子 9850345，生成命令另在目录参数后加本机 NotoSansCJK-Regular.ttc 的路径，预测时加 --tessdata /tmp。Tesseract 使用已核验 chi_sim 模型。定位同上，中文条降低配准分数，图标补检失败，TP/FP/FN 为 9/0/6。15 条“调查”提示接受 14 条，其中两条来自相邻帧提示区域重读。无参考来源低对比提示漏一条。6 条“打开商店”及“确认”均未给出建议。总耗时 23.096 秒。只评估这一组原创中文行。
- 用上一阶段的 600 秒 5 fps、3840×2160 原创单文件（SHA-256 531101e1055aeaad080b450b8b43fa5d66d7190582911f414455e788d2ab48c9）复测。固定 ROI 与上面 4K 配置一致，任务时刻 0、300000、599800 ms。Linux 默认依赖完整顺序读取耗时 76.447 秒，子进程最大 RSS 243636 KiB，trace.json 1172 字节，predictions.json 428 字节。三个时刻均无对应参考，全部拒识。另一轮启动 3 秒后写入取消文件，约 91 ms 后退出 2，只生成取消报告。该单次测量不构成最坏延迟保证。
- 测试覆盖回填评分、旋转锚点、退化矩阵、超界裁剪、非法清单、磁盘拒绝、超时取消、纯色消失、跳帧、错楼层及窗口替身。测试仅使用原创合成与本机可用依赖。实际录屏与实机未验证。
- 模拟延迟交互取消时首个目标按 already_open 记录，后续两个目标正常 collected，覆盖 battle、lost、fall、stuck 四种情况。
- c244ea8 本地 Linux Python 3.12 运行 QT_QPA_PLATFORM=offscreen python -m pytest -q，139 项通过，45.81 秒。ruff check 通过。Windows 托管验证以草稿 PR 对应提交的 Actions 结果为准。
- 首次独立 Windows 候选全链路验证在 b7fe0af 的 Actions 53033488862 成功。包含源码编译 PyAV、七库配置、MJPEG 编解码探针、回放/分析/预测/GUI 测试、目录包实载库摘要逐项比对及合成预测评分。候选不对外分发，默认包未替换。

## 0.9.1
Debian、Python 3.12，QT_QPA_PLATFORM=offscreen python -m pytest -q，145 项通过，52.43 秒。tests/test_job.py 验证流式 JSON 与内存接口一致、最后提交点取消不产生部分输出、硬链接拒绝及限权失败关闭。本机 Landlock 查询返回 ENOSYS，未验证成功路径。JUnit 属性 landlock_probe 为 77 表示不支持，0 表示已执行拒读真值与拒写输入探针。tests/test_capture.py 使用替身，未抓取桌面。

python -m scripts.bench_stream 生成原创 160×112 MJPEG 单文件，2 fps、7200 秒、14,400 帧、52,313,720 字节，SHA-256 为 571f9806d87a57df6ca081491d7a7c210996f679637e428acb2658e9ad0f8797。完整顺序解码，25 个指定任务含末帧，两个 JSON 的时间戳均对齐。预测阶段 6.893 秒，子进程峰值 122,672 KiB，输出 13,438 字节。不含素材生成，不代表密集推理、4K 或真实定位精度。任务上限仍为 4096，诊断与预测逐条暂存，保留 24 MiB 记录预算和 32 MiB 输出上限。Python 兼容接口不传 emit 时仍收集列表。

[Windows 初次探针](https://github.com/nmffff/jiaoben/actions/runs/53066541198) 默认内部包实际以 FFMPEG 读取原创 AVI，cv2.pyd 与 opencv_videoio_ffmpeg4120_64.dll 均在包内，插件摘要 a0f01e4ee5e97b4a513cd70f01fafadc0dd187ba5d1293cb7fc6b77e7d17c631。cv2.pyd 的导入还包括 MF、MFPlat、MFReadWrite，不证明这些后端在该探针中实际使用。授权游戏录像、物理显示和实机均未测。

### 0.9.1 追加复测

最终本地 python -m pytest -q --junitxml=/tmp/all091.xml 共 147 项通过，64.88 秒。新覆盖授权 PID/窗口句柄变化和流式 4096 条记录写入。后者输出超过 16 MiB，tracemalloc 峰值小于 4 MiB，仅约束写入器，未计原生库。

python -m scripts.bench_stream --uhd 实测 3840×2160、1 fps、7200 帧独立 MPEG-4 AVI，82,897,772 字节，摘要 c2d9db9144777fc84868168b38c9fd1a1187e2912a6cf5266b35f38ddb63c1bf。生成 202.42 秒，预测全片顺序扫描 76.018 秒，子进程峰值 284,040 KiB，输出 13,545 字节。25 个任务覆盖首尾且两份时间戳完整对齐。背景高度可压缩，ROI 160×112，预测时并行执行本地回归。不能据此推断高码率或常规帧率密集分析性能。

首轮 CI 53066541198 候选移出的插件摘要与默认实载插件一致，强制 CAP_FFMPEG 无法解码，cv2.pyd 仍实载。候选 PyAV 七库核验与离线目录包验证通过。后续 53067104601 的 Linux 权限回归见 BUGS.md。

## 0.10 产品使用链

本地复核见 tests/test_workbench.py。使用原创 AVI 验证授权拒绝不启动、反馈帧选择、JPEG/PNG 与媒体摘要、保存复核记录、载入路线及模拟三个目标。篡改候选后拒绝，未知语义只存图。tests/test_preview.py 覆盖单槽共享内存、身份与遮挡、超时清屏、步长恢复。Windows 托管脚本 scripts/preview_smoke.py 仅渲染独立自制控件，失焦时必须无图，记录可见轮询和拒识状态。托管窗口无法证明物理桌面的缩放和遮挡。

### 常规帧率 4K 单文件

执行 python -m scripts.bench_motion。Debian x86-64、2 CPU 配额、OpenCV 单线程，系统 FFmpeg testsrc2 运动图案叠加固定种子的逐帧噪声，MPEG-4 目标 24 Mbit/s。临时目录至少 2500 MiB，输入上限约 1.7 GB，生成限时 1500 秒，分析协作超时 1800 秒。仅使用原创素材，脚本退出后清理媒体。基准启动时的代码基线为 ba2dc15，测量期间另有回归测试，未做独占 CPU 对比。

- [原始结果](MOTION_010.json) 3840×2160、24 fps、300 秒单文件 900,076,373 字节，生成 205.04 秒。全部 7,200 帧完成顺序分析，时间戳未修正，时长一致。分析 325.54 秒，约 22.12 帧/秒，CPU 未达到实时。进程峰值 RSS 223,856 KiB，不含外部 FFmpeg 的生成内存。
- 1,066 个关键帧记录，JPEG 暂存 267,917,507 字节，低于 256 MiB。跳过 593 张图像，保留记录。未知动态图案没有导出网格路线。与 0.9.1 两小时 1 fps 的 25 个稀疏预测任务不同，不能外推多小时 24 fps、游戏素材或真实检测精度。

### 0.10 回归
本地 QT_QPA_PLATFORM=offscreen python -m pytest -q 共 154 项通过，55.75 秒。测试覆盖设置持久化、无权限不启动、模拟反馈帧、摘要篡改拒绝、限权快照白名单和结果重新创建。具体 Windows 运行和产物以 PR #1 当前 SHA 的 CI 为准。Windows 限权测试在临时自制素材上拒读旁路文件、拒绝追加与新建输入，成功后还须生成 9 条预测。目录包再从 CLI 做完整评分。没有使用授权游戏录像或访问真实游戏窗口。

## 0.11

- 本机审批与撤销见 tests/test_archive.py。跨窗口重开原始媒体，验证记录、源文件、分析清单、对应关键帧、JPEG、灰度 PNG、候选与确认路线各自变化后的拒绝。另验参考图专用范围、直链快照摘要、暂停后源变化停止和来源级撤销。均为自制本地视频，未请求真实链接。
- python main.py --itinerary routes/itinerary.json --out runs/node-test 重放 4 个明确节点，1 个已开、1 个模拟收集。tests/test_itinerary.py 覆盖错层、缺少加载、重复时钟、未知状态、低置信度和反馈冲突。没有从游戏画面识别传送。
- Windows 首轮 [CI 53071792434](https://github.com/nmffff/jiaoben/actions/runs/53071792434) 覆盖 Job Object 进程上限、子进程创建拒绝、读写线程与额外探针线程负向检查。测试向模拟预测子进程注入异常退出，确认不发布部分结果。父进程断电不在本次验证范围。
- [CI 53072268723](https://github.com/nmffff/jiaoben/actions/runs/53072268723) Windows 主测试 172 项、候选 49 项通过。候选目录程序 --check-playback 读取 MP4 MPEG-4 双向帧、MKV MPEG-4 和 AVI MJPEG 各 40 帧，末帧时间均为 1.56 秒。多格式检查复用播放器的解码线程与子进程，未做显示器画质判断。
- python -m scripts.bench_parallel 对两组各 24 幅近邻、重叠、负例交替测试，标签、位置、尺寸和分数均未变。[原始记录](PARALLEL_011.json) 中 41619 串行/并行 P95 为 140.31/160.38 ms，977133 为 165.85/143.67 ms。未见一致收益，默认串行。未扩大为真实图标精度结论。
- [标记颜色单项预筛](MARKER_011.json) 复用 0.10 的同摘要 4K 单文件，323.00 秒，峰值 224060 KiB。与 325.54 秒相比变化不足 1%。同码率两小时文件约需 21.6 GB，工作区仅约 3.5 GB 可用。未完成常规帧率多小时单文件测试。
- [地形和角色双预筛](MOTION_011.json) 使用相同脚本 python -m scripts.bench_motion，输入 SHA-256 与 0.10 完全一致。300 秒 24 fps 4K 全片分析 127.30 秒，约 56.56 帧/秒，较 325.54 秒缩短 60.9%，峰值 223048 KiB。输入字节、7,200 帧、完整性诊断、1,066 条关键帧、图片字节、跳过数和不导出结果一致。素材生成 248.66 秒未计入分析。该比较为单机单次记录，并非真实游戏或每帧定位检测延迟承诺。预筛只对高分辨率缩小场景启用，先对角色与地形采样点计算面积加权色差，保留 5 级舍入余量，可能匹配时仍调用原观察器。test_sparse_grid_prefilter 覆盖四种尺寸和边界色差。
- 本地 QT_QPA_PLATFORM=offscreen python -m pytest -q 共 172 项通过、1 项 Windows 专用测试跳过，105.32 秒。运行期间另有素材生成，时间不作性能基线。ruff check、ruff format --check 通过。

### v0.11 后续小步
- d8b9542 的 Offline 53098795554 通过，公开上传限指定 JSON，保留 EXE 构建及运行验证。旧产物未变。下载受限，未解压复核。
- Linux 执行 `python -m scripts.bench_motion --seconds 7200 --check-only`，预估需 41,743,718,400 字节，可用约 3.64 GB，退出 1，未编码。可用 --work-dir 选择磁盘，--reserve-mib 最低 900。预算沿用五分钟上限按时长放大，不保证运行中磁盘无竞争。
- tests/test_bench_motion.py 两项通过，覆盖不足拒绝、预留边界、模拟编码超时清理和同名邻文件保护。未验证强杀、断电回收或两小时全帧分析。

### 视觉节点与预览失效
Linux 离屏执行 python -m pytest -q tests/test_{preview,itinerary,bench_motion}.py tests/test_view.py::test_wide，19 项通过。原创宽幅视频前两帧实际预测低于 0.9，均请求重定位，确认 0 个节点。独立模拟跨层、已开、丢失恢复、收集共确认 4 节点，新增收集 1。布局变化清空预览并撤销同意。模拟编码失败与超时均清理本次暂存，保留同名邻文件。未实测断电、混合 DPI、授权实录或实机。

### 0.11.1 单地标来源核验
Linux 离屏运行 python -m pytest -q tests/test_{verified_route,job,preview}.py，17 通过、Windows Job Object 专项 1 跳过。原创纹理种子 947221、947222，MJPG 384×288，10 fps。留出层 garden/1 在 0、100 ms 的实际预测分数 0.960707、0.963235。原阈值 0.9，CLI 确认 bridge 一次。错时间、摘要、楼层、区域、原片变化均拒绝。此为清晰裁剪的可行性正例，不代表泛化率或世界定位。窗口退出和无效遮挡矩形为替身测试。异常子进程写入额外暂存文件后拒绝发布、清理且保留同名邻文件，未验证断电恢复。

### 0.11.2
Linux 执行 python -m pytest -q tests/test_job.py tests/test_staging.py tests/test_verified_route.py，13 项通过，Windows 专项 2 项跳过。实杀持有双锁的暂存写入测试进程，新 CLI 进程回收。活动任务、额外文件、身份替换拒绝，旁边已提交结果保持不变。未模拟断电或实杀完整解码进程树。

Windows 专项 test_native_scope 用独立 Qt 原生线程解码原创 MJPG 并访问本次生成的目录外探针。显式降权线程必须拒绝读写，独立线程能访问即证明限制未覆盖整进程。test_restricted_prediction 和目录包 smoke 分别要求严格模式拒绝及显式线程模式的授权输入正例。CI 通过仅验证这些判据。

### 0.11.3
Linux 运行 python -m pytest -q tests/test_job.py tests/test_staging.py tests/test_verified_route.py，28 通过、2 项 Windows 专项跳过。实杀持锁测试进程后重启 CLI。另在临时目录注入复制失败，分别停在空目录、单件、登记不完整、发布改名一半、提交前后。已登记未提交项可回收，提交结果字节不变，截断凭据、活动锁、移动父目录、目录及锁替换、外部硬链接和未知文件拒绝。未测真实断电、完整解码进程树强杀和同权限恶意并发篡改。

### 0.11.4
Linux 运行 python -m pytest -qs tests/test_verified_route.py tests/test_itinerary.py，19 通过。原创 MJPG 384×288、10 fps，种子 382351 和 382352。留出层 garden/1 经 CLI 子进程重算，bridge 在 0、100 ms 分数 0.960630、0.963303，gate 在 200、300 ms 分数 0.964413、0.964789。两次 checkpoint 均通过原 0.9 阈值。测试未写入预测结果。第二段全遮挡时仅确认 1 个，状态 incomplete。错源、时间倒序或重叠、楼层冲突、重复或缺失地标、区域重叠、复核记录不符、预测发布前计划被改均拒绝。以上是合成参考图裁剪与模拟复核，未做外部签名和实录验收。

### 0.11.5 图标对照
基线 10d42a8 与当前实现，同机 OpenCV 单线程，逐组交替先后顺序，各跑一次。每组使用相同生成器、种子、真值及 4 像素同类匹配半径。原始分类计数见 [ICONS_0115.json](ICONS_0115.json)。两版分别运行 python -m scripts.icon_trials SEED 24 和 python -m scripts.oblique。新增 python -m scripts.icon_overlay 的基线使用相同新脚本和旧版分类器。耗时含搜索及类别竞争，单次差异不证明加速。

|合成组|TP/FP/FN 前 → 后|中位 ms 前 → 后|P95 ms 前 → 后|
|---|---|---|---|
|冻结 960013|166/0/2 → 168/0/0|99.0 → 95.7|120.0 → 112.6|
|历史留出 9341767|167/0/1 → 168/0/0|95.4 → 96.1|113.1 → 115.8|
|诊断 63159217|167/0/1 → 168/0/0|95.9 → 95.9|109.0 → 112.0|
|修复后首次运行 57168301|166/0/2 → 167/0/1|95.0 → 94.7|114.2 → 118.4|
|文字覆盖近邻 7124389|36/0/12 → 39/0/9|98.6 → 100.0|110.6 → 125.3|

前三组用于诊断。四组 icon_trials 均无错类及背景误接受，近邻均 48/48。原冻结 covered[7] 与 overlap[10] 和历史 covered[17] 修复后得分依次为 0.9214、0.8438、0.9215。新留出 covered[8] 方盒候选整体 0.493、局部 0.834，证据不足，保留拒识。斜遮挡 178625 两版均 24/0/0，错位内纹与拼接楼层错误接受均为零，含地图定位的整组用时 28.641 → 27.593 秒。文字覆盖测试使用 25%、45%、65% 英数叠字与 24 个错位内纹负例，负例均拒绝，仍漏 9 个。未测试中文 OCR 或真实游戏录屏。python -m pytest -q tests/test_icons.py 17 项通过。

### 0.11.6
Linux OpenSSH 10.0p2 运行 python -m pytest -q tests/test_verified_route.py::test_signed_sequence，1 通过。临时生成两组 Ed25519 密钥，签名入口实际重算两个原创地标。错误公钥、签名内容损坏、缺失签名、计划或 manifest、assets 字节变化均返回 2，只有原始成功报告。仅验证软件，未验收外部身份、真实素材许可或 Windows 实机。

### 0.11.6 打包 CLI 补测
Linux 使用 GVA_SIGNED_CLI=main.py python -m pytest -q tests/test_verified_route.py::test_signed_sequence，独立进程专项 1 通过。Windows 工作流新增 Verify packaged signed itinerary with system OpenSSH，直接运行默认目录包 EXE。临时密钥、原创视频和输出均留在测试临时目录。检查双节点完成、系统公钥指纹一致，错钥、计划及摘要绑定文件改动、损坏或缺失签名退出 2，原报告保持不变。缺工具或不支持签名不能通过打包专项。Windows 结论须查看对应 CI 步骤，不从 Linux 推断。

### 0.11.6 句柄复用回归
Linux Qt 离屏执行 python -m pytest -q tests/test_preview.py::test_reused_handle_new_pid_requires_fresh_consent，1 项通过。模拟通道先显示 PID 55 的句柄 33，再注入 PID 56 同句柄、时间有效且标为可见的异色帧。预览清空、定时器停止、通道解绑、撤销许可，旧通道迟到消息无效，未重新同意不能重开。既有拒绝逻辑满足该场景。未实测 Win32 句柄复用、真实重启或 PID 与句柄同时复用。

### 0.11.6 截断交互词
GVA_TEST_TESSDATA=/tmp python -m pytest -qs tests/test_itinerary.py::test_clipped_prompt_cannot_confirm_collection，Linux 本机 1 项通过。原创“打开”裁去第二字右半部分，Noto Sans CJK Regular、Serif CJK Bold 经本机 Tesseract chi_sim 均读为“打玫”，置信度分别 14.12、0，均未给出建议。将读数放入模拟路线诊断，缺少第二次独立收集反馈时安全停止，新增收集 0。未指定模型时跳过，不代表 CI 或真实游戏识别通过。
