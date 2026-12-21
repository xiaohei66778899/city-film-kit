"""新城建档、时间线结构核对、生成供 render_cut.py 读取的计划。标准库，无联网或付费。"""
from pathlib import Path
import csv, json, shutil, argparse, hashlib, subprocess
T=Path(__file__).resolve().parents[1]/'templates'
def load(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return [r for r in csv.DictReader(f) if any((v or '').strip() for v in r.values())]
def require(ok,msg):
    if not ok:raise SystemExit(msg)
def fp(path):
    with path.open('rb') as f:
        d=hashlib.sha256()
        for part in iter(lambda:f.read(1048576),b''):d.update(part)
    return d.hexdigest()
def probe(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
def init(root,name):
    require(not root.exists(),'路径已存在。续作请直接读取原目录。')
    root.mkdir(parents=True)
    for s in ['素材','音乐','首帧','镜头','字幕','输出','验收']: (root/s).mkdir()
    for p in T.iterdir():
        if p.is_file():shutil.copy2(p,root/p.name)
    (root/'城市任务.md').write_text('# '+name+'\n\n署名 玉哥\n新付费授权 0\n目标平台 待填\n三对候选关系 待填\n选中关系及证据 待填\n发布范围与限制 待填\n',encoding='utf-8')
    print(root)
def build(root,audio,out):
    require(not out.exists() and out.parent==root and out.suffix=='.json','输出请使用项目根目录下的新 JSON 文件')
    rows=load(root/'剪辑表.csv')
    require(rows,'剪辑表为空')
    prev=0
    used=set();seen={};shots=[];pending=[]
    for r in rows:
        i=r['镜号'].strip()
        require(i and i not in used,'重复或缺失镜号 '+i);used.add(i)
        a,b,s=[int(r[k]) for k in ['成片起帧','成片止帧','源入帧']]
        require(a==prev and b>a and s>=0,i+' 时间轴不连续或帧号不合法')
        require(r['入剪状态']=='已核',i+' 请先核实内部使用范围并标已核')
        if r['外发状态']!='已核':pending.append(i)
        p=(root/r['相对项目文件']).resolve(strict=True)
        require(p.is_relative_to(root) and p.is_file() and p.suffix.lower() in ['.mp4','.mov','.mkv','.m4v','.webm'],i+' 请使用视频片段')
        stream=next(t for t in probe(p)['streams'] if t['codec_type']=='video')
        require(abs(stream['width']/stream['height']-16/9)<=0.01,i+' 请先按主体裁为横屏')
        require(stream['avg_frame_rate'] in ['30/1','60/2'],i+' 本快捷流程请先归一到30 fps')
        count=stream.get('nb_frames')
        if count: require(int(count)>=s+b-a,i+' 源帧数不足')
        digest=fp(p)
        require(digest not in seen or r['重复说明'].strip(),i+' 与 '+seen.get(digest,'')+' 同文件，须查重复并说明')
        seen[digest]=i
        shots.append(dict(id=i,source=r['相对项目文件'],from_frame=a,to_frame=b,source_start_frame=s))
        prev=b
    music=(root/audio).resolve(strict=True)
    require(music.is_relative_to(root) and music.is_file(),'音频路径必须在项目内')
    info=probe(music)
    require(any(x['codec_type']=='audio' for x in info['streams']) and float(info['format']['duration'])+.001>=prev/30,'混音不足或未找到音轨')
    plan=dict(fps=30,width=1920,height=1080,audio=audio,shots=shots,overlays=[])
    with out.open('x',encoding='utf-8') as f:json.dump(plan,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(镜数=len(shots),总帧=prev,秒=prev/30,外发待核镜号=pending,需拆段渲染=len(shots)>32),ensure_ascii=False))
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('init');p.add_argument('dir',type=Path);p.add_argument('city')
    p=sub.add_parser('plan');p.add_argument('dir',type=Path);p.add_argument('audio');p.add_argument('output')
    a=cli.parse_args();root=a.dir.resolve()
    if a.cmd=='init':init(root,a.city)
    else:build(root,a.audio,(root/a.output).resolve())
