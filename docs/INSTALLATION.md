# 安装与构建
公开 CI 不提供安装包。使用 Windows 11 x64 本地构建结果，保留 _internal 文件夹，勿单独复制 EXE。无需系统 Python。尚未签名或实机验证，遵守本机安全策略。工作流不创建公开 Release。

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

1. 解压整个内部测试目录，在主界面调整每步毫秒数，点击“设置与记录 → 保存步长设置”。下次启动恢复该数值。素材路径、许可、进程和媒体凭据不会随设置保存。
2. 在 Windows 上点“只读测试窗口”，选择自制窗口 A 或 B，勾选本次许可，再点“创建并预览”。只有程序创建的独立窗口能发送自己的渲染像素。保持测试窗口前台且不被覆盖。失焦或可能遮挡时画面清空，窗口退出、身份变化或捕获超时须重新授权。此入口不枚举外部应用，不能选择游戏。关闭对话框释放测试进程。
3. 用“生成示例视频”制作网格输入。要体验完整复核，可重启程序后通过“导入视频”重新选取该 AVI。仅选择有权分析、保存参考帧的素材。点“分析视频”，确认当前素材许可，完成后点“复核关键帧”。程序本次刚生成的示例保留直接载入捷径。
4. 选择片段和时间点，点“保存所选参考图”。分析目录中的 review-*/approved 保存原关键帧 JPEG、以摘要命名的灰度 PNG 和 review.json。PNG 可供后续人工核验，使用前仍需来源审批、独立地图与楼层标注、ROI 和角色锚点。它不会自动加入训练集。保存参考图不授予后续使用许可。
5. 逐项检查候选网格、起点、目标和交互帧。只有时间连续、时钟可靠、地图稳定且存在开启反馈的已知网格才允许确认。勾选复核后载入，再按“开始任务”模拟，Esc 停止。未知画面仅保存参考图，主界面原路线仍独立存在，留意路线栏。模拟结果不证明真实收集。

Windows 可选 --predict 输入目录 --windows-thread-limits，输出使用单独的 --out 目录。预测子进程为白名单文件建立最多 8 GiB 临时副本，仅修改新副本与暂存目录 DACL，随后对当前读写线程应用受限令牌。外部拒读和输入拒写探针、正向可读、实际预测均须通过。任何设置失败均不降级。外部 OCR 禁用。此限制不覆盖整个进程、原生辅助线程、已打开的句柄或网络，不应用来处理不可信程序。

## 0.11 跨会话复核和撤销

1. 仅对有权处理的素材操作。先按上文生成参考图或确认网格路线。保存时，程序将来源类型、媒体摘要、UTC 时间、用途和引用摘要写入 review.json，并在 QSettings 登记来源与复核记录的摘要。无需保存原始路径、链接或账号。分析目录下的 review-*/approved 与上级 analysis.json、原关键帧、候选路线应一并保留。
2. 重启后，先“导入视频”选择原始文件，再点“设置与记录 → 重开本机复核”，选择 review.json 并确认许可仍有效。源文件允许移动或更名，必须逐字节相同。历史直链需要同摘要的授权本地副本。同会话可使用刚分析的直链快照，不会自动联网重取。
3. 程序显示参考图和对应时间。仅经复核的网格路线能进入模拟，点击“开始任务”前再次核对。参考图单独保存时不授予路线权限。大文件摘要可取消。旧版没有本机登记的记录、不同配置目录下的记录、链接或硬链接、已撤销和摘要改变的文件需要重新分析与复核。
4. “设置与记录 → 撤销复核许可”选取该来源的一份完好记录并确认，撤销所有同源历史记录，停止本窗口当前任务。不会删除素材、撤回已导出的独立文件或改变其他机器的登记。本机记录用于一致性检查，不能防御同时篡改本机配置和记录，不能替代法律许可证明。独立网格 JSON 导入仍按模拟格式校验。

## 离线节点示例

在内部测试目录执行 `GameVisionAgent.exe --itinerary routes/itinerary.json --out runs/nodes`。开发环境将程序名替换为 `python main.py`。报告写入唯一的 itinerary-*/report.json。仅接受 synthetic-itinerary-v1 明示的模拟观测。先确认起点，再经加载事件、落点参照物双次确认跨层。一处已开跳过，一处收集，报告计数为 1。未知状态、冲突反馈、缺失传送证据或超过重试上限会拒绝，未完成观测不能作为成功。该命令不会寻找或操作任何游戏窗口。

Windows --windows-thread-limits 在工作进程进入预测前加入 Job Object，单进程，进程提交内存上限 2 GiB。最后一个作业句柄关闭时终止作业。主读写线程和专门的辅助探针线程分别安装受限令牌。Job 本身不提供文件白名单，原生库自行创建的线程和网络未被同等隔离。设置失败直接中止，不能用于执行不可信代码。

`GameVisionAgent.exe --check-playback A.mp4 B.mkv C.avi --out runs/playcheck` 通过 GUI 解码管线无声读取有权处理的本地文件。使用新输出目录，整批成功写入 playback.json。此命令不保存视频画面。

