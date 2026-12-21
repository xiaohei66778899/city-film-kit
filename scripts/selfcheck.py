"""No network or paid tools. Run from a checkout with Python 3.11+."""
import csv,json,subprocess as sp,sys,tempfile,ast
from pathlib import Path
D=Path(__file__).resolve().parents[1]
def call(*args,fail=False):
    ret=sp.run([sys.executable,'-B','-X','utf8',D/'scripts'/args[0],*args[1:]],capture_output=True)
    if (ret.returncode!=0)!=fail:
        raise RuntimeError(ret.stderr.decode(errors='replace'))
    return ret.stderr.decode(errors='replace')
def main():
    for f in (D/'scripts').glob('*.py'):
        ast.parse(f.read_text(encoding='utf-8-sig'))
    for n,count,end in [('sanmenxia',30,780),('henan',14,1050),('china',15,1105)]:
        with (D/'examples'/(n+'.csv')).open(encoding='utf-8-sig') as f:
            rows=list(csv.DictReader(f))
        assert len(rows)==count and len({x['镜号'] for x in rows})==count
        stop=0
        for row in rows:
            assert int(row['成片起帧'])==stop<int(row['成片止帧']) and row['主题']
            stop=int(row['成片止帧'])
        assert stop==end
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'新城'
        call('city.py','init',root,'新城')
        call('city.py','init',root,'新城',fail=True)
        call('city.py','plan',root,'missing.wav','cut.json',fail=True)
        p=root/'剪辑表.csv'
        with p.open('a',encoding='utf-8') as f:
            f.write('\nS01,晨光,0,30,0,../outside.mp4,,已核,待核\n')
        (root.parent/'outside.mp4').touch()
        assert '请使用视频片段' in call('city.py','plan',root,'missing.wav','cut.json',fail=True)
        call('make_guide.py','--shape','arc','-o',root/'线')
        assert any((root/'线').glob('*.png'))
    print('OK · 3 timelines / 59 shots / new project / refusal cases / guide')
if __name__=='__main__':
    main()
