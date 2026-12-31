# 数据来源与准入

2026-12-31 UTC 检索记录。下列来源均返回代理 403，未获取内容，适用版本、授权与质量未知，禁止进入训练或再分发。

- [Bilibili](https://search.bilibili.com/all?keyword=starrail)、[YouTube](https://www.youtube.com/results?search_query=star+rail+chests)、[Game8](https://game8.co/games/Honkai-Star-Rail) 路线、交互与录屏候选。
- [HoYoLAB](https://act.hoyolab.com/sr/app/interactive-map/index.html)、[MapGenie](https://mapgenie.io/honkai-star-rail/maps/herta-space-station) 地图与点位候选。
- [Hugging Face](https://huggingface.co/api/datasets?search=starrail) 检测数据候选。

实际样本为本仓库原创 routes/demo.json 与模拟器按需生成的网格帧，版本 synthetic-v1，供离线回归，真值可控，无真实纹理。用户文件仅在本地处理。后续逐条登记 URL、名称、版本、授权凭据、UTC 获取时间、用途和质量，按原视频分组划分训练和留出集，禁止相邻帧跨集。

0.2 再次访问 HoYoverse 条款与 Hugging Face 目录仍返回代理 403，无新增授权素材。新增样本来自本地 FFmpeg testsrc2 时间戳实验和程序自身网格渲染，无玩家数据或第三方游戏画面，均不入库。
