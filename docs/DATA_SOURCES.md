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
