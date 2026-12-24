"""셋째 묶음(폭풍의 눈·끝없는 하늘)의 그림 주문: 먹구름단 둘과 마지막 대장, 지도 둘, 마무리 장면의 바탕. output/art_tool에서 python jobs4.py [foes maps end king2]. 고른 것은 pack.py에
king2(마음이 풀린 대왕)는 고른 king을 PICK에 적고"""
import json, os, sys
from jobs import A, F, G, KEEP, M, END, P, sketch, FIELDS
FOES = dict(
 mimic=('g', "a naughty round little storm cloud creature whose fluffy body is a swirling mix of five pastel colors, orange, blue, yellow, white and mint green, like a cloudy rainbow marble, sly half closed eyes, tongue sticking out, tiny feet"),
 twist=('m', "a mischievous little typhoon creature, a small spinning teal and dark blue tornado body wide at the top and pointed at the bottom, two short arms made of wind, big angry excited eyes, one curl of wind on its head like a hair tuft"),
 king=('g', "a gigantic grumpy thundercloud king monster boss whose whole body is one huge round puffy dark indigo and violet storm cloud made of many fluffy cloud puffs, no legs, no muscles, short stubby cloud arms on its hips, big glowing yellow angry eyes, thick white cloud eyebrows and a big curly white cloud beard, a crooked golden crown shaped like lightning bolts on top, small yellow lightning bolts sparking from the bottom of the cloud, a short red royal cape"))
FIELDS.update(
 m9=(('#7fb0a4', '#f0e4cc'), "a magical sky meadow in the calm eye of a giant storm, soft sea green grass with small white flowers fills the whole width of the picture from the left edge to the right edge: two separate roads of pale cream stone that do not connect, each teal circle of the sketch is a glowing teal whirlwind portal lying flat on the ground, one exactly at the lower end of the upper road and one exactly at the upper end of the lower road, only these two whirlwinds and no other whirlwind, a few broken stone pillars and floating rocks only along the left and right edges, dark indigo storm clouds with golden edges only at the very top and in the small corners, warm golden sunlight. At the very bottom a small round stone fountain holding a glowing rainbow spring with five colored orbs."),
 m10=(('#8cb8b6', '#f3e6ca'), "a magical sky meadow in the calm eye of a giant storm, soft sea green grass with small white and golden flowers fills the whole width of the picture from the left edge to the right edge: one long wide road of pale cream stone that comes in from the right edge and winds like a big spiral into the middle, the whole road is clean, wide and fully visible everywhere, never covered by grass, clouds or rocks, in the middle at the end of the road a small round stone fountain holding a glowing rainbow spring with five colored orbs, a few broken stone pillars only outside of the spiral at the left and right edges, dark indigo storm clouds with golden edges only at the very top and at the very bottom of the picture, warm golden sunlight."))
NEW = ('m9', 'm10')
PICK = dict(king=1)
SCENE = "Bright cheerful anime game ending scene background art, clean thin outlines, soft watercolor cel shading: a wide flat green meadow with small flowers on a floating sky island after the storm, big double rainbow across the clear blue morning sky, the last small dark clouds melting away far behind, soft white clouds below, a small round stone fountain with a glowing rainbow spring far away in the middle, empty meadow in the front. No characters, no animals, no people, no text"
def sets():
    return dict(foes=[dict(out=f'{P}{k}_{i}', prompt=A + p + F + G[g], w=640, h=640, seed=i) for k, (g, p) in FOES.items() for i in (1, 2, 3, 4)],
     maps=[dict(out=f'{P}{k}_{i}', prompt=KEEP + M + FIELDS[k][1] + END, ref=[f'ref/skyisle_{k}.png'], w=768, h=1664, seed=i) for k in NEW for i in (1, 2, 3, 4, 5, 6)],
     end=[dict(out=f'{P}end_{i}', prompt=SCENE, w=1024, h=1024, seed=i) for i in (1, 2, 3)],
     king2=[dict(out=f'{P}king2_{i}', prompt=A + "The same cloud king creature with the same crooked golden crown, but now its whole body is a soft clean white and pale pink fluffy cloud, no lightning, no dark color, arms open wide, big happy sparkling eyes with a tiny happy tear, warm smile, a small rainbow ribbon as a scarf" + F + G['g'], ref=[f"out/{P}king_{PICK['king']}.png"], w=640, h=640, seed=i) for i in (1, 2, 3, 4)])
if __name__ == '__main__':
    for k in NEW: sketch(k)
    S = sets()
    for s in sys.argv[1:] or ('foes', 'maps', 'end'):
        json.dump(S[s], open(f'jobs/sky4_{s}.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(f'jobs/sky4_{s}.tmp', f'jobs/sky4_{s}.json'); print(s, len(S[s]))