### 离线视觉节点
用 `python main.py --itinerary visual.json --out runs`。示例构造见 tests/test_itinerary.py 的 visual_fixture 和 tests/test_view.py 的 test_wide。根字段 schema 取 visual-itinerary-v1，nodes 沿用 routes/itinerary.json，source_id 和 media_sha256 绑定同一来源。zones 每项含 map、floor、landmark、box，矩形为参考图归一化左上和右下坐标，左闭右开。observations 逐项填 prediction（predictions.json 单行）、trace（trace.json 中对应 frames 项）与 feedback（通常为空对象，模拟加载用 {"state":"loading"}，模拟收集用 {"target":"B","outcome":"collected"}）。要求固定视图和显式角色锚点，定位分数至少 0.9 且双帧确认。仅校验输入一致性，不能认证原媒体或从图标推断收集。文件上限 8 MiB。

### 0.11.1 从已审媒体重新核验单地标
执行 `python main.py --verified-itinerary plan.json audit/manifest.json inbox --out runs`。支持 --predict-timeout、--cancel-file 和 --restrict-files。以独立保管的本地计划为信任起点。格式和原创样本生成见 tests/test_verified_route.py 的 make。计划固定 schema 为 verified-landmark-v1，指定 source_id、media_sha256、manifest_sha256、assets_sha256、interval、node 和 zone。闭区间 interval 必须正好包含同一留出来源两条已审毫秒时间，间隔最多 1500 ms。inbox 仅含这两条任务的索引、对应视频与已审参考资产。程序重新运行预测子进程，报告保留两帧证据，禁止直接提交预测替代视频。
摘要可检查相对已知计划的文件一致性。计划与文件一起被替换时无法证明来源身份。须独立核实许可和计划。仅验证归一化参考图地标，不支持通过此入口推断传送或收集。

### 0.11.2 预测边界和中断回收
Windows 请求 --restrict-files 在启动预测前拒绝，退出码 2。仅当本地输入和依赖均可信时，才可显式选择 --predict INBOX --windows-thread-limits。常规预测未启用进程沙箱。不要以线程降权代替隔离，也不要用本工具处理不可信代码。

若预测进程树被强行终止，确认任务已停止且目录由本机本次任务独占，再执行 `python main.py --recover-prediction 路径/.gva-predict-xxxxxxxx`，替换为具体的随机暂存目录。0.11.3 要求支持硬链接的本地磁盘，且现有文件均已登记。旧版无目录凭据的暂存一律保留。检查父子锁、目录结构、每个数据文件及其硬链接身份。遇到未登记项、额外链接或提交目录均拒绝，不扫描相邻目录。锁与凭据用于防误删，不能防同权限恶意伪造或并发替换。仅指定可信私有目录。操作期间禁止修改目录。失败时保留剩余文件供人工复核。

0.11.3 在启动子进程前登记父目录、暂存目录、锁、结果和凭据目录身份。支持回收空结果目录、只生成且已登记第一件文件、已登记发布副本复制或重命名中断的现场。Windows 线程模式需等待输入单链接检查结束。凭据不全、文件与链接不配对、目录已移动、发布已经提交时退出 2，保留现场。回收成功后再次指定已消失的路径也退出 2。不要复制或手工补造凭据。回收自身被中断后不保证可继续。

### 0.11.4 同源多地标
仍使用 `python main.py --verified-itinerary plan.json audit/manifest.json inbox --out runs`。单地标 v1 保持兼容。多地标计划使用 verified-landmarks-v2，保留四个来源及摘要字段，用 steps 数组替换原来的 interval、node、zone 三字段。每项包含这三个字段。支持同一留出短片、同地图同层的 2 至 256 个不同地标。区域使用参考图归一化坐标，左闭右开，互不重叠。每段限两条已审核时间，间隔不超过 1500 ms，下一段必须晚于上一段结束时间。

在审核清单的对应来源中另存 route_review，需有 approved 为 true、不同于原标注审核者的 reviewer 和独立核对后的完整 steps。之后固定清单摘要和计划。预测目录只放对应媒体、已审资产及依序排列的每节点两条中性任务，不放复核清单。每段须在自己的两帧内完成确认，后续节点不能补前段缺帧。退出码 0 表示全部确认，1 表示未完成或安全停止，2 表示输入、审核或推理失败。

复现见 tests/test_verified_route.py 的 sequence 和 test_sequence。测试用复核字段来自程序生成的夹具。姓名字符串不验证身份，需另行保管可信计划和真实授权。此入口不验证真实传送、收集或世界坐标。

### 0.11.6 离线签名验收
仅接受 verified-landmarks-v2。审核者独立核对计划和其中 manifest_sha256、assets_sha256 后，在自己的环境对原始文件签名。

```
ssh-keygen -Y sign -f REVIEWER_PRIVATE_KEY -n gamevision-verified-landmarks-v2 plan.json
python main.py --signed-itinerary plan.json audit/manifest.json inbox TRUSTED.pub plan.json.sig --out runs
```

TRUSTED.pub 必须是通过独立可信渠道预先固定并保护的单行 OpenSSH Ed25519 公钥，不能从待验材料中取信。可使用 ssh-keygen -lf TRUSTED.pub 核对 SHA256 指纹。验收端不读取私钥。系统须提供支持 SSHSIG 的 /usr/bin/ssh-keygen 或 Windows System32/OpenSSH/ssh-keygen.exe。缺工具、缺签名、签名不符、文件字节变化或摘要不符均拒绝。签名覆盖原始字节，勿改换行。成功报告含 signer_fingerprint。旧 --verified-itinerary 仍可无签名复核，指纹为空，不可当作签名验收。验签不能证明法律许可、密钥未撤销或审核人实际身份。
