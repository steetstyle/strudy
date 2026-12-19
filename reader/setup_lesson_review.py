"""One-time download of pinned quantized CLIP weights. No document data is transmitted."""
import hashlib
import shutil
import urllib.request
from common import CACHE

FOLDER=CACHE/'lesson-clip'
REV='6b7c523703ae26e39be4b03774966f8571c7f523'
FILES={'onnx/vision_model_quantized.onnx':'583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299',
       'onnx/text_model_quantized.onnx':'73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a',
       'tokenizer.json':'f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd'}


def install():
    FOLDER.mkdir(parents=True,exist_ok=True)
    for name,digest in FILES.items():
        path=FOLDER/name.split('/')[-1]
        if path.is_file() and (not digest or hashlib.sha256(path.read_bytes()).hexdigest()==digest):
            continue
        if shutil.disk_usage(FOLDER).free<350*1024**2:
            raise OSError('Insufficient space for review model')
        tmp=path.with_suffix('.partial')
        try:
            with urllib.request.urlopen(f'https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/{REV}/{name}',timeout=120) as r,tmp.open('wb') as f:
                shutil.copyfileobj(r,f)
            sha=hashlib.sha256(tmp.read_bytes()).hexdigest()
            if digest and sha!=digest:
                raise ValueError('Checksum mismatch')
            tmp.replace(path)
            print(name,sha,flush=True)
        finally:
            tmp.unlink(missing_ok=True)


if __name__=='__main__':
    install()
