"""The still Jungle is aiming at: the layers of jungle_scene.py with the light shaft and the time, at 1080 x 2340.

    python3 -P tools/jungle_still.py LAYERS OUT.png [HHMM]

Also prints the worst share of any figure that a front layer covers at rest, per place."""
import sys,numpy as np
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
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
# shaft from the gap: a fan of streaks
ox,oy=700.,-300.
ang=np.arctan2(xx-ox,yy-oy)
beam=np.exp(-((ang+0.16)/0.085)**2)+0.55*np.exp(-((ang+0.31)/0.035)**2)+0.35*np.exp(-((ang-0.02)/0.03)**2)
rays=0.75+0.5*value(ang*900,yy*0.02,17,2)
shaft=beam*rays*np.exp(-((yy-330)/600)**2)*smooth(1500,900,yy)
mist=value(xx,yy*2.2,190,3)*0.6+value(xx,yy*2,70,4)*0.4
c=load('far')[...,:3].copy()
c*=(1.0*smooth(1600,1000,yy))[...,None]
c+=(shaft*(0.7+0.6*mist))[...,None]*np.array([0.34,0.32,0.20])
c+=(smooth(1500,1000,yy)*smooth(500,1100,yy)*mist*0.028)[...,None]*np.array([0.6,0.85,0.6])
def layer(n):
    global c
    l=load(n)
    fade=smooth(1560,1290,yy)
    l[...,:3]*=fade[...,None]
    c=over(c,l)
c+=(shaft*mist*0.5)[...,None]*np.array([0.15,0.14,0.085])
for n in ('deep','mid_l','mid_r','mid_c'): layer(n)
c+=(shaft*mist*0.5)[...,None]*np.array([0.09,0.085,0.05])
# the time
font=ImageFont.truetype(str(Path(__file__).resolve().parents[3]/'next/src/main/assets/fonts/cast.ttf'),392)
font.set_variation_by_axes([700])
m=Image.new('L',(W,H),0); d=ImageDraw.Draw(m)
TEXT=sys.argv[3] if len(sys.argv)>3 else '1405'
for ch,x in zip(TEXT,(178,372,708,902)):
    d.text((x,710),ch,255,font,anchor='ms')
for y in (520,670): d.ellipse((540-30,y-30,540+30,y+30),fill=255)
a=np.asarray(m,np.float32)/255
tone=np.array([0.90,0.84,0.66])*(1.0-0.20*smooth(430,730,yy))[...,None]
tone=tone*(0.975+0.05*value(xx,yy,47,6))[...,None]
tone=tone+(shaft*0.16)[...,None]
c=c*(1-a[...,None])+np.clip(tone,0,1)*a[...,None]
FRONT=('top_c','creeper','top_l','top_r','right','branch','fern','low_l','left')
clear=np.ones((H,W),np.float32)
for n in FRONT: clear*=1-load(n)[...,3]*smooth(1560,1290,yy)
for place,x in enumerate((178,372,708,902)):
    worst=(0.0,0)
    for n in range(10):
        g=Image.new('L',(W,H),0); ImageDraw.Draw(g).text((x,710),str(n),255,font,anchor='ms')
        g=np.asarray(g,np.float32)/255
        worst=max(worst,(float((g*(1-clear)).sum()/g.sum()),n))
    print(f'place {place+1}: worst figure {worst[1]} covered {worst[0]:.1%}')
for n in FRONT: layer(n)
c+=(shaft*mist*0.35)[...,None]*np.array([0.06,0.058,0.036])
c=np.clip(c,0,1)
Image.fromarray((c*255+0.5).astype(np.uint8)).save(out)
