"""나눠 만든 부품 조립: agent.py가 Blender를 화면 없이 불러 실행 (blender -b --factory-startup --python-exit-code 3 -P assemble.py -- <폴더> <설정 JSON>)

폴더 안의 body와 part1, part2…에는 tidy.py가 다듬은 결과가 있음 (model.blend · model.stl · result.json). body/rig.npz는 skeleton.py가 만든 뼈대 (없으면 뼈대 없이).
설정: who = 원래 그림에서 물건을 뺀 사람의 자리, parts = [{folder, name, place, hold, box}]. 자리는 모두 [y0, x0, y1, x1] (그림 크기는 1000 × 1000).
자리와 크기는 원래 그림에서 사람의 키와 견준 값으로 정하고, 몸의 겉면에 닿게 밀어 뼈 하나에 통째로 매닮 (움직여도 물건은 휘지 않음). 쥔 손은 손가락을 굽혀 둠.
model.glb · model.blend · model.stl · view_0~3.png · result.json을 남김."""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tidy
from tidy import FOLDER, OPTIONS, points, result, say

NAME = '몸'


def bring(folder, name):
    """다듬은 부품을 가져옴 (tidy.py가 바닥을 0에, 가운데를 원점에 둠)"""
    with bpy.data.libraries.load(os.path.join(FOLDER, folder, 'model.blend')) as (there, here):
        here.objects = [n for n in there.objects if n.startswith('AI 모델')][:1]
    obj = here.objects[0]
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = Matrix.Identity(4)
    obj.name = obj.data.name = name
    for material in obj.data.materials:
        material.name = name
    with open(os.path.join(FOLDER, folder, 'result.json'), encoding='utf-8') as f:
        obj['print_scale'] = json.load(f)['print_scale']
    obj['folder'] = folder
    return obj


# ==========================================
# 뼈대
# ==========================================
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


