# 从零建城到可播放文件

用 Python 3.11+，FFmpeg / ffprobe 加入 PATH，编码器需要 libx264 和 AAC。从仓库根目录执行。命令以 python 指代本机解释器。建议在虚拟环境运行。无需云服务即可剪辑已有合规视频。快捷渲染需要支持硬链接的本地磁盘。云生成、授权核查、真人审美与发布由执行者另行完成。

~~~sh
python -m pip install -r requirements.txt
ffmpeg -version
ffprobe -version
python -B scripts/selfcheck.py
python -X utf8 scripts/city.py init projects/zz 郑州
~~~

接续旧工程时跳过 init。先填城市任务、候选与实物证据、素材使用范围、生成与成本。建议新建项目目录用短地名代码，版本按 v001、v002 顺序递增。文件名用 地区_镜号_主题_用途_版号.后缀，例如 ZZ_S003_站台_无字_v002.mp4。镜号永久固定，顺序看剪辑表。改名先复制新版本，重连、校验、再归档旧件。

## 先听，然后排列

~~~sh
python scripts/analyze_beats.py -i projects/zz/音乐/mix.wav -o projects/zz/beats.json --out-csv projects/zz/beats.csv --fps 30
python scripts/make_guide.py --shape arc --with-ruler -o projects/zz/首帧/参考
~~~

上面的音频需要自己准备。标出转折、高潮和尾音，节拍只提供候选。带尺图只用来检查，模型输入用干净母图。照片先外部制成合规动态镜头。输入统一为 16∶9、30 fps 恒帧率视频，音轨用等长或稍长的最终混音。若允许变速，先另存时间归一后的素材并重新对帧。自动硬切只保留指定混音。

## 两张表控制剪辑和文字

以下是填写格式示例。实际剪辑用本项目已核实素材和真实帧数，示例的已核状态不能直接沿用。主题写导演用名称，镜号区分大小写，起点含、止点不含。每一镜的使用长度为止减起。入点为源片帧号。文件相对项目根目录。单次渲染最多 32 镜，更长的先拆成章节，最终合片重新对齐整条混音。

**剪辑表.csv**

~~~csv
镜号,主题,成片起帧,成片止帧,源入帧,相对项目文件,重复说明,入剪状态,外发状态
S001,站台,0,72,5,镜头/S001.mp4,,已核,待核
S002,早餐,72,141,8,镜头/S002.mp4,,已核,待核
~~~

**字版.csv** 使用归一化字心和相对画高。以上边、左边为 0。简版单行字幕按镜号关联，允许一镜留白，保留末列原因。需要片名或印章时另做透明全画幅 PNG，在叠字计划 overlays 中按秒加一项，见 scripts/render_cut.py。字体文件自备并核实使用权限。

~~~csv
镜号,文字,中心X,中心Y,字高,入延帧,出提前帧,留白原因
S001,郑州,0.5,0.18,0.11,2,3,
S002,,0.5,0.18,0.11,0,0,接上镜动作
~~~

~~~sh
python -X utf8 scripts/city.py plan projects/zz 音乐/mix.wav plan01.json
python -X utf8 scripts/captions.py projects/zz/plan01.json 字体.ttf v01
python -X utf8 scripts/render_cut.py projects/zz/cut_v01.json projects/zz/输出/zz_v01.mp4
python -X utf8 scripts/inspect_edit.py projects/zz/输出/zz_v01.mp4 projects/zz/剪辑表.csv projects/zz/验收/切口01 --motion
python -X utf8 scripts/verify_bundle.py --out-dir projects/zz/验收/交付01 projects/zz/输出/zz_v01.mp4
~~~

要无字底片，用 plan01.json 另行渲染至新文件。字版 PNG 和 SRT 在 titles_v01。SRT 保存时间与文本，不能还原字形。脚本以首个输入音视频流为准，多轨、HDR、变帧率或旋转源先处理。需要强校验时给 verify_bundle 加 --spec，JSON 键与交付文件名逐一匹配，例如 {"zz_v01.mp4":{"frames":141,"fps":"30/1","width":1920,"height":1080,"has_audio":true}}。验收输出使用新目录。遇到出错保留日志，换版本号重跑。

## 交接与停机

- 运行前只接受可信本地媒体。FFmpeg 不在沙箱中，勿用未知播放列表。外发待核可剪内部版，不等于授权。项目根之外的引用请先合规复制。
- 交付前逐镜检查字体、字幕位置和动作帧。检测主体漂移用固定参照物，取连续可用范围，写明帧数、最大偏移、均值、异常占比及故障帧。切口脚本的色差、光流和瞬态不能证明镜头稳定。
- 把音乐许可、署名、AI 披露和平台规格逐一核实。保留生成用源文件、无字底、分轨、成片、复盘与当前版索引。不要把真实私有项目提交到工具仓库。
