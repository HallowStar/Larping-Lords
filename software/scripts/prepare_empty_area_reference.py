"""Prepare reproducible reference fixtures; does not alter app code or call an API."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
import json, hashlib, subprocess
root=Path(__file__).resolve().parents[1]
out=root/'outputs/empty-area-reference'
roi=(535,255,615,315)
raw=subprocess.check_output(['ffmpeg','-hide_banner','-loglevel','error','-i',str(out/'vtest.avi'),'-vf','crop=80:60:535:255,fps=5,scale=160:120','-frames:v','200','-f','rawvideo','-pix_fmt','rgba','-'])
stride=160*120*4
frames=[Image.frombytes('RGBA',(160,120),raw[i:i+stride]) for i in range(0,len(raw),stride)]
(out/'reference-crop.rgba').write_bytes(b''.join(im.tobytes() for im in frames))
sheet=Image.new('RGB',(640,290),'white'); d=ImageDraw.Draw(sheet)
for k,i in enumerate([0,10,25,40,60,90,130,190]):
    sheet.paste(frames[i].convert('RGB'),((k%4)*160,(k//4)*145));d.text(((k%4)*160+4,(k//4)*145+122),f'{i/5:.1f}s',fill='black')
sheet.save(out/'reference-crops.jpg')
# Use a real pavement crop as a fixed background. Waste foreground is a cropped
# real can photograph, composited intentionally. This is synthetic, not a real deposit.
bg=frames[0].convert('RGB'); can=Image.open(root/'samples/vision/04.jpg').convert('RGB').crop((210,65,490,350)).resize((44,58))
def item(x=60,y=32,base=bg,size=(44,58)):
    im=base.copy();im.paste(can.resize(size),(x,y));return im
fixtures={'empty':bg,'can':item(),'can_left':item(35),'can_right':item(85),
 'brightness':bg.point(lambda x:min(255,x+25)),
 'shadow':bg.copy(),'camera_shift':bg.transform(bg.size,Image.Transform.AFFINE,(1,0,8,0,1,5)),
 'tiny':item(size=(10,12)),'low_contrast':bg.copy()}
d=ImageDraw.Draw(fixtures['shadow']);d.rectangle((45,30,100,90),fill=(95,95,95))
# An illustrative low-contrast patch; no claim this is a real waste item.
for y in range(32,90):
    for x in range(60,104):
        rgb=bg.getpixel((x,y));fixtures['low_contrast'].putpixel((x,y),tuple(min(255,c+8) for c in rgb))
for name,im in fixtures.items():
    im.convert('RGBA').save(out/f'{name}.png');(out/f'{name}.rgba').write_bytes(im.convert('RGBA').tobytes())
meta={'reference_url':'https://github.com/opencv/opencv/blob/4.x/samples/data/vtest.avi',
 'tutorial':'https://docs.opencv.org/4.x/d1/dc5/tutorial_background_subtraction.html',
 'reference_sha256':hashlib.sha256((out/'vtest.avi').read_bytes()).hexdigest(),
 'roi_xyxy':roi,'analysis_size':[160,120],'fps':5,'natural_frames':len(frames),
 'calibration':'First inspected pavement ROI repeated for stable calibration; this prefix is synthetic.',
 'fixtures':'Real pavement background + rectangular crop of existing TrashNet can photo. Synthetic compositing, not real camera arrivals. Shadow/low-contrast are illustrative patches.'}
(out/'provenance.json').write_text(json.dumps(meta,indent=2))

print('Prepared',len(frames),'reference video crops and',len(fixtures),'controlled fixtures.')
