"""Add art-directed transparent titles to a render_cut plan, plus editable SRT."""
import argparse
import csv
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from fontTools.ttLib import TTFont

def clock(n, fps):
    ms = round(n * 1000 / fps)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'

def main(plan, font, tag):
    if not tag.isascii() or not tag.isalnum():
        raise ValueError('版本号只用英文字母和数字')
    base = plan.resolve().parent
    data = json.loads(plan.read_text(encoding='utf-8-sig'))
    folder = base / ('titles_' + tag)
    out = base / ('cut_' + tag + '.json')
    if out.exists() or folder.exists() or data.get('overlays'):
        raise ValueError('使用尚未叠字的源计划与新版本号')
    w, h, fps = map(data.get, ['width','height','fps'])
    with (base / '字版.csv').open(encoding='utf-8-sig',newline='') as f:
        rows = list(csv.DictReader(f))
    shots = {r['id']:r for r in data['shots']}
    if len(shots)!=len(data['shots']) or len(rows)!=len(shots) or set(r['镜号'] for r in rows)!=set(shots):
        raise ValueError('每镜一行，核对镜号')
    with TTFont(str(font)) as tf:
        chars = tf.getBestCmap()
    folder.mkdir()
    subs = []
    data['overlays'] = []
    for row in sorted(rows,key=lambda r:shots[r['镜号']]['from_frame']):
        label = row['文字'].strip()
        if not label and row['留白原因'].strip():
            continue
        if not label or any(ord(ch) not in chars for ch in label):
            raise ValueError('缺字或空标题 '+row['镜号'])
        shot = shots[row['镜号']]
        a,b = shot['from_frame'],shot['to_frame']
        start = a + int(row['入延帧'] or 0)
        end = b - int(row['出提前帧'] or 0)
        if not a<=start<end<=b or end-start<4:
            raise ValueError('字幕超出镜头或过短')
        x,y = round(float(row['中心X'])*w),round(float(row['中心Y'])*h)
        size = round(float(row['字高'])*h)
        if not 0.025*h<=size<=0.32*h or len(label)>30:
            raise ValueError('检查字高比例与字数')
        face = ImageFont.truetype(str(font),size)
        mask = Image.new('L',(w,h))
        pen = ImageDraw.Draw(mask)
        left,top,right,bottom = pen.textbbox((0,0),label,font=face)
        dx,dy = x-(left+right)//2,y-(top+bottom)//2
        if min((dx+left)/w,(dy+top)/h,1-(dx+right)/w,1-(dy+bottom)/h)<.05:
            raise ValueError('文字侵入5%安全边 '+label)
        pen.text((dx,dy),label,font=face,fill=255)
        card = Image.new('RGBA',(w,h),(15,10,7,0))
        card.putalpha(mask.filter(ImageFilter.GaussianBlur(size*.062)).point(lambda q:min(185,q*2)))
        card.paste('#fff1d1',(0,0,w,h),mask)
        file = folder/f'{len(subs)+1:03}.png'
        card.save(file)
        subs.append(f'{len(subs)+1}\n{clock(start,fps)} --> {clock(end,fps)}\n{label}\n\n')
        data['overlays'].append(dict(source=file.relative_to(base).as_posix(),start_s=start/fps,
                                    end_s=end/fps,fade_s=min(.10,(end-start)/fps/3)))
    (folder/'captions.srt').write_text(''.join(subs),encoding='utf-8-sig')
    with out.open('x',encoding='utf8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2)

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('font',type=Path)
    p.add_argument('tag')
    a=p.parse_args()
    main(a.plan,a.font,a.tag)
