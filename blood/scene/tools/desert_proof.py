"""Desert's still, composed offline as the shader is meant to compose it.

    BAKE=dir python3 tools/desert_proof.py OUT.png 1405   (figures; _ for an empty place)

Needs numpy and Pillow, and the bake of desert_dune.py and desert_stones.py."""
import os
from pathlib import Path
import sys, numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desert_scene as S
B=os.environ.get('BAKE','/tmp/opencode/desert/bake')
def load(n): return np.load(f'{B}/dune_{n}.npy')
e=load('evening'); a=load('ambient')
h,w=e.shape[:2]
sun=e[...,0]; amb=a[...,0]; cov=a[...,3]
print('sun pct',np.percentile(sun[cov>0.9],[5,50,90,99]),'amb',np.percentile(amb[cov>0.9],[5,50,90]))
def ramp(x,stops):
    xs=[s[0] for s in stops]
    return np.stack([np.interp(x,xs,[s[1][i] for s in stops]) for i in range(3)],-1)
k=1.0
FIG=(sys.argv[2] if len(sys.argv)>2 else '__0_').replace('_',' ').ljust(4)
FIG=[c.strip() for c in FIG]
L=sun*k*1.25
lit=ramp(L,[(0,(0,0,0)),(0.02,(30,9,2)),(0.06,(92,31,7)),(0.13,(176,74,18)),(0.22,(232,126,40)),(0.4,(255,180,96))])
rows=np.arange(h)/h*(S.BOTTOM-S.TOP)+S.TOP
away=np.clip((rows-S.HORIZON)/1100,0,1)
lit=lit*np.interp(rows,[950,1150,1650],[1,0.92,0.55])[:,None,None]
gs=np.random.default_rng(9).random((64,64))
def up_(n,m): return np.array(Image.fromarray((gs[:n,:m]*255).astype(np.uint8)).resize((w,h),Image.BICUBIC))/255-0.5
lit=lit*(1+0.26*up_(14,6)+0.14*up_(40,20))[...,None]
lit=lit*np.interp(rows,[900,1000,1200],[0.80,0.82,0.78])[:,None,None]
col=lit+ (amb[...,None])*np.array((9,4.5,3.5))*1.0
haze=np.clip(1-(rows-700)/350,0,1)[:,None,None]*0.45
col=col*(1-haze)+haze*np.array((66,34,24))
sky_stops=[(0,(5,5,8)),(430/2340,(16,11,13)),(600/2340,(58,32,24)),(720/2340,(112,58,30)),(1,(120,60,30))]
full=np.zeros((S.H,S.W,3))
v=np.arange(S.H)/S.H
full[:]=ramp(v,sky_stops)[:,None,:]
full[S.BOTTOM:]=0
im=np.array(Image.fromarray(np.clip(cov*255,0,255).astype(np.uint8)).resize((S.W,S.BOTTOM-S.TOP)))/255
from PIL import ImageFilter as IF_
col=np.array(Image.fromarray(np.clip(col,0,255).astype(np.uint8)).filter(IF_.GaussianBlur(0.55)).resize((S.W,S.BOTTOM-S.TOP),Image.LANCZOS)).astype(float)
full[S.TOP:S.BOTTOM]=full[S.TOP:S.BOTTOM]*(1-im[...,None])+col*im[...,None]
yy,xx=np.mgrid[0:S.H,0:S.W].astype(np.float32)
rng=np.random.default_rng(1)
def vn(sx,sy,seed):
    g=np.random.default_rng(seed).random((200,200))
    X=xx/sx%199; Y=yy/sy%199; i=X.astype(int); j=Y.astype(int); fx=X-i; fy=Y-j
    return (g[j,i]*(1-fx)+g[j,(i+1)%200]*fx)*(1-fy)+(g[(j+1)%200,i]*(1-fx)+g[(j+1)%200,(i+1)%200]*fx)*fy
