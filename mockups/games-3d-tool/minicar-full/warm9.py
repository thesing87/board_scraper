"""심장의 돌 발톱에 난 누런 금을 붉은 주황으로, 잿빛 돌은 조금 따뜻하게 (심해의 푸른 물에서 풀빛으로 보이지 않게) → skin9/r_heart.png"""
import shutil, os, cv2, numpy as np
f='skin9/r_heart.png'; o='skin9/r_heart_0.png'; shutil.copyfile(f,o) if not os.path.exists(o) else None
a=cv2.imread(o); h,s,v=[x.astype('f4') for x in cv2.split(cv2.cvtColor(a,cv2.COLOR_BGR2HSV))]
crack=np.clip((h-9)/6,0,1)*np.clip((60-h)/20,0,1)*np.clip((s-50)/40,0,1); crack=cv2.GaussianBlur(crack,(0,0),1.2); h2=h*(1-crack)+(5+np.clip(v-120,0,135)/135*8)*crack; s2=s*(1-crack)+np.maximum(s,215)*crack
stone=np.clip((110-s)/50,0,1)*np.clip((140-v)/50,0,1); out=cv2.cvtColor(np.stack([h2,s2,v],-1).clip(0,255).astype('u1'),cv2.COLOR_HSV2BGR).astype('f4'); out*=1-stone[...,None]*(1-np.array([.72,.84,1.06],'f4')); cv2.imwrite(f,out.clip(0,255).astype('u1')); print('금',round(float(crack.mean()),3),'돌',round(float(stone.mean()),3))
