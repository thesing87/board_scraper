"""그림 일꾼: 모델을 한 번만 올려 두고 jobs/*.json을 차례로 그림. 한 건 = [{out, prompt, ref:[그림...], w, h, seed}]. 다 그리면 .done, 실패하면 .err"""
import os, sys, json, time, glob, pathlib, traceback
os.environ.update(HF_HOME='E:/git/board_scraper/output/art_tool/hf', HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
import torch
from PIL import Image
from diffusers import Flux2KleinPipeline
t=time.time(); pipe=Flux2KleinPipeline.from_pretrained('black-forest-labs/FLUX.2-klein-4B',torch_dtype=torch.bfloat16); pipe.set_progress_bar_config(disable=True); print('준비',round(time.time()-t),'초',flush=True)
EMB={}; idle=time.time()
while time.time()-idle<3600 and not os.path.exists('jobs/stop'):
    l=sorted(glob.glob('jobs/*.json'),key=os.path.getmtime)
    if not l: time.sleep(.3); continue
    f=l[0]; b=f[:-5]
    try:
        J=json.load(open(f,encoding='utf-8')); t0=time.time()
        # 글은 한꺼번에 먼저 읽혀서 큰 모델을 번갈아 올리는 시간을 줄임
        with torch.no_grad():
            need=[p for p in dict.fromkeys(j['prompt'] for j in J) if p not in EMB]
            if need:
                pipe.transformer.to('cpu'); torch.cuda.empty_cache(); pipe.text_encoder.to('cuda')
                for p in need: EMB[p]=pipe.encode_prompt(prompt=p,device='cuda')[0].cpu()
                pipe.text_encoder.to('cpu'); torch.cuda.empty_cache()
            pipe.transformer.to('cuda'); pipe.vae.to('cuda')
        print('글 읽기',round(time.time()-t0,1),'초',flush=True)
        for j in J:
            t1=time.time(); ref=[Image.open(r).convert('RGB') for r in j.get('ref',[])]; kw=dict(image=ref) if ref else {}
            im=pipe(prompt_embeds=EMB[j['prompt']].to('cuda'),width=j.get('w',1024),height=j.get('h',1024),num_inference_steps=j.get('steps',4),guidance_scale=1.0,generator=torch.Generator('cpu').manual_seed(j.get('seed',1)),**kw).images[0]
            o=pathlib.Path('out')/(j['out']+'.png'); o.parent.mkdir(parents=True,exist_ok=True); im.save(o); print(j['out'],round(time.time()-t1,1),'초',flush=True)
        os.replace(f,b+'.done'); print('묶음',os.path.basename(b),len(J),'장',round(time.time()-t0),'초',flush=True)
    except Exception: open(b+'.err','w',encoding='utf-8').write(traceback.format_exc()); os.remove(f); print('오류',b,flush=True)
    idle=time.time()
print('끝',flush=True)
