from huggingface_hub import snapshot_download
import time; t=time.time()
p=snapshot_download('black-forest-labs/FLUX.2-klein-4B',ignore_patterns=['flux-2-klein-4b.safetensors','*.png','*.jpg','*.webp'],max_workers=6); print('모델',p,round(time.time()-t),'초',flush=True)
