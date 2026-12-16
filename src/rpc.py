import json,urllib.request,urllib.error,time,os,hashlib,threading
CALL_RPCS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
LOG_RPCS=["https://base.drpc.org","https://mainnet.base.org"]
CACHE="cache"; os.makedirs(CACHE,exist_ok=True)
_lock=threading.Lock(); _last=[0.0]
def _throttle(min_gap=0.12):
    with _lock:
        d=time.time()-_last[0]
        if d<min_gap: time.sleep(min_gap-d)
        _last[0]=time.time()
def call(method,params,cache=True,retries=6):
    key=hashlib.sha256(json.dumps([method,params],sort_keys=True).encode()).hexdigest()[:44]
    p=os.path.join(CACHE,f"{method}_{key}.json")
    if cache and os.path.exists(p):
        try: return json.load(open(p))
        except Exception: pass
    pool=LOG_RPCS if method=="eth_getLogs" else CALL_RPCS
    last=None
    for i in range(retries):
        url=pool[i%len(pool)]; _throttle()
        try:
            req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),headers={"content-type":"application/json","user-agent":"research/1.0"})
            r=json.load(urllib.request.urlopen(req,timeout=45))
            if "error" in r:
                last=r["error"]
                if "limit" in json.dumps(last).lower() or "range" in json.dumps(last).lower(): raise RangeTooBig(json.dumps(last))
                time.sleep(0.5+i*0.4); continue
            res=r["result"]
            if cache: json.dump(res,open(p,"w"))
            return res
        except RangeTooBig: raise
        except urllib.error.HTTPError as e:
            last=f"HTTP {e.code}"; time.sleep(0.8+i*0.7)
        except Exception as e:
            last=str(e)[:90]; time.sleep(0.7+i*0.5)
    raise RuntimeError(f"{method} failed after {retries}: {last}")
class RangeTooBig(Exception): pass
def h2i(x): return int(x,16) if isinstance(x,str) else x
def get_logs(addr,frm,to,topics=None,depth=0):
    """Adaptive-range eth_getLogs with recursive bisect on range errors."""
    pr={"address":addr,"fromBlock":hex(frm),"toBlock":hex(to)}
    if topics: pr["topics"]=topics
    try:
        return call("eth_getLogs",[pr])
    except RangeTooBig:
        if frm>=to: raise
        mid=(frm+to)//2
        return get_logs(addr,frm,mid,topics,depth+1)+get_logs(addr,mid+1,to,topics,depth+1)
