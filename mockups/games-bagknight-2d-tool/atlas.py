from PIL import Image
P='E:/git/board_scraper/mockups/games-bagknight-2d/img/'
for s in ('toon','pixel','paint'):
    a=Image.open(P+s+'.webp').convert('RGBA'); b=Image.new('RGBA',a.size,'#6f8f72'); b.alpha_composite(a)
    if s=='pixel': b=b.resize((b.width*3,b.height*3),0)
    b.convert('RGB').save(f'see_atlas_{s}.jpg',quality=90)
