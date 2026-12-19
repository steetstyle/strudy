"""One local encoder job at a time. A refresh can reattach to a running lesson."""
from threading import Thread, Lock
from common import read_json
from studio import BUSY, MODEL
from lesson import ROOT

_jobs = {}
_guard = Lock()


def lesson_job(doc, record, start):
    from lesson_video import VERSION, produce
    from lesson_animate import animate, current
    from lesson_motion_review import inspect, report_for, comparison
    from lesson_graph_repair import REVISION
    from lesson_graph_refine import improve
    from lesson_all import current as complete_review, video
    if record['kind']!='paper':
        raise ValueError('paper')
    path=ROOT/doc/'index.json'
    if _jobs.get(doc,{}).get('progress'):
        return _jobs[doc]
    if path.is_file():
        data=read_json(path)
        if (data['version']==VERSION and data.get('language')=='en' and data['model']==MODEL and
                data['fingerprint']==record['fingerprint'] and
                all((path.parent/data[k].split('/')[-1]).is_file() for k in ('video','poster','captions'))):
            review=data.get('review',{})
            if data.get('motion') and not current(data):
                data.pop('motion')
            motion=data.get('motion',{})
            checked=video(motion).with_suffix('.all.json') if motion else None
            if not start or (review.get('languageCheck') and current(data)
                    and (motion.get('graphRevision')==REVISION or not motion.get('audit'))
                    and report_for(data) and checked and checked.is_file()
                    and complete_review(data,read_json(checked))):
                if data.get('motion'):
                    data['motionReview'] = report_for(data)
                    data['priorMotion'] = comparison(data['motion'])
                return {'lesson':data,'failed':_jobs.get(doc,{}).get('failed',False)}
    def update(message):
        _jobs[doc]={'progress':message}

    def work():
        try:
            produce(doc,update)
            from lesson_repair import LocalReview
            with LocalReview() as reviewer:
                reviewer.revise(doc,update)
            animate(doc,update)
            update('Reviewing motion against speech')
            inspect(doc)
            update('Revising weak diagrams and replaying the video')
            improve(doc,update)
            _jobs.pop(doc,None)
        except (Exception,SystemExit) as exc:
            print('Lesson',doc,type(exc).__name__,flush=True)
            _jobs[doc]={'failed':True}
        finally:
            BUSY.release()

    with _guard:
        if not start or _jobs.get(doc,{}).get('progress'):
            return _jobs.get(doc,{})
        if not BUSY.acquire(blocking=False):
            raise BlockingIOError()
        update('Starting the local model')
        Thread(target=work,daemon=True).start()
        return _jobs.get(doc,{'progress':'Preparing lesson'})
