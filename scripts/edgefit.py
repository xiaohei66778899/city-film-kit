# Adapted from zahT3/china V9.15, analysis/linecheck.py. Copyright (c) 2026 zahT3. MIT, see LICENSE-zahT3.txt. Isolated numerical routines only.
import numpy as np,cv2 as cv
W,H=480,270
XS=np.arange(6,W-6,4);U=XS/(W-1)*2-1
def candidates(img):
    lab=cv.cvtColor(cv.GaussianBlur(img,(0,0),2).astype(np.float32)/255,cv.COLOR_BGR2Lab)
    g=np.zeros((H,W),np.float32);g[2:-2]=np.linalg.norm(lab[4:]-lab[:-4],axis=2)
    y0,y1=int(.30*H),int(.72*H);out=[]
    for j,x in enumerate(XS):
        col=g[y0:y1,x-1:x+2].mean(1)
        pk=[p for p in range(1,len(col)-1) if col[p]>=col[p-1] and col[p]>=col[p+1] and col[p]>3]
        for p in sorted(pk,key=lambda p:-col[p])[:3]:out.append((U[j],(y0+p)/H,float(col[p])))
    return np.array(out) if out else np.zeros((0,3))
def fit(img):
    rng=np.random.default_rng(0)
    P=candidates(img)
    if len(P)<10:return None
    u,y,s=P[:,0],P[:,1],P[:,2];best=None
    for _ in range(2500):
        i=rng.choice(len(P),3,replace=False)
        if len(set(np.round(u[i],3)))<3:continue
        a,b,c=np.polyfit(u[i],y[i],2)
        if a<-.02 or a>.6:continue
        uv=np.clip(-b/(2*a),-1,1) if a>1e-4 else 0.;yv=a*uv*uv+b*uv+c
        if not .38<=yv<=.64:continue
        r=np.abs(a*u*u+b*u+c-y);inl=r<3/H
        # one point per column at most
        sc=0;seen=set()
        for k in np.nonzero(inl)[0][np.argsort(-s[inl])]:
            if u[k] in seen:continue
            seen.add(u[k]);sc+=s[k]
        cover=len(seen)/len(XS)
        sc*=cover**.5
        if best is None or sc>best[0]:best=(sc,a,b,c,cover)
    if best is None:return None
    sc,a,b,c,cover=best
    m=np.abs(a*u*u+b*u+c-y)<3/H
    if m.sum()>=6:a,b,c=np.polyfit(u[m],y[m],2)
    uv=np.clip(-b/(2*a),-1,1) if a>1e-4 else 0.
    return dict(a=float(a),b=float(b),c=float(c),crest=float(a*uv*uv+b*uv+c),centre=float(c),vx=float((uv+1)/2),cover=float(cover))
def yline(f,u):return f['a']*u*u+f['b']*u+f['c']
