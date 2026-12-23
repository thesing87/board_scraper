import up1, os
from up1 import *
SCENE.update(
 floor=(1024,1024,"Top-down game floor texture seen exactly from straight above: old dark plum-brown wooden library floorboards, all planks run horizontally from left to right, long planks of equal height with staggered short end joints, subtle grain and tiny scratches, dark, calm, low contrast, perfectly even flat lighting without any light beam or shadow, the planks fill the entire picture to all four edges, no objects, no text"),
 rug=(1024,704,"One wide rectangular antique burgundy woven rug lying flat, wider than tall, with a flat woven golden diamond pattern in the middle, a golden woven border and short fringes on the left and right ends, no gemstone, seen exactly from straight above, one single rug only, isolated on a completely flat solid pure green background, #00FF00, no cast shadow, no text"),
 b_sudoku=(1024,512,"Key art banner: a big sheet of cream paper with a neat square puzzle grid of nine by nine equal square boxes with thicker lines around each three by three block, all boxes empty, lying on a warm wooden desk, a yellow pencil and an eraser beside it, a steaming cup of tea, warm lamp light, not a jigsaw puzzle, no letters, no text"))
for i,s in enumerate(STY): put(f'up2_{s}',jobs(s,(2,3),['floor','rug','b_sudoku'])); os.utime(f'jobs/up2_{s}.json',(20+i,20+i))
