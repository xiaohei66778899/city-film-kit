"""CFR, 16:9. Shot boundaries in [start,end), zero based. No media modification.
Uses MIT edgefit.py. Phase diagnostic adapted from zahT3/china analysis/cadence.py,
Copyright (c) 2026 zahT3, see LICENSE-zahT3.txt. Audio and cut metrics are proxies.
"""
import argparse,csv,json,subprocess as sp
from pathlib import Path
from fractions import Fraction
import numpy as np,cv2 as cv
def run(a):
 with a.csv.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
 starts=[int(x.get('起帧') or x['成片起帧']) for x in rows]; ends=[int(x.get('止帧不含') or x['成片止帧']) for x in rows]
 if not rows or starts[0]!=0 or ends[:-1]!=starts[1:] or min(y-x for x,y in zip(starts,ends))<1:raise ValueError('必须为从0帧开始、无重叠和空档的时间轴')
 info=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(a.movie)]))
 v=next(i for i in info['streams'] if i['codec_type']=='video')
 fps=float(Fraction(v['avg_frame_rate']))
 if abs(v['width']/v['height']-16/9)>.025 or abs(fps-float(Fraction(v['r_frame_rate'])))>.01:raise ValueError('需要16:9恒帧率素材，检查是否为VFR')
 out=a.out;out.mkdir(parents=True,exist_ok=False)
 rate=24000;pk=None
 if any(i['codec_type']=='audio' for i in info['streams']):
  z=np.frombuffer(sp.check_output(['ffmpeg','-v','error','-i',str(a.movie),'-map','0:a:0','-ac','1','-ar',str(rate),'-f','f32le','-']),'<f4')
  if z.size>1024:
   spec=np.log1p(50*abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(z,1024)[::120]*np.hanning(1024),axis=1)))
   flux=np.maximum(0,np.diff(spec,axis=0)).mean(1)
   ix=np.where((flux>=np.percentile(flux,75))&(flux>0)&(flux==np.lib.stride_tricks.sliding_window_view(np.pad(flux,10),21).max(axis=1)))[0]
   if len(ix):pk=((ix+1)*120+512)/rate*fps
 if a.arc:import edgefit as ef
 dis=cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM) if a.motion else None
 data=[];diffs=[];prev=None;idx=0;examples=[];steps=[]
 with sp.Popen(['ffmpeg','-nostdin','-v','error','-i',str(a.movie),'-map','0:v:0','-an','-vf','scale=480:270:flags=area','-fps_mode','passthrough','-pix_fmt','bgr24','-f','rawvideo','-'],stdout=sp.PIPE) as proc:
  while True:
   buf=proc.stdout.read(480*270*3)
   if not buf:break
   img=np.frombuffer(buf,np.uint8).reshape(270,480,3);k=len(diffs);grey=cv.cvtColor(img,cv.COLOR_BGR2GRAY)
   diffs.append(float(cv.absdiff(prev,img).mean()) if prev is not None else 0)
   if idx<len(rows):
    x,y=starts[idx],ends[idx]
    if k==x:
     steps=[];entry=dict(编号=idx+1,主题=rows[idx].get('主题') or rows[idx].get('镜头文字') or rows[idx].get('画面',''),起帧=x,止帧不含=y,帧数=y-x,切口色差=round(diffs[-1],2),切口排名='',最近瞬态偏移帧='',弧差百分比='',最小覆盖率='',运动中位数='',四相比='',复核='')
     data.append(entry)
     if idx and pk is not None:entry['最近瞬态偏移帧']=round(float(pk[np.argmin(abs(pk-x))]-x),2)
     if a.arc and idx:
      l,r=ef.fit(prev),ef.fit(img);examples.append(dict(frame=x,left=l,right=r))
      if l and r:
       u=np.linspace(-.9,.9,37)
       entry['弧差百分比']=round(float(abs(ef.yline(l,u)-ef.yline(r,u)).mean())*100,3)
       entry['最小覆盖率']=round(min(l['cover'],r['cover']),3)
    elif dis is not None:
     flow=dis.calc(last,grey,None);mag=np.linalg.norm(flow,axis=2);top=mag[mag>np.percentile(mag,90)]
     steps.append(float(top.mean()) if top.size else 0.)
    if k==y-1:
     if dis is not None:
      entry['复核']='样本短'
      if steps:entry['运动中位数']=round(float(np.median(steps)),3)
      if len(steps)>=8:
       s=np.array(steps);n=np.arange(1,len(s)+1)
       rr=np.array([q/max(.001,np.mean(np.r_[s[max(0,j-2):j],s[j+1:j+3]])) for j,q in enumerate(s)])
       ph=[round(float(np.median(rr[n%4==j])),3) for j in range(4)]
       entry['四相比']=' '.join(map(str,ph))
       entry['复核']='微动或静帧' if np.median(s)<.35 else ('短样本 ' if len(s)<16 else '')+('检查相位'+str(np.argmax(ph)) if max(ph)>1.35 else '未触发')
     idx+=1
   prev=img;last=grey
  if proc.wait()!=0:raise RuntimeError('解码失败')
 if len(diffs)!=ends[-1]:raise ValueError(f'视频实际{len(diffs)}帧，表尾{ends[-1]}')
 order=np.argsort(-np.asarray(diffs[1:]),kind='stable')+1
 ranks={int(x):i+1 for i,x in enumerate(order)}
 for e in data[1:]:e['切口排名']=ranks[e['起帧']]
 with (out/'切口.csv').open('w',encoding='utf-8-sig',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=data[0].keys());writer.writeheader();writer.writerows(data)
 if a.arc:(out/'两侧拟合.json').write_text(json.dumps(examples,ensure_ascii=False),encoding='utf8')
 b=[e for e in data if e['最小覆盖率']!='' and e['最小覆盖率']>=.6]
 summary=dict(帧数=len(diffs),帧率=fps,段数=len(data),切口数=len(data)-1,切口命中前N=len(set(starts[1:])&set(order[:len(data)-1])),瞬态一帧内=sum(abs(e['最近瞬态偏移帧'])<=1 for e in data[1:] if e['最近瞬态偏移帧']!='') if pk is not None else None,两侧覆盖六成切口=len(b) if a.arc else None,这些切口弧差中位数=float(np.median([e['弧差百分比'] for e in b])) if b else None,运动筛查=a.motion)
 (out/'实测.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(summary)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('movie','csv','out'):p.add_argument(k,type=Path)
 for k in ('arc','motion'):p.add_argument('--'+k,action='store_true')
 run(p.parse_args())