"""정식 그림 주문 3: 어색한 물건 다시"""
from up3 import *
RE=dict(
 paperDragon=('m',"The head of a cute eastern dragon made of folded white origami paper, long snout with open mouth, two golden antlers, golden whiskers and a golden spiky mane, strong fold lines, side view facing right, head only, not a horse, not a unicorn"),
 drop=('m',"One simple glossy light blue water teardrop lying on its side, the round fat end on the right and one single smooth sharp tip on the left, flat side view, horizontal"),
 quill=('m',"One big fluffy white bird feather with visible feather barbs used as a quill pen, lying perfectly horizontal, the feather vane on the left and a small golden pen nib on the right end, flat side view"),
 eraser=('g',"A rectangular block shaped pink rubber eraser with rounded corners, its lower left half wrapped in a blue paper sleeve with a white stripe, lying slightly tilted, three-quarter view"),
 ruler=('m',"A long flat rectangular yellow wooden school ruler with straight square ends and short dark tick marks along the top edge, lying perfectly horizontal, flat front view, not a pencil"),
 sealE=('m',"An old royal Korean golden seal stamp: a thick square golden block at the bottom and a cute golden turtle sitting on top as the handle, front three-quarter view"))
if __name__=='__main__':
    put('u5_item',[J2(f'up/toon/i_{k}',f"{T}. {d}. {I}. {BG[b]}.",*((1024,384) if k=='ruler' else (512,512)),n) for k,(b,d) in RE.items() for n in (3,4,5)]); os.utime('jobs/u5_item.json',(2,2))
