# 操作指南
1. 离线模式自带示例。调整每步毫秒后开始。蓝绿色圆点是角色，灰格为墙，黄色为目标，绿色为已开。暂停、继续、窗口内 Esc 停止。程序不注册系统热键、不控制真实按键。
2. 进度包含跳过，收集数只算新开。结束查看日志目录（用户主目录 GameVisionAgent/runs/时间戳）。report.json 记录每步模拟时间、持续时间、位置、原因和目标。finished 只表示处理完，检查 results 中的 collected、already_open、missing、stuck、unreachable。last.png 为最后可用画面，丢帧时可能没有。
3. 选择本人有权处理的可信本地视频，或输入无需登录和重定向的 HTTPS 视频直链（512 MiB 内）。点分析。网页链接不支持。停止桌面分析会终止本次分析子进程，回放关闭或跳转会回收旧解码进程。关键帧保存在本机，注意隐私和磁盘空间。
4. analysis.json 中 motion 是相邻关键帧在 640×360 图像中的位移估计，空值表示证据不足。切镜、重复和匹配均可能误判。仅对与当前路线尺寸一致、连续且有开箱反馈的合成地图尝试导出 route.json。点选择路线载入。自定义路线格式见 routes/demo.json，坐标从左上角零开始，向右向下为正，墙不能覆盖起点或目标。
5. 批量分析用 python main.py --analyze a.mp4 b.avi --out runs/batch，使用新目录避免旧文件混淆。回放 API 为 gva.video.replay(path, start=2, speed=0.5, loops=2, limit=10)，path 为 pathlib.Path，秒定位，speed=0 表示不限速，limit=1 逐帧。自定义模拟用 --config 指向 default.json 的副本，drift 为随机偏移概率。

## 0.2 本地回放
没有视频时点「生成示例视频」。程序在本机用内置网格生成 52 帧 MJPEG，自动选择该视频及示例地图，不捕获桌面。点「本地回放」打开静音播放器。可调 0.25 至 4 倍速，暂停后点「下一帧」，输入起始秒数点「跳转」，勾选循环会从指定时间重播。Esc 关闭播放器。原模拟如在运行会暂停，回到主窗口点继续。点「分析视频」后仅在成功导出时启用「载入分析路线」，点击后再开始任务。

批量命令会在输出根目录下新建 batch-* 文件夹，batch.json 按输入顺序从 0 编号。坏文件记录错误类别，其余继续，若有失败整体退出码为 1。直接调用 analyze 时已有分析文件的目录将被拒绝。

命令行压力测试用 python main.py --simulate --config config/stress.json --out runs/stress。latency_ticks 表示操作延迟的时钟步数，frame_stride 表示每多少步观测，events 按从零起的步号注入单步事件。noise 偏移角色标记，fall 回到起点，battle 暂停，mask 遮挡，lost 丢帧，ambiguous 双标记，stuck 忽略当步指令。以上均为合成测试。

## 0.3 诊断和限制
跳转按视频显示时间，变速停顿内返回下一帧。analysis.json 的 diagnostics 中 missing、repeated、backward 分别记录无效、重复和倒退时间戳，修正值按帧率估计。duration_warning 表示画面比声明时长明显短，需人工核查，本次不导出路线。motion 中 rotation_deg 为归一化画面逆时针角度，scale 是比例，median_error_px 为内点残差中位数。不能据此确定角色位置或朝向。

最多处理每帧 4096×2160 个像素。每次分析最多保存 500 张、合计 256 MiB 关键帧图，超限仅保留事件，skipped_images 记录未写图片数。写入前预留 128 MiB。关键帧和轨迹合计约 10 万条时请分段处理。分析失败可更换空目录重试。

## 0.4 完整性
diagnostics.integrity 中 consistent 表示已读帧与现有声明吻合，suspect 表示可能截断或帧数冲突，unknown 表示缺少可靠证据，partial 表示仅索引读取局部。只有完整分析得到 consistent 才可进入后续路线校验。播放器可主动中止解码，跳转时需扫描目标之前的压缩包，长片可能有等待。

## 0.5 离线资料与评估

在程序目录用 PowerShell 运行以下入口。源码环境将 .\GameVisionAgent.exe 换成 python main.py。每次生成独立子目录，结果写入 report.json。

```powershell
.\GameVisionAgent.exe --evaluate --out .\runs
.\GameVisionAgent.exe --review .\datasets\manifest.json --out .\runs
```

--evaluate 用独立随机种子生成校准和留出场景。--review 只使用已授权的本地清单，字段见 DATA_SOURCES.md。返回码 0 表示已完成且未触发复核项，1 表示有质量问题，2 表示准入或解码错误。发现质量问题时应核对原始标注和许可，不要通过更改审批值跳过审查。文字框只表示待识别区域，默认无文字识别引擎。两种入口均不操作游戏。

## 0.6 离线恢复和中文单行识别
桌面「开始任务」与 --simulate 使用同一恢复检查。报告旁的 recovery-*/journal/events.jsonl 记录时间、检查点与复核操作。网格丢失后等待有效画面再次确认，地图墙体改变或连续无法确认会安全停止。截图仅来自内置模拟。速度改变后按已记录的动作时长累计时间。

