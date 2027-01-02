#!/usr/bin/env python3
"""Rebuild the original social-preview artwork (not required by site/build.py)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math,random
ROOT=Path(__file__).resolve().parent/'assets';S=2;W,H=1200*S,630*S
ROSE='#F43F5E';VIOLET='#8B5CF6';INK='#F6F1F1';MUTED='#B6ADB6';MONO='/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf';MONOB='/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf';CJK='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc';CJKB='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
local={
'zh-CN':('启明','炼峰','一个原生程序，两种开发能力。','项目接续  /  审计重复工作  /  真实验证',2),
'zh-TW':('啟明','煉峰','一個原生程序，兩種開發能力。','專案接續  /  審計重複工作  /  真實驗證',3),
'en':('QIMING','REFORGE','One native CLI. Two development tools.','Resume work  /  Audit repetition  /  Verify results',0),
'ja':('啓明','煉峰','一つのネイティブ CLI。二つの開発能力。','作業継続  /  重複監査  /  実測検証',0),
}
base=Image.new('RGB',(W,H));pixels=base.load();rng=random.Random(1200630)
for y in range(H):
 for x in range(W):
  x0=x/S;y0=y/S
  a=math.exp(-((x0-160)**2/200000+(y0-190)**2/100000));b=math.exp(-((x0-1020)**2/230000+(y0-450)**2/125000));n=rng.randrange(-3,4)
  pixels[x,y]=(max(0,int(14+17*a+6*b+n)),max(0,int(11+3*a+2*b+n)),max(0,int(15+5*a+16*b+n)))
def f(sz,eng=False,bold=False,i=0):
 return ImageFont.truetype(MONOB if eng and bold else MONO if eng else CJKB if bold else CJK,int(sz*S),index=0 if eng else i)
def text(draw,x,y,s,sz,col=INK,eng=False,bold=False,i=0):
 draw.text((int(x*S),int(y*S)),s,font=f(sz,eng,bold,i),fill=col)
def line(draw,x1,y1,x2,y2,color='#3F333F',width=1):draw.line((int(x1*S),int(y1*S),int(x2*S),int(y2*S)),fill=color,width=width*S)
def drop(draw,x,y,z,color):
 draw.ellipse((int(x*S),int((y+z*.4)*S),int((x+z*.68)*S),int((y+z)*S)),fill=color)
 draw.polygon([(int((x+z*.34)*S),int(y*S)),(int(x*S),int((y+z*.67)*S)),(int((x+z*.68)*S),int((y+z*.67)*S))],fill=color)
for locale,(q,r,lead,desc,idx) in local.items():
 im=base.copy();d=ImageDraw.Draw(im);line(d,64,74,1136,74);text(d,64,36,'BLOOD NATIVE / OPEN SOURCE',19,MUTED,True);text(d,904,36,'FIELD EVIDENCE',19,MUTED,True)
 if locale=='en':
  drop(d,67,130,94,ROSE);text(d,143,140,q,65,ROSE,True,True);text(d,440,143,'+',56,MUTED,True);drop(d,503,130,94,VIOLET);text(d,579,140,r,65,VIOLET,True,True)
 else:
  drop(d,67,130,124,ROSE);text(d,172,133,q,88,ROSE,False,True,idx);text(d,385,151,'+',52,MUTED,True);drop(d,458,130,124,VIOLET);text(d,563,133,r,88,VIOLET,False,True,idx)
 line(d,67,290,1132,290,'#4F3B4A',2)
 text(d,65,326,lead,32 if locale=='en' else 36,INK,locale=='en',True,idx)
 text(d,66,412,desc,21 if locale=='en' else 26,MUTED,locale=='en',False,idx)
 line(d,64,526,1136,526);text(d,67,553,'qiming.dashen.wang',25,INK,True,True);text(d,872,558,'QIMING × REFORGE',19,MUTED,True)
 im.resize((1200,630),Image.Resampling.LANCZOS).save(ROOT/f'share-{locale}.png',optimize=True)
