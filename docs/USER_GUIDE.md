# 操作指南
1. 离线模式自带示例。调整每步毫秒后开始。蓝绿色圆点是角色，灰格为墙，黄色为目标，绿色为已开。暂停、继续、窗口内 Esc 停止。程序不注册系统热键、不控制真实按键。
2. 进度包含跳过，收集数只算新开。结束查看日志目录（用户主目录 GameVisionAgent/runs/时间戳）。report.json 记录每步模拟时间、持续时间、位置、原因和目标。finished 只表示处理完，检查 results 中的 collected、already_open、missing、stuck、unreachable。last.png 为最后可用画面，丢帧时可能没有。
3. 选择本人有权处理的可信本地视频，或输入无需登录和重定向的 HTTPS 视频直链（512 MiB 内）。点分析。网页链接不支持。停止分析要等待当前网络读取或解码返回。关键帧保存在本机，注意隐私和磁盘空间。
4. analysis.json 中 motion 是相邻关键帧在 640×360 图像中的位移估计，空值表示证据不足。切镜、重复和匹配均可能误判。仅对与当前路线尺寸一致、连续且有开箱反馈的合成地图尝试导出 route.json。点选择路线载入。自定义路线格式见 routes/demo.json，坐标从左上角零开始，向右向下为正，墙不能覆盖起点或目标。
5. 批量分析用 python main.py --analyze a.mp4 b.avi --out runs/batch，使用新目录避免旧文件混淆。回放 API 为 gva.video.replay(path, start=2, speed=0.5, loops=2, limit=10)，path 为 pathlib.Path，秒定位，speed=0 表示不限速，limit=1 逐帧。自定义模拟用 --config 指向 default.json 的副本，drift 为随机偏移概率。