# the veil of blown sand: it leaves the far crest and drifts up and away to the left, lit from behind
from desert_dune_far import FAR
cx=np.array([a for a,_,_ in FAR]); cr=np.array([r for _,r,_ in FAR])
k_=np.hanning(161); k_/=k_.sum()
xs=np.arange(-600,1700); line=np.convolve(np.pad(np.interp(xs,cx,cr),80,mode='edge'),k_,'valid')
crest=np.interp(xx,xs,line)
up=crest-yy
def warped(sx,sy,seed,slope):
    g=np.random.default_rng(seed).random((256,256))
    X=(xx/sx)%255; Y=((up+slope*xx)/sy)%255
    i=X.astype(int); j=Y.astype(int); fx=X-i; fy=Y-j
    return (g[j,i]*(1-fx)+g[j,(i+1)&255]*fx)*(1-fy)+(g[(j+1)&255,i]*(1-fx)+g[(j+1)&255,(i+1)&255]*fx)*fy
st=warped(190,26,3,0.25)*0.55+warped(70,9,4,0.3)*0.3+warped(22,4,5,0.35)*0.15
puff=warped(120,80,6,0.1)
tall=9+58*puff**2
veil=np.where(up>0,np.exp(-up/tall),np.exp(up/14))*np.clip(st*2.8-0.75,0,1.5)*np.exp(-((xx-260)/470)**2)
dust=np.exp(-((yy-880)/130)**2)*(0.5+puff)*np.exp(-((xx-420)/600)**2)
full+=(np.exp(-((up+2)/3.5)**2)*np.clip((620-xx)/300,0,1)*0.8)[...,None]*np.array((200,100,36))
full+=veil[...,None]*np.array((235,128,48))*1.0+dust[...,None]*np.array((62,29,11))
# the figures' long shadows on the sand
sx,sy,sz=S.SHADOW_SUNS['evening']
gy=S.CAM_Z*S.FOCAL/np.maximum(yy-S.HORIZON,1); gx=(xx-S.W/2)*gy/S.FOCAL
dist=S.FIGURE_AWAY-gy; t_=dist/sy
shade=np.zeros((S.H,S.W))
ppu=S.FOCAL/S.FIGURE_AWAY
FIGN=(sys.argv[2] if len(sys.argv)>2 else '__0_').replace('_',' ').ljust(4)
for i,n in enumerate(FIGN):
    if n==' ': continue
    al=Image.fromarray((np.load(f'{B}/stone_{n}_evening.npy')[...,3]*255).clip(0,255).astype(np.uint8))
    from PIL import ImageFilter
    lv=[np.array(al.filter(ImageFilter.GaussianBlur(r)))/255 for r in (1,4,9)]
    hx=gx+sx*t_; hz=sz*t_
    u=(hx*ppu+S.W/2-S.SLOTS[i]+S.SPRITE_W/2); v_=S.SPRITE_FOOT-hz*ppu
    ok=(dist>0)&(u>=0)&(u<S.SPRITE_W-1)&(v_>=0)&(v_<S.SPRITE_H-1)
    soft=np.clip(t_/6*2,0,1.999)
    ui,vi=u[ok].astype(int),v_[ok].astype(int); so=soft[ok]; lo=so.astype(int); f_=so-lo
    st_=np.stack([l[vi,ui] for l in lv])
    q=np.arange(len(ui))
    val=st_[lo,q]*(1-f_)+st_[lo+1,q]*f_
    s_=np.zeros((S.H,S.W)); s_[ok]=val*np.clip(1.1-t_[ok]/11,0,1)
    shade=np.maximum(shade,s_)
cover=np.zeros((S.H,S.W)); cover[S.TOP:S.BOTTOM]=im
full*=1-(0.74*shade*cover*np.clip((yy-915)/14,0,1))[...,None]
Image.fromarray(np.clip(full,0,255).astype(np.uint8)).save(sys.argv[1])