仅当本机已安装可信 Tesseract、命令 tesseract 可用、指定目录含 chi_sim.traineddata 时，可对本人获授权的单行图片离线执行

```powershell
.\GameVisionAgent.exe --ocr-line .\line.png --tessdata .\tessdata --out .\runs
```

查看 ocr-*/ocr.json。candidate 仅表示整行匹配「打开」「调查」「交互」且各词分数均至少 85。文本仍需人核查，不会触发任何动作。返回码 2 表示缺依赖、超时或格式异常。不要提供私人账号、聊天或敏感内容截图。模型与引擎不在内部包中。

## 授权清单可选中文复核
安装上述本机依赖后，可对已获许可的清单运行

```powershell
.\GameVisionAgent.exe --review .\datasets\manifest.json --tessdata .\tessdata --out .\runs
```

不传 --tessdata 时只定位区域。启用后每标注帧至多识别三个区域，每次超时 8 秒。查看 report.json 的 regions 中的 ocr_suggestion 与 ocr_confidence。空建议表示拒识，缺字段表示未运行。框可能截断长句，必须对照完整原帧复核。建议不会写入真值、改变 interaction 或触发操作。

## 按来源核对独立预测

按 DATA_SOURCES.md 准备本地清单，先完成 --review。将仅查看留出图像的外部预测器输出冻结为 UTF-8 JSON 数组。每个留出标注时刻恰好一条，允许乱序，排除训练集。以下为格式示意，摘要应使用相应媒体的完整 SHA-256。

```json
[{"source_id":"clip-B","media_sha256":"替换为实际摘要","ms":0,"pose":{"map":"区域甲","floor":"1","position":[0.4,0.3]},"chests":[[0.2,0.5]]}]
```

定位拒识填 "pose": null，无检测填 "chests": []。坐标与标注使用相同的归一化坐标系，每轴 0 到 1，目标最多 256 个。运行

```powershell
python main.py --score datasets/manifest.json predictions.json --out runs
.\GameVisionAgent.exe --score datasets/manifest.json predictions.json --out runs
```

两种入口任选一个。退出码 0 表示评分完成，2 表示数据或读取失败。score-*/report.json 包含两个输入文件摘要、逐来源及总计。定位按地图楼层完全相同且欧氏距离 ≤0.02 计 located，另计 rejected、wrong_area 和 wrong_position。画面目标独立按同一距离做最大一对一匹配，统计 tp、fp、fn。报告含来源标识，请保留本地。命令不运行模型，无法证明外部预测者从未查看答案，也不能证明材料授权。

## 分开审核端与预测端
在有权读取标注的审核端执行 `python main.py --blind-tasks datasets/manifest.json --out runs`。Windows 目录包可将 python main.py 换成 GameVisionAgent.exe。返回 0 后，blind-*/tasks.json 是按来源、摘要、时间排序的留出数组，每项只有 source_id、media_sha256、ms。审核失败返回 2，不产生可用任务。

事先使用不含地图、楼层或个人信息的中性 source_id。仅向有权限的独立预测环境提供 tasks.json 和已许可的无标注媒体。按 SHA-256 匹配媒体，按毫秒定位对应帧。不要开放原清单、文件名提示、审核报告或答案目录。预测端给每条任务添加 pose 和 chests，按上一节约定冻结数组，再由审核端执行 --score。导出不会复制媒体或创建系统访问隔离，无法证明外部模型历史上从未接触真值。

## 评分比率
--score 保留 total 与 sources 原始计数。metrics.total 按合并计数计算，metrics.sources 按来源计算。coverage 为非拒识帧占全部帧比例，false_accept_rate 为错层或位置超差帧占全部帧比例，error_among_accepted 为这些错误占非拒识帧比例。目标 precision = TP/(TP+FP)，recall = TP/(TP+FN)，f1 = 2TP/(2TP+FP+FN)。分母为零时输出 JSON null。

## 独立小视图预测

### 本机原创演示

在仓库根目录用 Python 3.12 运行下面的 PowerShell 命令。选择尚不存在的示例目录。生成器只写原创合成素材，并通过既有审核端生成任务。预测和评分也可以把 python main.py 换成 Windows 目录包的 GameVisionAgent.exe。

```powershell
python -m scripts.blind_demo runs/demo08
python main.py --predict runs/demo08/inbox --out runs/demo08/output
$result = Get-ChildItem runs/demo08/output -Directory -Filter 'predict-*' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python main.py --score runs/demo08/audit/manifest.json (Join-Path $result.FullName predictions.json) --out runs/demo08/output
```

检查退出码。0 表示命令完成，2 表示读取、审核或推理失败。预测失败时查看该次目录 report.json，禁止拿旧目录结果代替。predictions.json 可直接回传评分。trace.json 保留候选分数、拒识原因和可选 OCR 复核框。添加 --tessdata 指定可信本机中文模型，OCR 不影响定位与目标评分，不执行交互。

### 自备授权数据

