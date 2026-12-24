import sys, os; from PIL import Image, ImageDraw
rows = sys.argv[2:]; w = Image.new('RGB', (6 * 250, len(rows) * 190)); d = ImageDraw.Draw(w)
for r, n in enumerate(rows):
    for c in range(6):
        p = f'paint9/{n}_v{c}.png'
        if os.path.exists(p): w.paste(Image.open(p).convert('RGB').resize((250, 250), Image.LANCZOS).crop((0, 30, 250, 220)), (c * 250, r * 190))
    d.text((4, r * 190 + 4), n, fill='#0f0')
w.save(sys.argv[1])