# stones
import glob
SUN=np.array((255,166,96))/255.; SKY=np.array((120,110,130))/255.
im_full=full
def stone(n,cx,footrow):
    def l(p): return np.load(f'{B}/stone_{n}_{p}.npy')
    s=l('evening'); am=l('ambient')
    cov=s[...,3:]
    lin=s[...,:3]**1.25*SUN*0.95 + am[...,:3]*SKY*0.09
    srgb=np.where(lin<0.0031,lin*12.92,1.055*np.maximum(lin,0.0031)**(1/2.4)-0.055)*255
    x0=int(cx-S.SPRITE_W/2); y0=int(footrow-S.SPRITE_FOOT)
    hh,ww=s.shape[:2]
    # sand cuts the foot
    xs=np.arange(ww); r_=np.random.default_rng(int(cx))
    def vnoise(step): return np.interp(xs,np.arange(0,ww+step,step),r_.random(len(range(0,ww+step,step))))-0.5
    a_=s[...,3]>0.5
    cols=np.where(a_[S.SPRITE_FOOT-30])[0]
    lo_,hi_=(cols.min(),cols.max()) if len(cols) else (ww//3,2*ww//3)
    mid,half=(lo_+hi_)/2,(hi_-lo_)/2+4
    # sand banked against the foot: higher where the wind left it, on the left
    bank=np.clip(1-((xs-mid)/(half*1.25))**2,0,1)
    line=S.SPRITE_FOOT+2-bank*(16+12*np.clip((mid-xs)/half,-0.5,1))+9*vnoise(37)+4*vnoise(11)+1.5*vnoise(3)
    yy=np.arange(hh)[:,None]
    near=np.clip((line[None,:]-yy)/22,0,1)          # the stone darkens where it meets the sand
    srgb=srgb*(0.5+0.5*near)[...,None]
    cov=cov*np.clip((line[None,:]-yy)/5+0.5,0,1)[...,None]
    d=im_full[y0:y0+hh,x0:x0+ww]; d[:]=d*(1-cov)+np.clip(srgb,0,255)*cov
ground_row=lambda: S.HORIZON+S.CAM_Z*S.FOCAL/S.FIGURE_AWAY
if all(FIG):
    for n in 'ab': stone(n,S.COLON,ground_row()+16)
for i,n in enumerate(FIG):
    if n:
        stone(n,S.SLOTS[i],ground_row()+16)
        cx=S.SLOTS[i]; base=ground_row()+12
        x0,x1,y0,y1=max(cx-170,0),min(cx+170,S.W),int(base)-60,int(base)+22
        gx_,gy_=np.meshgrid(np.arange(x0,x1),np.arange(y0,y1))
        u_=(gx_-cx)/125.0
        r_=np.random.default_rng(cx); nz=np.interp(gx_,np.arange(x0,x1+24,24),r_.random(len(range(x0,x1+24,24))))-0.5
        top=base+4-np.clip(1-u_**2,0,1)**1.6*(30+13*np.clip(-u_*2,-0.6,1))-6*nz
        m=np.clip((gy_-top)/3+0.5,0,1)*np.clip((base+14-gy_)/14,0,1)*np.clip((1-np.abs(u_))*5,0,1)
        # the sand of the slope just in front, with its grain and ripples, lifted into the drift
        src=im_full[y0+120:y1+120,x0:x1].copy()
        tone=np.interp(u_,[-1,-0.35,0.1,0.7,1],[1.0,1.22,0.85,0.55,0.9])
        m=m*np.clip((src.sum(-1)-30)/60,0,1)
        d=im_full[y0:y1,x0:x1]; d[:]=d*(1-m[...,None])+np.clip(src*tone[...,None],0,255)*m[...,None]
Image.fromarray(np.clip(im_full,0,255).astype(np.uint8)).save(sys.argv[1])
