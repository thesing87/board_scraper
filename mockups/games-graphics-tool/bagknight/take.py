import glob, shutil, os
from PIL import Image
from jobs import JOB
S='C:/Users/thesi/.claude/projects/C--Users-thesi-board-scraper/31d4a392-4417-4269-9177-ca809db2a1c4/tool-results/mcp-5967069b-5b7b-43ec-8ed6-43865cd6b7e3-blob-'
for k,(j,s) in JOB.items(): shutil.copyfile(f'{S}{s}.jpg',f'raw/{k}.jpg')
from collections import Counter
print(len(JOB),Counter(Image.open(f'raw/{k}.jpg').size for k in JOB)); print([k for k in JOB if Image.open(f'raw/{k}.jpg').size[0]==640])
