import multiprocessing as mp
import threading
import time
from fastapi import HTTPException
from app.core.config import settings
from app.services.query_worker import worker

TIMEOUT_SECONDS = 10.0
_gate = threading.Lock()


def run_query(query: str):
    if not _gate.acquire(blocking=False):
        raise HTTPException(429, detail={'code':'busy','message':'Query lain sedang berjalan. Coba lagi.'})
    started = time.monotonic()
    ctx = mp.get_context('spawn')
    receive, send = ctx.Pipe(duplex=False)
    process = ctx.Process(target=worker, args=(send,query,settings.GRAPH_PATH,settings.CONCEPTS_PATH,settings.ENRICHMENT_PATH), daemon=True)
    try:
        process.start()
        send.close()
        completed = threading.Event()
        payload = []
        def read_result():
            try:
                payload.append(receive.recv())
            except (EOFError, OSError):
                pass
            finally:
                completed.set()
        reader = threading.Thread(target=read_result, daemon=True)
        reader.start()
        remaining = max(0, TIMEOUT_SECONDS - (time.monotonic()-started))
        if not completed.wait(remaining):
            raise HTTPException(504, detail={'code':'timeout','message':'Query melewati batas 10 detik. Sederhanakan query.'})
        if not payload:
            raise HTTPException(500, detail={'code':'worker_error','message':'Proses query berhenti tanpa hasil.'})
        result = payload[0]
        if 'error' in result:
            raise HTTPException(400 if result['error']=='invalid_query' else 500,
                                detail={'code':result['error'],'message':result['message']})
        result['elapsed_ms'] = round((time.monotonic()-started)*1000, 1)
        return result
    finally:
        if process.pid is not None:
            process.join(timeout=.05)
            if process.is_alive():
                process.terminate()
                process.join(timeout=.5)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()
        receive.close()
        send.close()
        _gate.release()
