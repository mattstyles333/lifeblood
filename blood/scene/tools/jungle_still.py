"""The still Jungle is aiming at: the layers of jungle_scene.py with the light shaft and the time, at 1080 x 2340.

    python3 -P tools/jungle_still.py LAYERS OUT.png [HHMM]

Also prints the worst share of any figure that a front layer covers at rest, per place."""
import sys,numpy as np
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
D,out=sys.argv[1],sys.argv[2]
W,H=1080,2340
def load(n):
    return np.asarray(Image.open(f'{D}/{n}.png').convert('RGBA').resize((W,H),Image.LANCZOS),np.float32)/255
def over(c,l): a=l[...,3:]; return l[...,:3]*a+c*(1-a)
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
def smooth(a,b,x):
    t=np.clip((x-a)/(b-a),0,1); return t*t*(3-2*t)
def value(x,y,s,seed=0):
    r=np.random.default_rng(seed).random((64,64)).astype(np.float32)
    X,Y=x/s,y/s; i,j=np.floor(X).astype(int),np.floor(Y).astype(int); fx,fy=X-i,Y-j
    fx=fx*fx*(3-2*fx); fy=fy*fy*(3-2*fy)
    g=lambda a,b:r[b%64,a%64]
    return (g(i,j)*(1-fx)+g(i+1,j)*fx)*(1-fy)+(g(i,j+1)*(1-fx)+g(i+1,j+1)*fx)*fy
mist=value(xx,yy*2.2,190,3)*0.6+value(xx,yy*2,70,4)*0.4
shaft=np.clip(load('shaft')[...,:3]*1.4,0,1)*(smooth(1500,950,yy)*(0.72+0.55*value(np.arctan2(xx-800,yy+600)*900,yy*0.03,23,2)))[...,None]
def screen(c,l): return 1-(1-np.clip(c,0,1))*(1-np.clip(l,0,1))
# only the gap overhead stays bright: the far blobs elsewhere drop to a third
gap=np.exp(-(((xx-560)/230)**2+((yy-40)/330)**2))
c=load('far')[...,:3].copy()
c*=((0.33+0.95*gap)*smooth(1600,1000,yy))[...,None]
c=screen(c,shaft*0.62)
c+=(smooth(1500,1000,yy)*smooth(500,1100,yy)*mist*0.018)[...,None]*np.array([0.6,0.85,0.6])
def layer(n):
    global c
    l=load(n)
    fade=smooth(1560,1290,yy)
    l[...,:3]*=fade[...,None]
    c=over(c,l)
for n in ('deep','mid_l','mid_r','mid_c'): layer(n)
c=screen(c,shaft*(0.16+0.22*mist)[...,None])
# the time: drawn four times larger and brought down, so no edge is stepped
font=ImageFont.truetype(str(Path(__file__).resolve().parents[3]/'next/src/main/assets/fonts/cast.ttf'),368*4)
font.set_variation_by_axes([700])
TEXT=sys.argv[3] if len(sys.argv)>3 else '1405'
PLACES=(166,362,718,924)
def figures(text, places):
    m=Image.new('L',(W*4,H*4),0); d=ImageDraw.Draw(m)
    for ch,x in zip(text,places): d.text((x*4,710*4),ch,255,font,anchor='ms')
    return m
m=figures(TEXT,PLACES); d=ImageDraw.Draw(m)
for y in (526,660): d.ellipse(((540-27)*4,(y-27)*4,(540+27)*4,(y+27)*4),fill=255)
a=np.asarray(m.resize((W,H),Image.LANCZOS),np.float32)/255
FRONT=('creeper','hang','top_l','top_r','branch','low_l','fern','left')
# soft shadows of the near leaves lie on the figures, and the light across them is not even
near=Image.fromarray((np.clip(sum(load(n)[...,3] for n in ('creeper','hang','top_l','top_r','fern')),0,1)*255).astype(np.uint8))
shade=np.asarray(near.filter(ImageFilter.GaussianBlur(11)).transform((W,H),Image.AFFINE,(1,0,-14,0,1,-24)),np.float32)/255
tone=np.array([0.88,0.82,0.64])*(1.0-0.24*smooth(430,730,yy))[...,None]
tone=tone*(0.90+0.16*value(xx,yy,230,6)+0.05*value(xx,yy,37,8))[...,None]*(1-0.42*shade)[...,None]
tone=screen(tone,shaft*0.3)
c=c*(1-a[...,None])+np.clip(tone,0,1)*a[...,None]
clear=np.ones((H,W),np.float32)
for n in FRONT: clear*=1-load(n)[...,3]*smooth(1560,1290,yy)
for place,x in enumerate(PLACES):
    worst=(0.0,0)
    for n in range(10):
        g=np.asarray(figures(str(n),(x,)).resize((W,H),Image.BOX),np.float32)/255
        worst=max(worst,(float((g*(1-clear)).sum()/g.sum()),n))
    print(f'place {place+1}: worst figure {worst[1]} covered {worst[0]:.1%}')
for n in FRONT: layer(n)
c=screen(c,shaft*(0.05+0.08*mist)[...,None])
# the screen's own black: the dimmest murk goes to true zero
c=np.clip((c-0.037)/(1-0.037),0,1)
o=(c*255+0.5).astype(np.uint8)
print(f'true black {float((o.max(-1)==0).mean()):.1%}')
Image.fromarray(o).save(out)