def add_skeleton(body):
    """skeleton.py가 만든 관절과 무게로 뼈대를 넣음. 없거나 몸과 맞지 않으면 None"""
    file = os.path.join(FOLDER, 'body', 'rig.npz')
    if not os.path.isfile(file):
        return None
    data = np.load(file)
    joints, parents, weight = data['joints'].astype(float), data['parents'].astype(int), np.clip(data['skin'].astype(float), 0, None)
    if len(weight) != len(body.data.vertices):
        say(f'skeleton does not fit: {len(weight)} for {len(body.data.vertices)} points')
        return None
    rig = bpy.data.objects.new('뼈대', bpy.data.armatures.new('뼈대'))
    bpy.context.scene.collection.objects.link(rig)
    tidy.only(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    made, tall = [], float(points(body.data)[:, 2].max())
    for name, joint, parent in zip(bone_names(joints, parents), joints, parents):
        bone, kids = rig.data.edit_bones.new(name), joints[parents == len(made)]
        way = kids.mean(0) - joint if len(kids) else (joint - joints[parent]) * 0.6 if parent >= 0 else np.zeros(3)
        if np.linalg.norm(way) < 0.008 * tall:
            way = np.array([0, 0, 0.03 * tall])
        bone.head, bone.tail, bone.roll = Vector(joint), Vector(joint + way), 0
        if parent >= 0:
            bone.parent = made[parent]
        made.append(bone)
    names = [b.name for b in made]
    bpy.ops.object.mode_set(mode='OBJECT')
    rig.show_in_front, rig.data.display_type = True, 'STICK'
    np.put_along_axis(weight, np.argsort(-weight, 1)[:, 4:], 0, 1)      # 게임 엔진에 맞게 점마다 네 개까지
    weight /= np.maximum(weight.sum(1, keepdims=True), 1e-9)
    for k, name in enumerate(names):
        group, share = body.vertex_groups.new(name=name), np.round(weight[:, k], 3)
        for value in np.unique(share[share > 0]):
            group.add(np.flatnonzero(share == value).tolist(), float(value), 'REPLACE')
    follow(body, rig)
    say(f'skeleton: {len(names)} bones, named {sum(not n.startswith("bone_") for n in names)}')
    return rig


def follow(body, rig):
    body.modifiers.new('뼈대', 'ARMATURE').object = rig
    body.parent = rig


# ==========================================
# 몸의 겉면
# ==========================================
class Body:
    """겉면을 재는 자. 앞은 -Y, 캐릭터의 왼쪽은 +X, 바닥은 0"""

    def __init__(self, obj, rig):
        self.obj, self.rig, self.co = obj, rig, points(obj.data).astype(float)
        self.tree = BVHTree.FromPolygons([v.co for v in obj.data.vertices], [p.vertices for p in obj.data.polygons])
        self.tall = float(self.co[:, 2].max())
        self.bones = {b.name: b for b in rig.data.bones} if rig else {}
        y0, x0, y1, x1 = OPTIONS['who']
        self.zoom, self.middle, self.ground = self.tall / max(y1 - y0, 1), (x0 + x1) / 2, y1

    def spot(self, box):
        """그림 속 자리 → 몸 앞에서 본 (가운데 x, 위 z, 아래 z, 폭, 높이)"""
        y0, x0, y1, x1 = box
        return ((x0 + x1) / 2 - self.middle) * self.zoom, (self.ground - y0) * self.zoom, (self.ground - y1) * self.zoom, (x1 - x0) * self.zoom, (y1 - y0) * self.zoom

    def hit(self, start, way):
        return self.tree.ray_cast(Vector(start), Vector(way))[0]

    def core(self, z):
        """그 높이에서 몸통의 가운데 (앞뒤)"""
        near = self.co[(abs(self.co[:, 2] - z) < 0.03 * self.tall) & (abs(self.co[:, 0]) < 0.08 * self.tall)]
        return float((near[:, 1].min() + near[:, 1].max()) / 2) if len(near) else 0.0

    def out(self, z, way):
        """몸통 가운데에서 way 쪽으로 나가 겉면까지의 거리. 겹친 옷처럼 바로 이어지는 겉면은 지나고, 떨어져 있는 팔이나 손은 셈에 넣지 않음"""
        start, far, gone = Vector((0, self.core(z), z)), 0.0, 0.0
        for _ in range(12):
            found = self.hit(start + way * (gone + 1e-4), way)
            if found is None or far and (found - start).dot(way) - far > 0.035 * self.tall and self.outside(start + way * (far + 0.01 * self.tall)):
                break
            far = gone = (found - start).dot(way)
        return far or 0.1 * self.tall

    def outside(self, at):
        found, normal, _, _ = self.tree.find_nearest(at)
        return found is None or (at - found).dot(normal) > 0

    def hand(self, tag):
        """손바닥: (가운데, 손가락이 뻗은 쪽, 엄지 쪽, 손바닥이 보는 쪽). 뼈가 없으면 겉면에서 가장 바깥쪽"""
        head = lambda b: np.array(self.bones[b + tag].head_local)
        fingers = [f'finger{i}_0' for i in range(1, 5) if f'finger{i}_0' + tag in self.bones]
        if 'hand' + tag in self.bones:
            wrist, bone = head('hand'), self.bones['hand' + tag]
            tip = np.mean([head(f) for f in fingers], 0) if fingers else np.array(bone.tail_local)
            across = head(fingers[0]) - head(fingers[-1]) if len(fingers) > 1 else np.array([0, -1.0, 0])
            middle = wrist * 0.35 + tip * 0.65
        else:
            sign = 1 if tag == '.L' else -1
            end = self.co[self.co[:, 0] * sign > (self.co[:, 0] * sign).max() - 0.07 * self.tall]
            middle, tip, across = end.mean(0), end.mean(0) + [sign * 0.7, 0, -0.7], np.array([0, -1.0, 0])
            wrist = middle
        along = Vector(tip - wrist).normalized()
        thumb = Vector(across)
        thumb = (thumb - along * thumb.dot(along)).normalized()
        palm = along.cross(thumb).normalized()
        if palm.z > 0:                                     # 손바닥을 아래로 벌린 자세로 그리게 했음
            palm.negate()
        return Vector(middle), along, thumb, palm


# ==========================================
# 부품을 놓을 자리
# ==========================================
class Part:
    def __init__(self, obj):
        self.co = points(obj.data).astype(float)
        self.low, self.high = self.co.min(0), self.co.max(0)
        self.size = self.high - self.low

    def slice(self, low, high):
        """아래에서 잰 높이(0~1) 사이의 점"""
        z = (self.co[:, 2] - self.low[2]) / self.size[2]
        got = self.co[(z >= low) & (z <= high)]
        return got if len(got) else self.co

    def back(self):
        """몸에 닿을 뒷면의 깊이. 걸쇠나 끈처럼 조금만 튀어나온 것은 셈에 넣지 않아 몸에 파묻히게 함"""
        cell = np.clip(((self.co[:, [0, 2]] - self.low[[0, 2]]) / self.size[[0, 2]] * 12).astype(int), 0, 11)
        deep = np.full((12, 12), -np.inf)
        np.maximum.at(deep, (cell[:, 0], cell[:, 1]), self.co[:, 1])
        return max(float(np.percentile(deep[np.isfinite(deep)], 65)), self.high[1] - 0.4 * self.size[1])

    def handle(self, hold):
        """막대처럼 긴 물건을 쥐는 곳 (가운데 점, 두께의 반). 손잡이가 아래로 가게 그리게 했음. 폭이 갑자기 넓어지는 곳(칼의 날밑, 도끼날) 바로 아래까지가 손잡이"""
        at = 0.42
        if hold == 'handle_end':
            wide = [np.ptp(self.slice(z, z + 0.02)[:, 0]) for z in np.arange(0, 0.5, 0.02)]
            usual, end = np.median(wide[2:6]), 0.36
            for i, w in enumerate(wide[4:], 4):
                if w > 1.9 * usual:
                    end = i * 0.02
                    break
            at = max(end * 0.55, 0.05)
        near = self.slice(at - 0.02, at + 0.02)
        return (near.min(0) + near.max(0)) / 2, float(np.ptp(near[:, 1]) / 2)


def turned(x, y, z):
    """물건의 오른쪽·뒤·위가 갈 쪽으로 돌리는 행렬"""
    return Matrix((x, y, z)).transposed().to_4x4()


move = Matrix.Translation


def on_back(body, part, spot):
    """등: 그림에 보이던 바깥쪽이 뒤를 보게 돌려 등에 닿게 밂. 등이 굽은 만큼 앞으로 기댐"""
    x, top, _, wide, high = spot
    size = min(max(wide / part.size[0], high / part.size[2]), 0.62 * body.tall / part.size[2], 0.6 * body.tall / part.size[0])
    tall = part.size[2] * size
    shoulder = body.bones['chest'].head_local.z if 'chest' in body.bones else 0.68 * body.tall
    top = min(max(top, shoulder), shoulder + 0.30 * body.tall, body.tall * 1.05)
    top = max(top, tall + 0.12 * body.tall)
    x = 0 if abs(x) < 0.12 * body.tall else math.copysign(min(abs(x), 0.15 * body.tall), x)
    heights = np.linspace(max(top - 0.85 * tall, 0.2 * body.tall), min(top - 0.1 * tall, shoulder + 0.1 * body.tall), 12)
    seen = [(z, h.y) for z in heights for k in (-0.05, 0, 0.05) if (h := body.hit((x + k * body.tall, 5 * body.tall, z), (0, -1, 0)))]
    if not seen:
        seen = [(top - tall / 2, 0.1 * body.tall)]
    z, y = np.array(seen).T
    lean = float(np.clip(math.atan(-np.polyfit(z, y, 1)[0]) if len(set(z)) > 2 else 0, 0, math.radians(16)))
    # 앞쪽(-Y)이던 면이 뒤로 가고, 그림에 없던 뒷면이 등에 닿음
    m = Matrix.Rotation(lean, 4, 'X') @ Matrix.Rotation(math.pi, 4, 'Z') @ Matrix.Scale(size, 4) @ move((-(part.low[0] + part.high[0]) / 2, -part.back(), -part.low[2] - part.size[2] / 2))
    middle = top - tall / 2
    gap = np.percentile(y - np.tan(-lean) * (z - middle), 55)       # 등의 굽은 면에 조금 파묻히게
    return move((x, float(gap) - 0.004 * body.tall, middle)) @ m


def on_waist(body, part, spot, place):
    """허리: 그림에서 보이던 만큼 옆으로 돌아간 겉면에 걸고, 아래쪽 옷에 닿게 기댐"""
    x, top, bottom, wide, high = spot
    size = min(max(wide / part.size[0], high / part.size[2]), 0.5 * body.tall / part.size[2])
    tall = part.size[2] * size
    top = min(max(top, 0.3 * body.tall), 0.68 * body.tall)
    if place != 'waist_front' and abs(x) < 0.03 * body.tall or place in ('waist_left', 'waist_right') and (x > 0) != (place == 'waist_left'):
        x = 0.12 * body.tall * (1 if place == 'waist_left' else -1)
    half = body.out(top, Vector((math.copysign(1, x), 0, 0)))
    turn = math.asin(max(-0.98, min(0.98, x / half)))
    way = Vector((math.sin(turn), -math.cos(turn), 0))
    belt = body.out(top - 0.1 * tall, way)
    hem = max(body.out(top - k * tall, way) for k in (0.6, 0.8, 1))
    slope = min(math.atan2(max(hem - belt, 0), 0.9 * tall), math.radians(28))
    flat = min(1, 0.7 * part.size[0] / part.size[1])                # 옆에서 보이지 않던 두께는 AI가 두껍게 지어냄
    return (move(Vector((0, body.core(top), top)) + way * (belt - 0.006 * body.tall)) @ Matrix.Rotation(turn, 4, 'Z') @ Matrix.Rotation(-slope, 4, 'X')
            @ Matrix.Diagonal((size, size * flat, size, 1)) @ move((-(part.low[0] + part.high[0]) / 2, -part.back(), -part.high[2])))


def on_head(body, part, spot):
    """머리: 모자와 투구는 머리를 감싸게, 안경처럼 납작한 것은 얼굴 앞에"""
    x, top, bottom, wide, high = spot
    size = wide / part.size[0]
    neck = body.bones['head'].head_local.z if 'head' in body.bones else 0.8 * body.tall
    head = body.co[body.co[:, 2] > neck + 0.02 * body.tall]
    head = head if len(head) else body.co
    middle = (head[:, 1].min() + head[:, 1].max()) / 2
    center = move((-(part.low[0] + part.high[0]) / 2, 0, -(part.low[2] + part.high[2]) / 2))
    z = min(max((top + bottom) / 2, neck), body.tall * 1.1)
    if part.size[1] > 0.6 * part.size[0]:
        return move((0, middle, z)) @ Matrix.Scale(size, 4) @ move((0, -(part.low[1] + part.high[1]) / 2, 0)) @ center
    seen = [h.y for k in (-0.3, -0.15, 0, 0.15, 0.3) if (h := body.hit((k * wide, -5 * body.tall, z), (0, 1, 0)))]
    face = float(np.median(seen)) if seen else float(head[:, 1].min())
    return move((0, face + 0.01 * body.tall, z)) @ Matrix.Scale(size, 4) @ move((0, -part.high[1], 0)) @ center


def in_hand(body, part, spot, tag, hold):
    """손: 막대는 손잡이를 엄지 쪽으로 가로질러 쥐고, 방패처럼 뒤를 잡는 것은 그린 대로 앞을 보게 손 앞에, 위를 잡는 것은 손 아래로 늘어뜨림. (놓을 자리, 손가락을 굽힐지)"""
    middle, along, thumb, palm = body.hand(tag)
    x, top, bottom, wide, high = spot
    skin = body.hit(middle + palm * 0.3 * body.tall, -palm)
    deep = (skin - middle).dot(palm) if skin and (skin - middle).dot(palm) > 0 else 0.02 * body.tall
    if hold in ('handle_end', 'middle') and part.size[2] > 1.8 * part.size[0]:
        size = min(math.hypot(wide, high) / math.hypot(part.size[0], part.size[2]), 1.4 * body.tall / part.size[2])      # 그림에서는 비스듬할 수 있어 대각선으로 잼
        at, thick = part.handle(hold)
        point = (thumb * math.cos(math.radians(35)) + along * math.sin(math.radians(35))).normalized()                   # 주먹을 쥐면 날은 엄지 쪽으로 나와 조금 앞으로 기욺
        edge = (along - point * along.dot(point)).normalized()                                                           # 날은 손가락이 뻗은 쪽을 봄
        return move(middle + palm * (deep + thick * size)) @ turned(edge, point.cross(edge), point) @ Matrix.Scale(size, 4) @ move(-Vector(at)), True
    size = min(max(wide / part.size[0], high / part.size[2]), 0.9 * body.tall / max(part.size[0], part.size[2]))
    if hold == 'top':
        near = part.slice(0.93, 1)
        at = Vector((*((near.min(0) + near.max(0)) / 2)[:2], part.high[2]))
        return move(middle + palm * deep) @ Matrix.Scale(size, 4) @ move(-at), True
    side = body.co[np.linalg.norm(body.co - np.array(middle), axis=1) < 0.07 * body.tall]
    front = float(side[:, 1].min()) if len(side) else middle.y
    at = ((part.low[0] + part.high[0]) / 2, part.high[1], (part.low[2] + part.high[2]) / 2)
    return move((middle.x, front + 0.01 * body.tall, middle.z)) @ Matrix.Scale(size, 4) @ move(-Vector(at)), True


def close_hand(rig, body, tag):
    """손가락 뼈를 손바닥 쪽으로 굽힘 (자세만 잡음)"""
    chains = [sorted((b.name for b in rig.data.bones if b.name.startswith(f'finger{i}_') and b.name.endswith(tag))) for i in range(5)]
    if sum(map(bool, chains)) < 3:
        return False
    palm = body.hand(tag)[3]
    for i, chain in enumerate(chains):
        for name, part in zip(chain, {1: (1.5,), 2: (1.1, 1.1)}.get(len(chain), (0.9, 1.15, 0.8, 0.5))):
            rest = rig.data.bones[name]
            axis = (rest.tail_local - rest.head_local).cross(palm)
            if axis.length < 1e-6:
                continue
            bone = rig.pose.bones[name]
            bone.rotation_mode = 'QUATERNION'
            inside = rest.matrix_local.to_3x3().inverted() @ axis.normalized()      # 뼈가 보는 방향에서의 축
            bone.rotation_quaternion = Matrix.Rotation(part * (0.45 if i == 0 else 0.9), 3, inside).to_quaternion()
    return True


def keep_pose(body, rig):
    """잡은 자세를 처음 자세로 굳힘. 점마다 옮겨 간 만큼을 돌려줌"""
    before = points(body.data).astype(float)
    tidy.only(body)
    bpy.ops.object.modifier_apply(modifier='뼈대')
    tidy.only(rig)
    bpy.ops.object.mode_set(mode='POSE')
    bpy.ops.pose.armature_apply()
    bpy.ops.object.mode_set(mode='OBJECT')
    body.modifiers.new('뼈대', 'ARMATURE').object = rig
    return points(body.data).astype(float) - before


def hang(obj, rig, bone):
    """물건을 뼈에 통째로 매닮"""
    bpy.context.view_layer.update()
    at = rig.data.bones[bone]
    obj.parent, obj.parent_type, obj.parent_bone = rig, 'BONE', at.name
    obj.matrix_parent_inverse = (rig.matrix_world @ at.matrix_local @ move((0, at.length, 0))).inverted()


# ==========================================
# 저장
# ==========================================
def read_stl(folder):
    data = np.fromfile(os.path.join(FOLDER, folder, 'model.stl'), 'u1')
    rows = np.frombuffer(data[84:].tobytes(), [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('extra', '<u2')])
    return rows['corners'].reshape(-1, 3).astype(float)


def save_stl(body, moved, parts):
    """면을 줄이기 전 모양으로 만든 프린트용 STL. 몸은 가까운 점이 옮겨 간 만큼(굽힌 손가락) 함께 옮김"""
    whole = read_stl('body') / body.obj['print_scale']
    if moved is not None and abs(moved).max() > 1e-6:
        tree = KDTree(len(body.co))
        for i, c in enumerate(body.co):
            tree.insert(c, i)
        tree.balance()
        spots = np.flatnonzero(np.linalg.norm(moved, axis=1) > 1e-6)
        low, high = body.co[spots].min(0) - 0.02 * body.tall, body.co[spots].max(0) + 0.02 * body.tall
        for i in np.flatnonzero(((whole > low) & (whole < high)).all(1)):
            whole[i] += moved[tree.find(whole[i])[1]]
    pile = [whole]
    for obj, m in parts:
        m = np.array(m)
        pile.append(read_stl(obj['folder']) / obj['print_scale'] @ m[:3, :3].T + m[:3, 3])
    co = np.concatenate(pile)
    low, high = co.min(0), co.max(0)
    co = (co - [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]) * (OPTIONS['print_mm'] / (high - low).max())
    corners = co.astype('<f4').reshape(-1, 3, 3)
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    rows = np.zeros(len(corners), [('normal', '<f4', 3), ('corners', '<f4', (3, 3)), ('extra', '<u2')])
    rows['normal'], rows['corners'] = normals, corners
    with open(tidy.path('model.stl'), 'wb') as f:
        f.write(b'local-ai'.ljust(80) + np.uint32(len(rows)).tobytes() + rows.tobytes())


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    obj = bring('body', NAME)
    rig = add_skeleton(obj)
    body = Body(obj, rig)
    named = 'hips' in body.bones
    placed, fists, spots = [], set(), {}
    for p in OPTIONS['parts']:
        thing = bring(p['folder'], p['name'])
        part, spot, place, bone = Part(thing), body.spot(p['box']), p['place'], None
        if place in ('left_hand', 'right_hand'):
            tag = '.L' if place == 'left_hand' else '.R'
            m, fist = in_hand(body, part, spot, tag, p['hold'])
            bone = 'hand' + tag
            if fist:
                fists.add(tag)
        elif place == 'back':
            m, bone = on_back(body, part, spot), 'chest'
        elif place == 'head':
            m, bone = on_head(body, part, spot), 'head'
        else:
            m, bone = on_waist(body, part, spot, place), 'hips'
        thing.data.transform(m)
        thing.data.update()
        placed.append((thing, m))
        co = points(thing.data)
        spots[p['name']] = np.round(np.concatenate([co.min(0), co.max(0)]) / body.tall, 3).tolist()
        if rig:
            if bone not in body.bones:                     # 이름을 알 수 없는 뼈대: 물건에서 가장 가까운 뼈
                center = Vector(co.mean(0))
                bone = min(rig.data.bones, key=lambda b: (b.head_local - center).length).name
            hang(thing, rig, bone)
        say(f"{p['name']} at {place} on {bone if rig else 'no bone'}: {spots[p['name']]}")
    moved = None
    if rig and [close_hand(rig, body, tag) for tag in fists].count(True):
        bpy.context.view_layer.update()
        moved = keep_pose(obj, rig)
        for thing, _ in placed:                            # 손 뼈는 움직이지 않았으므로 물건은 제자리
            hang(thing, rig, thing.parent_bone)
        say(f'hands closed: moved up to {np.linalg.norm(moved, axis=1).max() / body.tall:.3f}')
    save_stl(body, moved, placed)
    say('stl saved')
    everything = [obj] + [t for t, _ in placed]
    result.update(faces=sum(len(tidy.triangles(o.data)) for o in everything), bones=len(rig.data.bones) if rig else 0, named=named, spots=spots)
    with open(os.path.join(FOLDER, 'body', 'result.json'), encoding='utf-8') as f:
        result.update({k: v for k, v in json.load(f).items() if k in ('tilt', 'floor')})
    bpy.ops.object.select_all(action='DESELECT')
    for o in everything + ([rig] if rig else []):
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=tidy.path('model.glb'), use_selection=True, export_image_format='AUTO')
    say('glb saved')
    scene.render.engine = 'CYCLES'
    tidy.use_gpu(scene)
    bpy.context.view_layer.update()
    co = np.concatenate([points(o.data) for o in everything])
    low, high = co.min(0), co.max(0)
    size = Vector((2 * max(-low[0], high[0]), 2 * max(-low[1], high[1]), high[2] - min(low[2], 0)))
    if rig:
        rig.hide_render = True
    tidy.studio(scene, size)
    tidy.finish(obj)


if __name__ == '__main__':
    main()
