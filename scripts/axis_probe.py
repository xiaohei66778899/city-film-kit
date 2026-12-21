"""Measure local high-contrast vertical carriers. No identity or quality inference.
CSV uses zero-based [start,end) frame intervals. Coordinates are canvas fractions.
"""
import argparse,csv,subprocess as sp,json
from pathlib import Path
import numpy as np
def run(video,regions,out):
    with regions.open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    if not rows: raise ValueError("Please fill in the sampling regions.")
    width,height=640,360
    meta=json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(video)]))['streams'][0]
    if abs(meta['width']/meta['height']-16/9)>.01:raise ValueError('Use a 16:9 clip or adapt the raster.')
    data=[[] for _ in rows];counts=[0]*len(rows)
    with sp.Popen(['ffmpeg','-nostdin','-loglevel','error','-xerror','-i',str(video),'-map','0:v:0','-an','-vf','scale=640:360:flags=area','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-'],stdout=sp.PIPE) as proc:
        n=0
        while True:
            raw=proc.stdout.read(width*height*3)
            if not raw:break
            rgb=np.frombuffer(raw,np.uint8).reshape(height,width,3)
            for j,r in enumerate(rows):
                if not int(r['start'])<=n<int(r['end']):continue
                counts[j]+=1
                x,w,y0,y1=[float(r[k]) for k in ('center','halfwidth','top','bottom')]
                if not (0<=x-w<x+w<=1 and 0<=y0<y1<=1):raise ValueError('bad ROI')
                a,b=round((x-w)*width),round((x+w)*width)
                sub=rgb[round(y0*height):round(y1*height),a:b].astype('f')
                R,G,B=sub.transpose(2,0,1)
                score={'light':R*.213+G*.715+B*.072,'red':R-.5*(G+B),'dark':-(R*.213+G*.715+B*.072)}[r['mode']]
                peak=score.mean(0);base=np.median(peak);strength=peak.max()-base
                if strength<float(r['min_contrast']):continue
                weight=np.maximum(peak-base-strength*.52,0)**2
                pos=(np.average(np.arange(len(weight))+.5,weights=weight)+a)/width
                data[j].append((pos-x)*100)
            n+=1
        if proc.wait():raise RuntimeError('decode failed')
    stats=[]
    for i,r in enumerate(rows):
        if counts[i]!=int(r['end'])-int(r['start']):raise ValueError('outside available frames')
        s=np.asarray(data[i]);d=dict(name=r['name'],frames=counts[i],usable=len(s))
        if len(s):
            d.update(median_x_pct=round(100*float(r['center'])+float(np.median(s)),3),p90_abs_error_pct=round(float(np.percentile(abs(s),90)),3),drift_p95_p05_pct=round(float(np.percentile(s,95)-np.percentile(s,5)),3))
        stats.append(d)
    with out.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames='name frames usable median_x_pct p90_abs_error_pct drift_p95_p05_pct'.split());writer.writeheader();writer.writerows(stats)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for t in ('video','regions','out'):p.add_argument(t,type=Path)
    args=p.parse_args();run(args.video,args.regions,args.out)
