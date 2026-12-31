# 数据来源与准入

2026-12-31 UTC 检索记录。下列来源均返回代理 403，未获取内容，适用版本、授权与质量未知，禁止进入训练或再分发。

- [Bilibili](https://search.bilibili.com/all?keyword=starrail)、[YouTube](https://www.youtube.com/results?search_query=star+rail+chests)、[Game8](https://game8.co/games/Honkai-Star-Rail) 路线、交互与录屏候选。
- [HoYoLAB](https://act.hoyolab.com/sr/app/interactive-map/index.html)、[MapGenie](https://mapgenie.io/honkai-star-rail/maps/herta-space-station) 地图与点位候选。
- [Hugging Face](https://huggingface.co/api/datasets?search=starrail) 检测数据候选。

实际样本为本仓库原创 routes/demo.json 与模拟器按需生成的网格帧，版本 synthetic-v1，供离线回归，真值可控，无真实纹理。用户文件仅在本地处理。后续逐条登记 URL、名称、版本、授权凭据、UTC 获取时间、用途和质量，按原视频分组划分训练和留出集，禁止相邻帧跨集。

0.2 再次访问 HoYoverse 条款与 Hugging Face 目录仍返回代理 403，无新增授权素材。新增样本来自本地 FFmpeg testsrc2 时间戳实验和程序自身网格渲染，无玩家数据或第三方游戏画面，均不入库。

2026-12-31 UTC，0.3 synthetic-v2。本地 tests/test_video.py 和 scripts/bench_seek.py 生成灰阶及移动条纹 MP4、MKV，测试时钟、截断和索引性能。tests/test_motion.py 使用固定随机种子与已知仿射参数生成遮挡纹理。均为项目自行生成的测试输入，无外部 URL、真实地图或录屏，不入库。覆盖面仅限指定参数。

## 0.4 数据准入
本地执行 python -m gva.dataset datasets/manifest.json。schema 为 1，sources 为记录数组。每项须提供 source_id、name、version、map、floor、url（无凭据和查询参数的 HTTPS）、permission、reviewer、quality、acquired_utc、approved（审核确认为 true）、purposes、split。train 需要 training 用途，holdout 需要 evaluation。media 与 evidence 为清单目录下相对路径，并提供 media_sha256、evidence_sha256。frames 内每条含整数毫秒 ms、reviewed 为 true、地图位置 position 和画面宝箱中心列表 chests，点均为从左上角起的归一化 [x,y]。示例见 tests/test_dataset.py，测试字节仅验证规则。校验不替代许可真实性、媒体解码和真值人工复核。相同来源、链接、媒体摘要或地图楼层组合不得跨集。禁止将清单、证据或媒体入库。

2026-12-31 UTC，synthetic-v3。scripts/evaluate_scene.py 用固定种子生成随机平滑纹理、矩形图标、噪声和已知裁剪真值。tests/test_integrity.py 用 PyAV 生成双视频轨和直播模式 MKV。4K 片段由 FFmpeg testsrc2 本地生成。无外部游戏素材或玩家数据。

## 0.5 复核和使用
gva.review.review 在授权记录校验后按显示时间逐帧核对来源，ms 必须命中四舍五入后的唯一帧。出现未命中、重复命中、修正时钟或完整性不明时拒绝。检查标注帧的低对比度、低边缘能量、相邻标注帧近重复。静止镜头也可能被标记。gva.review.import_split 在完整复核、摘要复查后按 train 或 holdout 读取，不复制视频。输入目录须在整个导入过程中保持只读。区域候选默认不识别文字。当前只有合成测试文件经过导入流程，未获得实际游戏录像或其许可。

synthetic-v4 来自 scripts/evaluate_holdout.py 的程序化随机灰度图、裁剪仿射参数与自绘矩形图标，真值包括地图楼层、中心像素、视图到地图的变换角度、比例和多个图标中心。校准与留出按地图种子隔离。长片由本地 FFmpeg testsrc2 生成，无来源于真实游戏的帧。

## 0.6 测试来源
2026-12-31 UTC。synthetic-v5 使用 scripts/icon_trials.py 自绘方盒和菱形图标，加随机灰度、平滑纹理、渐变、噪声、矩形和环形近似负例，按场景产生独立真值。模板来自生成器，开发种子 31051，首轮留出 876431，最终独立种子 960013。scripts/evaluate_holdout.py 用地图种子 40061 和 83192 隔离校准和验证。旧专项种子 27551 仅作回归。压力长片为本地生成的 testsrc2 重编码后重复封装，不包含游戏录像。

scripts/ocr_trials.py 用系统已安装的 Noto Sans CJK Regular 与 Noto Serif CJK Bold 在内存绘制原创中文测试行，使用本地简体中文模型读取。引擎、模型出处和摘要见 THIRD_PARTY.md，结果见 OCR_06.json。未保存图片或再分发模型和字体。未使用真实游戏素材。

## 0.8 原创盲测样本
scripts/blind_demo.py 以固定种子 70105–70108 绘制四幅随机纹理地图，截取画面后叠加几何图标并编码 MJPEG。第一来源仅作训练分组占位，其余三个来源用于留出。参考库只包含两个留出区域的独立完整底图，不含视图中心、局部遮挡或逐帧标签。第三个留出区域专测未知区域拒识。可选中文行通过本机 Noto Sans CJK 字体绘制。仅保存脚本和指标，不提交视频、字体、模型或用户材料。示例 example.invalid 及固定时间字段只用于测试清单结构，不代表外部采集或授权。
