"""로컬 AI로 배경음악·효과음 만들기: sound.py <이름 앞글자...>  (ComfyUI 127.0.0.1:8188, ACE Music V1 Flash · Stable Audio 3). 이미 있는 것은 건너뜀. raw/에 mp3·flac"""
import json, os, shutil, sys, time, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'art_submarine'))
import ai
H = os.path.dirname(os.path.abspath(__file__)); INST = ' Instrumental, no vocals. Seamless looping game background music with a steady level from beginning to end, no big ending.'
MUSIC = {
 # 심해 잠수정: 항구(첫 화면), 바다 네 곳
 'sub-port': (72, 'Calm warm adventure theme for an undersea exploration game harbor menu. 84 BPM, D major. Gentle marimba and nylon guitar melody, soft strings, light brushed percussion, warm bass, hopeful and curious mood.'),
 'sub-1': (80, 'Playful wondrous underwater coral reef exploration music. 96 BPM, G major. Sparkling harp and marimba arpeggios, soft pizzicato strings, airy flute melody, gentle hand percussion, warm pads, bright and flowing.'),
 'sub-2': (80, 'Mysterious ancient sunken city exploration music. 78 BPM, E minor. Lyre and harp plucks, low cello ostinato, distant choir pads without words, soft frame drum, echoing bells, noble and mysterious.'),
 'sub-3': (80, 'Tense hot volcanic deep sea exploration music. 104 BPM, C minor. Pulsing low synth bass, deep taiko drums, muted brass swells, metallic percussion, shimmering glass textures, driving and dangerous.'),
 'sub-4': (80, 'Dark eerie abyss exploration music. 66 BPM, B minor. Very deep drones, slow solo cello, glassy music box notes with long echo, soft heartbeat drum, distant whale like synth calls, lonely, awe and danger.'),
 # 거실 그랑프리: 첫 화면, 길 셋
 'car-menu': (64, 'Cheerful toy car racing game menu music. 112 BPM, C major. Ukulele, whistling lead synth, claps, bouncy upright bass, light drums, cute and sunny.'),
 'car-1': (72, 'Upbeat funky toy car racing music. 138 BPM, E major. Slap bass, funky clean guitar, brass stabs, tight drums, playful organ, energetic and fun.'),
 'car-2': (72, 'Fast surf rock and ska toy racing music. 152 BPM, A major. Twangy surf guitar melody, walking bass, offbeat horns, fast drums, joyful and energetic.'),
 'car-4': (72, 'Bouncy bubbly calypso toy racing music. 144 BPM, G major. Steel drums melody, marimba, slap bass, bubble pops, whistles, quick shuffling drums, splashy and silly.'),
 'car-3': (72, 'Night time synth funk toy racing music. 128 BPM, F minor. Punchy retro synth bass, neon arpeggios, electric guitar licks, crisp electronic drums, cool and driving.'),
 # 구름섬 날씨지기: 첫 화면, 구름 들판, 비 오는 숲, 대장
 'sky-home': (72, 'Bright warm orchestral adventure theme for a floating cloud island game title screen. 92 BPM, F major. Airy flute and glockenspiel melody, harp arpeggios, pizzicato strings, soft french horn, light tambourine, hopeful and breezy.'),
 'sky-1': (80, 'Cheerful playful tower defense battle music on a sunny cloud meadow. 116 BPM, G major. Bouncy pizzicato strings, marimba, recorder and accordion melody, light marching snare, hand claps, upbeat and cute.'),
 'sky-2': (80, 'Mystical rainy forest battle music for a cute game. 104 BPM, A minor. Kalimba and wooden xylophone patterns like raindrops, low clarinet and bassoon melody, soft taiko, plucked strings, mysterious but playful.'),
 'sky-3': (80, 'Tense but playful mountain storm battle music for a cute game. 126 BPM, E minor. Driving hand drums and taiko, staccato low strings, xylophone and piccolo melody, short brass stabs, electric crackling energy, adventurous.'),
 'sky-4': (80, 'Sparkling snowy highland battle music for a cute game. 112 BPM, D major with wistful minor turns. Celesta and glockenspiel melody, sleigh bells, light pizzicato strings, warm clarinet, soft snare march, frosty and brave.'),
 'sky-5': (80, 'Wondrous and brave battle music in the calm eye of a giant storm for a cute game. 120 BPM, B minor turning to D major. Soaring flute and violin melody, swirling harp runs, steady hand drums and light taiko, warm french horns, airy and determined.'),
 'sky-last': (80, 'Grand final boss battle music for a cute adventure game against a grumpy storm cloud king. 150 BPM, C minor. Pompous low brass march melody, fast string ostinato, pipe organ, timpani and taiko, playful xylophone answers, heroic trumpet, big and thrilling.'),
 'sky-boss': (72, 'Exciting stormy boss battle music for a cute adventure game. 144 BPM, D minor. Fast string ostinato, bold brass melody, timpani and taiko rolls, crash of drums, choir hits without words, heroic and urgent.'),
}
SFX = {
 'sub-dive': (3, 'A small submarine splashing into the sea, big water splash followed by rushing bubbles, close up, clean game sound effect'),
 'sub-home': (3, 'A small submarine surfacing, water rushing off the hull, gentle splash, clean game sound effect'),
 'sub-ping': (3, 'One single clear submarine sonar ping with a long underwater echo, clean'),
 'sub-hit': (2, 'Heavy underwater impact on a metal submarine hull, dull boom with bubbles, game sound effect'),
 'sub-thud': (1, 'Short dull thud of metal bumping into a rock underwater, game sound effect'),
 'sub-creak': (3, 'Metal submarine hull creaking and groaning under high water pressure, deep and tense'),
 'sub-bite': (2, 'Huge underwater creature growl and rushing attack, deep and scary, game sound effect'),
 'sub-whale': (6, 'A single whale song call, long low beautiful moan underwater with echo'),
 'sub-roar': (4, 'Deep underwater roar of a giant sea monster, very low rumbling, distant echo'),
 'sub-bed': (12, 'Calm steady underwater ambience, low rumble and soft occasional bubbles, constant level, no music'),
 'sub-hum': (8, 'Steady small electric submarine motor humming underwater, constant pitch, loop'),
 'sub-vent': (6, 'Constant underwater hydrothermal vent rumbling with streams of bubbles, steady level'),
 'sky-sun': (1, 'Short warm magical sunlight burst, soft glowing shimmer whoosh, game sound effect'),
 'sky-drop': (1, 'One big water drop splash, short cute wet plop, game sound effect'),
 'sky-zap': (1, 'Short crisp electric zap crackle, cartoon lightning spark, game sound effect'),
 'sky-bolt': (2, 'One sharp loud thunder strike crack, close up, short, game sound effect'),
 'sky-ice': (1, 'Short icy crystal shard hit, tinkling ice shatter, game sound effect'),
 'sky-wind': (1, 'Very short quick air slash swish, light, game sound effect'),
 'sky-gust': (2, 'Strong magical gust of wind whirling up, big swoosh, game sound effect'),
 'sky-poof': (1, 'Small cute cartoon poof, soft cloud puff vanishing, short, game sound effect'),
 'sky-bite': (1, 'Dull magical impact with a splash of water, warning hit, short, game sound effect'),
 'sky-vine': (1, 'Rustling leaves and vines being cut and pulled away, short, game sound effect'),
 'sky-roar': (3, 'Deep rumbling growl of a huge friendly looking storm whale with distant thunder, game sound effect'),
 'sky-drum': (2, 'Two strong hits on a big festival drum, deep and warm, short, game sound effect'),
 'sky-thud': (1, 'Soft heavy thump landing in deep snow, short, game sound effect'),
 'sky-boar': (2, 'Angry wild boar snort and grunt, big animal, short, game sound effect'),
 'sky-cheer': (3, 'Small group of children cheering happily, short, game victory'),
 'car-splash': (1, 'Small toy car splashing through a shallow water puddle, short wet splash, game sound effect'),
 'car-quack': (1, 'One short cute rubber duck squeak quack, close up, clean'),
 'car-toot': (2, 'Short cute wooden toy train whistle, two notes, toot toot, clean'),
 'car-engine': (6, 'Small toy electric racing car motor running at a constant high speed, steady whirring buzz, loop, clean'),
 'car-skid': (3, 'Small rubber toy car tires skidding on a wooden floor, squeaky drift, steady'),
 'car-bump': (1, 'Small plastic toy car hitting a wooden wall, short plastic clack, game sound effect'),
 'car-boost': (2, 'Quick cartoon speed boost whoosh with rising pitch, game sound effect'),
 'car-block': (1, 'Wooden toy blocks knocked over and falling on a wooden floor, short'),
 'car-land': (1, 'Small toy car landing on a wooden floor after a jump, short plastic rattle'),
 'car-meow': (2, 'One short cute sleepy cat meow, close up, clean'),
 'car-start': (3, 'Racing countdown beeps, three short low beeps and one long high beep, clean game sound effect'),
 'car-cheer': (4, 'Small happy crowd of children cheering and clapping, short, game victory'),
}
def load(n): return json.load(open(ai.FLOWS + n + '.json', encoding='utf-8'))
jobs, t0 = {}, time.time(); want = sys.argv[1:]
for k, (sec, text) in {**SFX, **MUSIC}.items():
    if want and not any(k.startswith(w) for w in want): continue
    for v in ('a', 'b'):                                                                  # 두 벌씩 만들어 나은 것을 고름
        name = f'{k}.{v}'
        if any(f.startswith(name + '.') for f in os.listdir(H + '/raw')): continue
        seed = zlib.crc32(name.encode())
        if k in MUSIC:
            f = load('music'); f['2']['inputs'].update(caption=text + INST, lyrics='', duration=sec, seed=seed); f['3']['inputs'].update(caption=text + INST, lyrics='', duration=sec, seed=seed)
        else:
            f = load('sfx'); f['3']['inputs']['text'] = text; f['4']['inputs']['seconds'] = sec + 2
        f['6']['inputs']['seed'] = seed; f['8']['inputs']['filename_prefix'] = 'gamesound/' + name
        jobs[ai.call('/prompt', {'prompt': f})['prompt_id']] = name
print(len(jobs), '개 맡김', flush=True)
while jobs:
    time.sleep(1)
    for pid, name in list(jobs.items()):
        h = ai.call('/history/' + pid).get(pid)
        if not h: continue
        jobs.pop(pid)
        if h['status']['status_str'] == 'error': print('실패', name, [b.get('exception_message') for a, b in h['status']['messages'] if a == 'execution_error'], flush=True); continue
        for o in h['outputs'].values():
            for v in o.values():
                for g in v if isinstance(v, list) else []:
                    if isinstance(g, dict) and g.get('type') == 'output': shutil.move(os.path.join(ai.OUT, g.get('subfolder') or '', g['filename']), f"{H}/raw/{name}{os.path.splitext(g['filename'])[1]}")
        print(round(time.time() - t0), '초', name, flush=True)
print('끝', flush=True)
