"""Watch sources locally. Build an isolated library per input and publish after verification."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from common import PROJECT, read_json, write_json
import media

ROOT=media.REVISED
STATE=ROOT/"local_status.json"
STOP=ROOT/".stop-queue"
PROGRESS=ROOT/".queue-progress.json"
LAST_STEPS={}
HERE=Path(__file__).resolve().parent


def file_id(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def stamp(pdf):
    stat=pdf.stat()
    return stat.st_size,stat.st_mtime_ns


@contextmanager
def lock():
    ROOT.mkdir(parents=True,exist_ok=True)
    with (ROOT/".local-queue.lock").open("a+b") as handle:
        if not handle.tell():
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if sys.platform=="win32":
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:
            raise SystemExit("Yerel üretim kuyruğu zaten çalışıyor.") from e
        yield


def stop():
    ROOT.mkdir(parents=True,exist_ok=True)
    STOP.touch()
    print("Durdurma isteği kaydedildi. İşlenen PDF varsa tamamlanacak.")


def start_reader():
    """Reuse the loopback server, or start a companion for this watcher only."""
    try:
        with socket.create_connection(("127.0.0.1",8766),timeout=1):
            return None
    except OSError:
        return subprocess.Popen([sys.executable,str(HERE/"serve.py"),"--port","8766"],
                                cwd=PROJECT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))


def complete(key):
    folder=ROOT/key
    if not all((folder/file).is_file() for file in
               ("extract.json","summary.json","listen.json","deep.json","topics.json","topic-text.json")):
        return False
    try:
        # media.row also checks full narration and video in the original edition.
        item=media.row(key,decode=True)
        for name in ("listen","deep","topics"):
            plan=read_json(folder/(name+".json"))
            if name=="topics" and plan["fingerprint"]!=read_json(folder/"topic-text.json")["fingerprint"]:
                return False
            if not media.playable(folder/plan["audio"],plan["duration"],decode=True):
                return False
        return all(item.get(field) for field in media.REQUIRED)
    except (OSError,ValueError,KeyError):
        return False


def refresh():
    import library
    import listen
    import listen_checks
    import topics
    library.publish()
    rows=media.publish()
    listen.index(rows)
    listen.index(rows,extended=True)
    topics.index(rows)
    listen_checks.publish(rows)


def promote(stage,key):
    """Keep the previous edition available for rollback, including its PDF page images."""
    source=stage/"output"/"updated"/key
    target=ROOT/key
    if source.resolve().parent!=(stage/"output"/"updated").resolve() or target.resolve().parent!=ROOT.resolve():
        raise ValueError("Geçersiz kaynak dizini.")
    if not source.is_dir():
        raise ValueError("Üretim dizini bulunamadı.")
    catalog=ROOT/"papers.json"
    prior=read_json(catalog) if catalog.exists() else []
    entry=next(e for e in read_json(source.parent/"papers.json") if e["id"]==key)
    updated=[entry if e["id"]==key else e for e in prior]
    if entry not in updated:
        updated.append(entry)
    saved=None
    if target.exists():
        history=media.ROOT/".previous"
        history.mkdir(exist_ok=True)
        saved=history/(key+"-"+str(time.time_ns()))
        if saved.resolve().parent!=history.resolve():
            raise ValueError("Geçersiz yedek dizini.")
        target.rename(saved)
    try:
        source.rename(target)
        write_json(catalog,updated,1)
        refresh()
    except BaseException:
        if target.exists() and not source.exists():
            target.rename(source)
        if saved is not None:
            saved.rename(target)
        if prior or not updated:
            write_json(catalog,prior,1)
        else:
            catalog.unlink(missing_ok=True)
        refresh()
        raise


def process(pdf,key,digest,cpu):
    # Same filesystem as the live edition, so no half-copied folder can be published.
    with tempfile.TemporaryDirectory(prefix=".incoming-",dir=media.ROOT) as tmp:
        stage=Path(tmp)
        inputs=stage/"sources"
        inputs.mkdir()
        copy=inputs/pdf.name
        shutil.copyfile(pdf,copy)
        if file_id(copy)!=digest:
            raise ValueError("Kopyalama sırasında PDF değişti.")
        env=dict(os.environ,STRUDY_PROJECT=str(stage),STRUDY_OUTPUT=str(stage/"output"/"updated"),
                 HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
                 PYTHONUTF8="1",TOKENIZERS_PARALLELISM="false")
        if not cpu:
            try:
                from fill_voice_cache import gpu_free
                cpu=gpu_free()<7800
            except (OSError,ValueError,IndexError,subprocess.SubprocessError):
                cpu=True
        script=[sys.executable,"-u",str(HERE/"produce.py"),"--gate"]
        env["STRUDY_PROGRESS"]=str(PROGRESS)
        PROGRESS.unlink(missing_ok=True)
        global LAST_STEPS
        LAST_STEPS={}
        try:
            subprocess.run(script+(["--cpu"] if cpu else []),env=env,cwd=stage,check=True)
        finally:
            # Adım geçmişi dosyanın durum kaydına geçer: uygulama biten veya başarısız işin adımlarını gösterir.
            try:
                step=read_json(PROGRESS) if PROGRESS.exists() else {}
                LAST_STEPS={k:step[k] for k in ("plan","history","device") if k in step}
                if LAST_STEPS.get("history") and LAST_STEPS["history"][-1].get("end") is None:
                    LAST_STEPS["history"][-1]["end"]=int(time.time())
            except (OSError,ValueError):
                LAST_STEPS={}
            PROGRESS.unlink(missing_ok=True)
        receipt=read_json(stage/"output"/"updated"/key/"checks.json")
        if not receipt["passed"] or file_id(pdf)!=digest:
            raise ValueError("Kontrol geçmedi veya PDF üretim sırasında değişti.")
        promote(stage,key)
        return receipt


def watch(cpu=False,once=False,interval=5):
    import extract_paper
    sources=PROJECT/"sources"
    sources.mkdir(exist_ok=True)
    with lock():
        STOP.unlink(missing_ok=True)
        previous={}
        completed={}
        failures={}
        status=read_json(STATE) if STATE.exists() else {"files":{}}
        status["scanned"]=False
        server=None if once else start_reader()
        def update(phase,name="",message=""):
            status.update(phase=phase,current=name,detail=message,updated=int(time.time()),pid=os.getpid())
            write_json(STATE,status,1)
            print(phase,name,message,flush=True)
        update("İzleniyor")
        print("http://127.0.0.1:8766/reader/player/library.html",flush=True)
        heartbeat=time.monotonic()
        try:
            while not STOP.exists():
                _,paths=extract_paper.discover_papers(sources,extract_paper.CATALOG)
                seen={}
                for key,pdf in paths.items():
                    if STOP.exists():
                        break
                    try:
                        current=stamp(pdf)
                    except FileNotFoundError:
                        continue
                    seen[key]=current
                    if not current[0] or previous.get(key)!=current or completed.get(key)==current:
                        continue
                    attempts,retry=failures.get((key,current),(0,0))
                    if attempts>=3 or time.monotonic()<retry:
                        continue
                    try:
                        digest=file_id(pdf)
                        last=status["files"].get(key,{})
                        # Adopt previously produced records only when the extraction is newer.
                        existing=ROOT/key/"extract.json"
                        if ((last.get("sha256")==digest or (not last and existing.exists()
                             and current[1]<=existing.stat().st_mtime_ns)) and complete(key)):
                            status["files"][key]=dict(name=pdf.name,sha256=digest)
                            completed[key]=current
                            continue
                        update("Üretiliyor",pdf.name)
                        receipt=process(pdf,key,digest,cpu or attempts>0)
                        completed[key]=current
                        status["files"][key]=dict(name=pdf.name,sha256=digest,finished=int(time.time()),**LAST_STEPS)
                        status.get("errors",{}).pop(key,None)
                        update("Hazır",pdf.name,f"{receipt['sentences']} cümle doğrulandı.")
                    except (Exception,SystemExit) as error:
                        failures[key,current]=(attempts+1,time.monotonic()+60*(attempts+1))
                        status.setdefault("errors",{})[key]=dict(name=pdf.name,attempts=attempts+1,
                                                                  detail=str(error)[-360:],**LAST_STEPS)
                        LAST_STEPS.clear()
                        update("Bekliyor",pdf.name,f"Deneme {attempts+1}/3 · {str(error)[-280:]}")
                stable=previous==seen
                previous=seen
                completed={k:v for k,v in completed.items() if k in seen}
                if not stable:
                    status["scanned"]=False
                if stable and (not status["scanned"] or status["phase"]!="İzleniyor"
                               or time.monotonic()-heartbeat>=60):
                    heartbeat=time.monotonic()
                    status["errors"]={k:v for k,v in status.get("errors",{}).items() if k in seen and k not in completed}
                    status["scanned"]=True
                    if not once and (server is None or server.poll() is not None):
                        server=start_reader()
                    update("İzleniyor")
                if stable and once:
                    if any(k in seen and completed.get(k)!=seen[k] for k in paths):
                        raise SystemExit("Doğrulanamayan PDF var.")
                    break
                if not STOP.exists():
                    time.sleep(interval)
        except KeyboardInterrupt:
            pass
        finally:
            STOP.unlink(missing_ok=True)
            update("Durduruldu")
            if server is not None and server.poll() is None:
                server.terminate()
                server.wait()
