"""3D 부품 나누기의 규칙: 대화 모델에게 부품을 찾게 하는 글과 답의 틀, 부품과 몸을 따로 그리게 하는 글, 그림에서 캐릭터만 오려 내는 일. 맡기고 기다리는 것은 agent.py"""
import re

MOST = 3                      # 한 번에 나누는 부품 수
PLACES = ('back', 'waist_left', 'waist_right', 'waist_front', 'right_hand', 'left_hand', 'head')
HOLDS = ('handle_end', 'middle', 'behind', 'top', 'none')
LOOK_CHARS = 400
NAME_CHARS = 20

FIND = ('You prepare a character picture for 3D modeling. List the separate solid objects that the character carries or wears and that a person could take off in one piece: '
        'for example a backpack, a lantern or pouch on the belt, a sword, a shield, a helmet, a staff. An object on the back counts even if only its edges show behind the shoulders. '
        'Do not list the body, hair, beard, face, clothes, cape, belt, straps, armor, gloves, shoes or anything soft that moves with the body. Do not list the background or on-screen game interface. '
        f'If there is nothing, return an empty list. At most {MOST}, the largest first. '
        'name: short Korean name in Hangul. thing: the English noun. look: 15 to 35 English words that describe the object completely by itself, with its shape, material and colors, without the character. '
        "place: where it is attached, from the character's own point of view (when the character faces the viewer, the character's left hand is on the right side of the picture). "
        'Use a hand only when the fingers really close around the object. An object that hangs from the belt or rests against the hip or coat is at the waist, even if a hand is close to it. '
        'hold: only for an object in a hand: handle_end when the hand grips a handle at one end (sword, axe, hammer, torch), middle when it grips the middle of a pole (staff, spear, bow), '
        'behind when it is held from behind (shield, book), top when it hangs down from the hand (lantern, bucket, bag); otherwise none. '
        'box: its bounding box in the picture as [y0, x0, y1, x1] from 0 to 1000. '
        "body: the bounding box of the character's body alone, from the top of the head to the soles of the feet, without the objects, in the same form.")
CHANGE = ('These are the objects chosen so far, as JSON:\n{known}\n\nThe user asks for this change: {said}\n\n'
          'Return the full new list. Change, add or remove only what the user asks for, and copy every other object exactly, word for word. '
          'If the user describes how an object should look, write a new look that follows it. An object the user names must be in the list even if it is hard to see.')

_BOX = {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 4, 'maxItems': 4}
_PART = {'name': {'type': 'string'}, 'thing': {'type': 'string'}, 'look': {'type': 'string'}, 'place': {'type': 'string', 'enum': list(PLACES)},
         'hold': {'type': 'string', 'enum': list(HOLDS)}, 'box': _BOX}
FORM = {'type': 'object', 'required': ['body', 'parts'], 'properties': {
    'body': _BOX, 'parts': {'type': 'array', 'maxItems': MOST, 'items': {'type': 'object', 'properties': _PART, 'required': list(_PART)}}}}

PLAIN = ' Plain light grey background, soft even studio light, sharp focus, the whole subject is inside the frame with a margin.'
BODY = ('The same character from image 1 with the same face, hair, clothes, colors and materials, in the same style. '
        'Changes: remove {gone} completely and show plain clothes there. Both hands are empty.{kept} The character stands upright in a symmetric A-pose facing the viewer, '
        'both arms straight and held out to the sides at 45 degrees, clearly away from the body. Both hands are open with the palms facing down and all fingers straight and spread wide apart, '
        'every finger separate. Legs slightly apart. Full body from head to feet, seen exactly from the front, camera at chest height.' + PLAIN)
PART = ('A product view of only the {thing} that the character in image 1 has, alone, in the same style, materials and colors: {look}. {stand}, '
        'camera at the same height as the object, large in the picture. No character, no person, no hand, no body, no loose straps.' + PLAIN)
