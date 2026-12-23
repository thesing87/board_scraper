import json
P={}
for p,s in (('',''),('w_','-w')):
    for k,n in (('winter',1),('spring',2),('summer',2),('autumn',2)): P[f'{k}{s}']=f'{p}{k}_{n}'; P[f'{k}{s}-night']=f'{p}{k}_night_1'
json.dump(P,open('kkachi_scene.json','w'),indent=1)
