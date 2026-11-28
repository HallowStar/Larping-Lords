"""Render recorded detector evidence, with synthetic/real sources distinguished."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import json,html
root=Path(__file__).resolve().parents[1]; p=root/'outputs/empty-area-reference'
r=json.loads((p/'results.json').read_text()); meta=json.loads((p/'provenance.json').read_text())
mask=Image.frombytes('RGBA',(160,120),(p/'mask.rgba').read_bytes());mask.save(p/'mask.png')
font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',20)
small=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',16)
sheet=Image.new('RGB',(1080,660),'#f4f7f5');d=ImageDraw.Draw(sheet)
d.text((24,16),'Empty-area comparison: actual app detector',font=font,fill='#203b30')
d.text((24,48),'Controlled composites on a real pavement crop. These are not real tray photographs.',font=small,fill='#496354')
for i,(file,title,note) in enumerate([
 ('empty','Saved empty view','0% changed: no capture'),('can','Can photo added',f"{r['metrics']['can']['fraction']*100:.1f}% changed: one capture at 1.6s"),('mask','Detected change mask','White pixels differ from the empty view'),
 ('tiny','Tiny can crop',f"{r['metrics']['tiny']['fraction']*100:.1f}% changed: missed at Normal setting"),('shadow','Simulated local shadow',f"{r['metrics']['shadow']['fraction']*100:.1f}% changed: false capture"),('camera_shift','Background shifted',f"{r['metrics']['camera_shift']['fraction']*100:.1f}% changed: false capture")]):
 x=24+(i%3)*352;y=90+(i//3)*280
 im=Image.open(p/f'{file}.png').convert('RGB').resize((320,240))
 sheet.paste(im,(x,y));d.text((x,y+242),title,font=small,fill='#203b30');d.text((x,y+263),note,font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',13),fill='#496354')
sheet.save(p/'comparison.png')
rows=''.join('<tr><td>'+html.escape(row['name'])+'</td><td>'+str(row['expectedCaptures'])+'</td><td>'+str(len(row['captures']))+'</td><td>'+f"{row['maxAreaChanged']*100:.1f}%"+'</td><td>'+('Matched this test' if row['matched'] else 'Limitation observed')+'</td></tr>' for row in r['cases'])
page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Empty-area comparison tests</title><style>body{font:16px/1.65 system-ui;max-width:1100px;margin:40px auto;padding:0 20px;color:#203b30;background:#f7f9f8}h1{line-height:1.2}img{max-width:100%;height:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;border-bottom:1px solid #cddbd2;padding:10px}.scroll{overflow:auto}a{color:#076d77}code{font-size:13px}</style>
<h1>Does empty-area comparison work?</h1><p><strong>Basic flow works in these controlled tests. Tiny/low-contrast objects, shadows and camera movement remain weaknesses.</strong> This is development evidence, not a measurement of final tray accuracy. No app detector code or settings were changed for these tests. No AI API calls were made.</p>
<img src="comparison.png" alt="Empty pavement compared with a can composite, difference mask, and failure cases">
<h2>Exact app detector: nine controlled cases</h2><p>The empty background is a real pavement crop from OpenCV’s reference video. The can is a rectangular crop of the existing TrashNet photo, composited onto it; shadows and subtle changes are illustrative patches. Compositing can create easy-to-detect edges. These are intentionally controlled fixtures, not authentic item-drop sequences or a held-out benchmark.</p>
<div class="scroll"><table><thead><tr><th>Test</th><th>Ideal captures</th><th>Observed</th><th>Max area changed</th><th>Outcome</th></tr></thead><tbody>'''+rows+'''</tbody></table></div>
<p>The settled can captured at 1.6 seconds after arrival at 5 fps (1.4-second stillness timer plus initial movement sampling). A moving can waited until settling; it did not trigger a capture during the initial four seconds of movement. A stationary item was not resent, and removal allowed a second capture.</p>
<h2>Real reference video: 40 seconds</h2><p>OpenCV’s <a href="https://github.com/opencv/opencv/blob/4.x/samples/data/vtest.avi">vtest.avi</a> is used by its <a href="https://docs.opencv.org/4.x/d1/dc5/tutorial_background_subtraction.html">background-subtraction tutorial</a>. We replayed 200 real frames at 5 fps through a visually inspected pavement region. The initial empty crop was repeated for a synthetic calibration prefix. This tests scene change, not trash classification.</p>
<img src="reference-crops.jpg" alt="Real reference video inspection-area crops at eight times">
<p>Observed states: <strong>51 ready, 147 moving, 2 settling; zero captures</strong>. Pedestrians mostly kept moving. These state counts are descriptive; no ground-truth object annotations were used and no precision/recall or accuracy is claimed.</p>
<h2>What this means for your setup</h2><ul><li>Use a fixed camera, steady light and a genuinely empty reference from that same camera view.</li><li>Do not use an unrelated internet picture as your app’s empty reference. Perspective, background and lighting must match the live feed.</li><li>Make the outlined area small enough for the item to occupy a noticeable portion. Normal requires at least 2.5% changed pixels with sufficient colour difference.</li><li>A still hand or a shadow can look like an item to this pixel detector. Tuas identification and physical hand interlocks are separate.</li><li>Real mounted-tray empty/item sequences are still required before claiming reliable operation. Until then, manual capture remains useful.</li></ul>
<p><a href="results.json">Full per-frame results</a> · <a href="provenance.json">Source, hash and crop details</a> · <a href="../../#camera">Back to SortLah</a></p></html>'''
states=r['naturalVideo']['states']
page=page.replace('51 ready, 147 moving, 2 settling; zero captures', ', '.join(f'{count} {name}' for name,count in states.items()) + '; ' + str(len(r['naturalVideo']['captures'])) + ' captures')
(p/'report.html').write_text(page)
print('Created comparison image and readable report.')