# 등에 멘 것은 몸에 거의 가려져 있어, 원래 그림을 보고 그리게 하면 앞을 가린 외투와 허리띠까지 그 물건으로 그림. 설명만으로 새로 그림
BACK = ('Product picture of a single {thing}, a stylized fantasy game asset: {look}. Seen straight from the outer side that faces away from the wearer. '
        'The complete object stands upright, large in the picture, alone, nothing else.' + PLAIN)
STAND = {'handle_end': 'The complete object stands exactly vertical with its handle at the bottom and its blade, head or tip pointing straight up, seen from its flat side',
         'middle': 'The complete object stands exactly vertical with its top end up, seen straight from its front side'}


def body_text(gone, kept):
    """몸만 다시 그리게 하는 글. gone: 뗄 부품, kept: 찾았지만 몸에 붙여 두기로 한 것"""
    return BODY.format(gone=' and '.join(f"the {p['thing']} ({p['look']})" for p in gone),
                       kept=f" Keep {' and '.join('the ' + p['thing'] for p in kept)} exactly as in image 1." if kept else '')


def part_text(part):
    """(그리게 하는 글, 원래 그림을 보고 그릴지)"""
    if part['place'] == 'back':
        return BACK.format(thing=part['thing'], look=part['look']), False
    return PART.format(thing=part['thing'], look=part['look'], stand=STAND.get(part['hold'], 'The complete object rests upright on the floor by itself, not hanging from anything, with nothing above it, seen straight from its front side')), True


def tidy_box(value):
    """[y0, x0, y1, x1]을 0~1000 안의 바른 차례로. 잘못되면 None"""
    if not isinstance(value, list) or len(value) != 4 or not all(type(v) in (int, float) for v in value):
        return None
    y0, x0, y1, x1 = (min(max(int(v), 0), 1000) for v in value)
    y0, y1, x0, x1 = min(y0, y1), max(y0, y1), min(x0, x1), max(x0, x1)
    return [y0, x0, y1, x1] if y1 - y0 >= 5 and x1 - x0 >= 5 else None


def tidy_part(p):
    """대화 모델이나 화면에서 온 부품 하나를 바르게. 쓸 수 없으면 None"""
    if not isinstance(p, dict):
        return None
    word = lambda key, most: re.sub(r'\s+', ' ', str(p.get(key) or '')).strip(' .')[:most]
    box, thing, look, place = tidy_box(p.get('box')), word('thing', 60), word('look', LOOK_CHARS), p.get('place')
    if not box or not thing or not look or place not in PLACES:
        return None
    hold = p.get('hold') if p.get('hold') in HOLDS else 'none'
    if place not in ('left_hand', 'right_hand'):
        hold = 'none'
    elif hold == 'none':
        hold = 'handle_end'
    return {'name': word('name', NAME_CHARS) or thing[:NAME_CHARS], 'thing': thing, 'look': look, 'place': place, 'hold': hold, 'box': box}


def tidy_found(found):
    """대화 모델의 답 → (몸의 자리, 부품들). 이름이 같으면 번호를 붙임 (파일 이름으로도 쓰므로)"""
    got, names = [], set()
    for p in (found.get('parts') or [])[:MOST]:
        p = tidy_part(p)
        if p:
            name, n = p['name'], 2
            while p['name'] in names:
                p['name'], n = f'{name} {n}', n + 1
            names.add(p['name'])
            got.append(p)
    return tidy_box(found.get('body')) or [20, 100, 980, 900], got


def cut_workflow(flow):
    """3D 작업(workflows/model.json)에서 배경을 지우고 가운데로 오려 내는 앞부분만 → 그 그림을 저장하는 작업"""
    crop = next(k for k, n in flow.items() if n['class_type'] == 'ImageCropToMask')
    need, line = {}, [crop]
    while line:
        k = line.pop()
        if k not in need:
            need[k] = flow[k]
            line += [v[0] for v in flow[k]['inputs'].values() if isinstance(v, list) and v and str(v[0]) in flow]
    return {**need, 'cut': {'class_type': 'SaveImage', 'inputs': {'images': [crop, 0], 'filename_prefix': 'yeye/cut'}}}
