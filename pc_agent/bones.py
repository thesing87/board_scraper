"""뼈대의 뼈에 이름 붙이기: skeleton.py(뼈대를 고를 때)와 assemble.py(조립할 때)가 함께 씀. numpy만 있으면 됨"""
import numpy as np


def bone_names(joints, parents):
    """이름 없는 뼈에 몸의 이름을 붙임: 가장 낮은 두 갈래가 다리, 등뼈가 셋 이상으로 갈라지는 곳이 가슴, 옆으로 가장 먼 두 갈래가 팔.
    사람처럼 생기지 않아 알아볼 수 없으면 bone_0부터"""
    kids = lambda i: [int(k) for k in np.flatnonzero(parents == i)]
    under = lambda i: [i] + [n for k in kids(i) for n in under(k)]

    def chain(i):
        got = [i]
        while len(kids(got[-1])) == 1:
            got += kids(got[-1])
        return got
    side = lambda branch: '.L' if joints[under(branch), 0].mean() > joints[root, 0] else '.R'
    root = int(np.flatnonzero(parents < 0)[0])
    plain = [f'bone_{i}' for i in range(len(joints))]
    if len(kids(root)) < 3:
        return plain
    name = {root: 'hips'}
    legs = sorted(kids(root), key=lambda k: joints[under(k), 2].min())[:2]
    if side(legs[0]) == side(legs[1]):
        return plain
    up = max((k for k in kids(root) if k not in legs), key=lambda k: joints[under(k), 2].max())
    for leg in legs:
        name.update({b: n + side(leg) for b, n in zip(chain(leg), ('thigh', 'shin', 'foot', 'toe'))})
    spine = chain(up)
    chest = spine[-1]
    if len(kids(chest)) < 3:
        return plain
    name[chest] = 'chest'
    for b, n in zip(spine[-2::-1], ('spine', 'waist', 'waist_2', 'waist_3')):
        name[b] = n
    arms = sorted(kids(chest), key=lambda k: -abs(joints[under(k), 0] - joints[root, 0]).max())[:2]
    if side(arms[0]) == side(arms[1]):
        return plain
    for arm in arms:
        bones = chain(arm)[:4]
        tips = sorted(kids(bones[-1]), key=lambda k: np.linalg.norm(joints[k] - joints[bones[-1]]))      # 손목에 가장 가까운 것이 엄지
        if len(tips) > 1:                                  # 나머지는 엄지에서 가까운 차례로 검지부터
            tips = tips[:1] + sorted(tips[1:], key=lambda k: np.linalg.norm(joints[k] - joints[tips[0]]))
        for i, tip in enumerate(tips):
            name.update({b: f'finger{i}_{k}' + side(arm) for k, b in enumerate(chain(tip))})
        name.update({b: n + side(arm) for b, n in zip(bones, ('clavicle', 'upper_arm', 'forearm', 'hand')[4 - min(len(bones), 4):])})
    neck = chain(max((k for k in kids(chest) if k not in arms), key=lambda k: joints[under(k), 2].max()))
    name[neck[-1]] = 'head'
    for i, b in enumerate(neck[:-1]):
        name[b] = 'neck' + (f'_{i}' if i else '')
    return [name.get(i, f'bone_{i}') for i in range(len(joints))]


def finger_count(joints, parents):
    """왼손과 오른손의 손가락 수. 사람처럼 생기지 않아 손을 알아볼 수 없으면 None"""
    names = bone_names(np.asarray(joints, float), np.asarray(parents, int))
    if 'hand.L' not in names or 'hand.R' not in names:
        return None
    return tuple(len({n.split('_')[0] for n in names if n.startswith('finger') and n.endswith(side)}) for side in ('.L', '.R'))


def grade(joints, parents):
    """뼈대가 쓸 만한지: (사람 모양인지, 손가락이 적은 쪽의 수, 양손의 합). 클수록 좋음"""
    fingers = finger_count(joints, parents)
    return (True, min(fingers), sum(fingers)) if fingers else (False, 0, 0)


def good(grade):
    """양손에 물건을 쥘 손가락이 있음 (만화 같은 손은 네 개일 때도 있음)"""
    return grade[0] and grade[1] >= 3