由审核端先运行 --review 和 --blind-tasks。仅在许可涵盖评估及相应交接的情况下，把必要媒体和已审核参考资料放进独立只读目录。预测进程不应有权限查看审核清单，输出另选空目录。默认使用整帧，面积最多 307200 像素。大画面须先按下文声明受审区域，不能自动推断小地图。

- tasks.json 使用审核端原始文件，不重新格式化。source_id 使用中性代号。
- 将任务涉及的每个媒体按完整小写 SHA-256 命名为 摘要.video，保持文件字节不变。仅支持既有解码器允许的容器，按毫秒精确匹配。一个媒体只对应一个来源。
- 参考图和宝箱图标均按小写 SHA-256 命名为 摘要.png。每地图楼层一张完整参考图，最多 8 张，每张至多 4096×2160 像素。图标最多 4 张，每张至多 4096 像素，均视为宝箱类别。使用独立参考资产，不从待评视频裁剪答案。目录内不得有其他文件、子目录或链接。
- assets.json 由审核人员在核对使用许可、任务、媒体及参考图后准备。以下为格式示意，所有摘要替换为 64 位小写十六进制。仅允许列出的字段。

```json
{
  "approved": true,
  "tasks_sha256": "任务文件的摘要",
  "maps": [{"map": "区域甲", "floor": "1", "sha256": "参考图摘要"}],
  "templates": ["图标摘要"]
}
```

assets.json 的审核声明和摘要用于本地一致性校验，不能证明权属、阻止有写权限者同时修改配置和数据，或替代系统访问控制。来源记录、许可证明、版本、采集时间、用途和复核人应保存在审核端。

### 坐标及拒识

position 是 Atlas 将当前视图中心配准到参考图的像素坐标除以参考图宽高。chests 是图标中心除以当前帧宽高。均从左上角向右、向下计量。评分必须使用同一标注口径。没有角色锚点或世界坐标标定，不能推导人物位置、高度或真实行动路线。Atlas 无解或冲突为 unresolved，几何匹配原始分数低于 0.55 为 low_score，两者均输出空定位。阈值是暂定的保守筛选值，分数未经真实样本概率校准。定位拒识时仍独立记录画面图标。

## 0.9 受审视图、锚点和取消

运行 `python -m scripts.blind_demo runs/wide09 --wide --series 6538102` 创建另一套全新原创样本，按上节将目录替换为 runs/wide09 即可预测与评分。审核端为不同输入尺寸分别定义固定裁剪框，预测端不会读取任务对应的地图、角色或者目标答案。

在 assets.json 根对象中可增加如下 views 字段。每种分辨率只接受一套布局，布局变化应拆分批次。若提供 views，所有预测帧的分辨率必须精确命中。示例只适用于生成器的 1920×1080 帧。

```json
{"views":{"1920x1080":{"roi":[80,64,320,224],"size":[160,112],"anchor":[0.625,0.375]}}}
```

roi 按左上角 x、y、宽、高填写原帧像素。size 为等比例缩小后的处理宽高，每边至少 16，面积不超过 307200。anchor 为角色在视图中的固定归一化锚点，必须事先独立核实。填 null 使用视图中心，不表示已识别角色。跳过 views 时仍按旧版整帧中心处理。图标转换回原帧归一化坐标，OCR 框保留处理视图像素。评分标注需匹配这一口径。

对已知参考图，可在对应 maps 记录中额外填写 plane，例如 `[[100,0,1],[0,100,-1]]`。它把参考图归一化坐标 [u,v,1] 映射至审核方定义的二维平面，示例仅演示运算。锚点偏移会经过 Atlas 配准旋转及尺度变换。只有定位通过、显式锚点和非退化矩阵齐备，trace.json 才给出 plane_xy。未验证矩阵的物理意义，不能据此声称游戏世界坐标、高度或路线。评分仍只使用参考图归一化坐标。

```powershell
.\GameVisionAgent.exe --predict runs/wide09/inbox --out runs/wide09/output --predict-timeout 900 --cancel-file runs/wide09/stop.flag
```

要中止本批次，在另一个终端创建标记文件 `New-Item runs/wide09/stop.flag -ItemType File`。标记存在时拒绝启动，再次运行使用新的路径。默认超时 1800 秒，最大 86400 秒。取消或超时返回 2。仅使用成功批次的 predictions.json，不使用临时文件。

目录最多 270 个普通文件，assets.json 64 KiB，tasks.json 1 MiB，4096 条任务，最多 32 个视图配置。结果和诊断按逐条 JSON 估计限 24 MiB，最终合计限 32 MiB，预留 128 MiB 可用磁盘。此为数据量限制，不是进程内存硬上限。复杂图像、解码器与 OCR 仍会占用额外内存。每次仅保留一个来源的上一张已配准视图，诊断与预测列表在限制内暂存。

trace.json 的 temporal_count 表示本帧图标中由相邻帧补充确认的数量。只处理同楼层、未跳帧、间隔不超过 200 毫秒且画面稳定的情况。必须重新看到当前帧高纹理部分。连续遮挡不重复沿用。OCR 的 temporal 仅代表上一帧提供文字框线索，当前帧仍须经本地引擎核对，建议不可触发任何操作。
