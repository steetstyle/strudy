"""Listen to the actual animated edition. Never substitute subtitles for ASR."""
import hashlib
import os
import time
from common import PROJECT,read_json,write_json
from lesson import ROOT
from lesson_audio import load_asr,listen
from lesson_english import source


def replace(tmp,path):
    # Short-lived readers (including the local player and sync software) can
    # temporarily deny FILE_SHARE_DELETE on Windows. Keep the old file intact.
    for retry in range(9):
        try:
            os.replace(tmp,path)
            return
        except PermissionError:
            if retry==8:
                raise
            time.sleep(min(.05*2**retry,2))


def save(path,data):
    tmp = path.with_suffix(f'.{os.getpid()}.tmp')
    write_json(tmp,data)
    replace(tmp,path)


def recognize(doc,info,model):
    m = info['motion']
    movie = PROJECT/m['video'][1:]
    if hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Movie changed')
    report = listen(movie,source(doc),model)
    if (report['pcm']!=m['pcm'] or report['pcm']!=info['review']['pcm']
            or report['fingerprint']!=info['fingerprint'] or len(report['rows'])!=len(info['rows'])):
        raise ValueError('Mismatched audio evidence')
    report.update(sha256=m['sha256'])
    save(movie.with_suffix('.listen.json'),report)
    return report


if __name__=='__main__':
    model=load_asr()
    for path in sorted(ROOT.glob('*/index.json')):
        data=recognize(path.parent.name,read_json(path),model)
        print(path.parent.name,len(data['rows']),sum(bool(x['flags']) for x in data['rows']),flush=True)
