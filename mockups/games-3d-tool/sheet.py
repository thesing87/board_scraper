"""틈 없이 나란히: sheet.py <나올 jpg> <열> <높이> <파일…>"""
import sys
from PIL import Image
out, cols, h, *f = sys.argv[1:]; cols, h = int(cols), int(h)
ims = [Image.open(n).convert('RGB') for n in f]; ims = [i.resize((round(i.width * h / i.height), h), Image.LANCZOS) for i in ims]
w = max(i.width for i in ims) + 6; rows = -(-len(ims) // cols); s = Image.new('RGB', (w * min(cols, len(ims)), (h + 6) * rows), 'white')
for k, i in enumerate(ims): s.paste(i, (k % cols * w, k // cols * (h + 6)))
s.save(out, quality=88); print(s.size)
