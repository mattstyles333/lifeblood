"""Jungle's inputs, all CC0 (docs/sources.md), downloaded and prepared into a new, empty folder.

    python3 -P tools/jungle_assets.py OUT
"""
import json, sys, urllib.request, zipfile
from pathlib import Path
import numpy as np
from PIL import Image

OUT = Path(sys.argv[1]).resolve()
OUT.mkdir(parents=True)


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'asset-fetch/1.0'}), timeout=300).read()


def save(url, rel):
    p = (OUT / rel).resolve()
    assert p.is_relative_to(OUT)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(get(url))


for a in ('anthurium_botany_01', 'calathea_orbifolia_01', 'moss_01', 'dead_tree_trunk_02', 'pachira_aquatica_01'):
    g = json.loads(get('https://api.polyhaven.com/files/' + a))['blend']['2k']['blend']
    save(g['url'], f'{a}/{a}.blend')
    for rel, i in g.get('include', {}).items():
        save(i['url'], f'{a}/{rel}')
save(json.loads(get('https://api.polyhaven.com/files/bark_willow'))['Diffuse']['2k']['jpg']['url'], 'bark_willow/Diffuse.jpg')
save('https://ambientcg.com/get?file=LeafSet010_2K-JPG.zip', 'LeafSet010/LeafSet010.zip')
with zipfile.ZipFile(OUT / 'LeafSet010/LeafSet010.zip') as z:
    for n in ('LeafSet010_2K-JPG_Color.jpg', 'LeafSet010_2K-JPG_Opacity.jpg'):
        (OUT / 'LeafSet010/x').mkdir(exist_ok=True)
        (OUT / 'LeafSet010/x' / n).write_bytes(z.read(n))


class ndimage:
    @staticmethod
    def label(a):
        sm=a[::4,::4]; lab=np.zeros(sm.shape,int); n=0
        for p in zip(*np.nonzero(sm)):
            if lab[p]: continue
            n+=1; st=[p]; lab[p]=n
            while st:
                y,x=st.pop()
                for q in ((y+1,x),(y-1,x),(y,x+1),(y,x-1)):
                    if 0<=q[0]<sm.shape[0] and 0<=q[1]<sm.shape[1] and sm[q] and not lab[q]: lab[q]=n; st.append(q)
        return np.repeat(np.repeat(lab,4,0),4,1),n
    @staticmethod
    def find_objects(lab):
        out=[]
        for i in range(1,lab.max()+1):
            ys,xs=np.nonzero(lab==i); out.append((slice(ys.min(),ys.max()+1),slice(xs.min(),xs.max()+1)))
        return out
import sys
# anthurium leaves lie along u (petiole left): straighten each into length x width, midrib in the middle
d=str(OUT/'anthurium_botany_01/textures/anthurium_botany_01_')+''
a=np.array(Image.open(d+'alpha_2k.png').convert('L'))>128
c=np.array(Image.open(d+'diff_2k.jpg').convert('RGB'))
lab,n=ndimage.label(a)
boxes=ndimage.find_objects(lab)
k=0
for i,b in enumerate(boxes):
    ys,xs=b; h,w=ys.stop-ys.start,xs.stop-xs.start
    m=lab[b]==i+1
    if m.sum()<40000: continue
    horiz=w>h
    im=c[b]; 
    if not horiz: im=im.transpose(1,0,2)[:, ::-1]; m=m.T[:, ::-1]
    H,W=m.shape
    out=np.zeros((512,1024,3),np.uint8)
    for x in range(1024):
        col=int(x/1023*(W-1)); r=np.nonzero(m[:,col])[0]
        if len(r)<2: r=np.array([H//2-1,H//2+1])
        ys_=np.linspace(r[0]+2,r[-1]-2,512).clip(0,H-1).astype(int)
        out[:,x]=im[ys_,col]
    Image.fromarray(out).save(OUT/f'strip{k}.png'); k+=1


# the leaves of LeafSet010 as (u0, v0, u1, v1)
m = np.array(Image.open(OUT / 'LeafSet010/x/LeafSet010_2K-JPG_Opacity.jpg').convert('L')) > 128
H, W = m.shape
lab, _ = ndimage.label(m)
cells = [(x.start / W, 1 - y.stop / H, x.stop / W, 1 - y.start / H) for y, x in ndimage.find_objects(lab)
         if (y.stop - y.start) * (x.stop - x.start) > 60000]
(OUT / 'cells.json').write_text(json.dumps(cells))
