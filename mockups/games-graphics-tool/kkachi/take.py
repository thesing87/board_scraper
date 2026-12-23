"""로컬 AI가 그린 미리보기를 이름 붙여 모음: 이름 -> (job 번호, 파일 꼬리표). 큰 원본은 대시보드의 로컬 AI 화면(#m번호)"""
import glob, shutil, os, re
S='C:/Users/thesi/.claude/projects/C--Users-thesi-board-scraper/51aa5df3-d274-471a-9c41-2a4d31880c63/tool-results/mcp-5967069b-5b7b-43ec-8ed6-43865cd6b7e3-blob-'
T="""f0 594 1798011800991-jsnlwr|f1 614 1798011943724-mwkymw|f2 584 1798011730699-yvy5o6|f3 582 1798011721145-ba2p2e|f4 590 1798011778203-m6uq4h|f5 574 1798011666950-gccux7|f6 578 1798011702901-hsa5n1|f7 576 1798011693874-vah0hz|f8 568 1798011638769-kf4ogj|f9 566 1798011629649-fwt50h|f10 564 1798011619989-puby06
b-up 596 1798011810397-echqi1|b-mid 602 1798011864320-l9rk3g|b-down 632 1798012087502-ossotg|b-blink 606 1798011890755-d94nez|b-joy 608 1798011903896-5c8hqq|b-sing 630 1798012074513-132j41|b-scare 612 1798011930597-j3ah9y
logo 634 1798012101900-qinmoc|logo1 674 1798012641247-a5o078|jar 650 1798012222177-1fi9mk|lid 676 1798012725131-8d87po|bits 662 1798012314401-5q4csf|button 678 1798012737992-ma722c|paper 666 1798012332285-4gvwtf|paper-night 672 1798012383736-6e8mky|b-sit 668 1798012361414-j3yjqg|shelf 670 1798012370647-mewqga
winter 562 1798011582587-if2xqm|spring 636 1798012132114-4dnmc9|summer 622 1798012025455-i16pck|autumn 624 1798012039161-5ddewz|winter-night 626 1798012052160-jwskky|spring-night 652 1798012254471-fxgvsz|summer-night 638 1798012145476-jjqtuk|autumn-night 640 1798012159313-pismpz
winter-w 628 1798012061483-y50xsp|spring-w 642 1798012172489-e7ufev|summer-w 644 1798012185750-0moje6|autumn-w 646 1798012199201-s1bsfo|winter-w-night 648 1798012212154-ixmgqj|spring-w-night 654 1798012267660-2kt2gj|summer-w-night 656 1798012281234-fxwlzk|autumn-w-night 658 1798012294682-20xsrs"""
JOB={a[0]:(int(a[1]),a[2]) for l in T.splitlines() for a in [x.split() for x in l.split('|')]}
if __name__=='__main__':
    from PIL import Image
    from collections import Counter
    for k,(j,s) in JOB.items(): shutil.copyfile(f'{S}{s}.jpg',f'raw/{k}.jpg')
    print(len(JOB),Counter(Image.open(f'raw/{k}.jpg').size for k in JOB))
