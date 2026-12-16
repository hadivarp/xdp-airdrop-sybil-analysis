#!/usr/bin/env python3
"""XDP consolidation crawl: outbound XDP Transfer events from airdrop claimants.
Read-only. Polite: <=1 req/s, one endpoint, keep-alive connection, backoff on throttle. Resumable."""
import json,os,time,shutil,sys,http.client,socket
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # repo root
TOK="0x07b3D902783c3C12b077508c3B5c00113d1291D0"
TR="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
HOST="base.drpc.org"; PATH_="/"
START,END,SPAN=51893855,65182984,100
RPS=1.0; MIN_FREE_MB=500
HITS=os.path.join(BASE,"data","consol_full"); STATE=os.path.join(BASE,"data","state.json")
os.makedirs(HITS,exist_ok=True)
cl=json.load(open(os.path.join(BASE,"data","claimers.json")))
CLSET={"0x"+"0"*24+a[2:].lower() for a in cl}
TOPICS=[TR]   # topic0 only: cheap in CU. Filter by sender locally.
HDRS={"content-type":"application/json","user-agent":"airdrop-research/1.0 (read-only; polite 1rps)",
      "connection":"keep-alive","accept-encoding":"gzip"}
def log(m): print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {m}",flush=True)
def free_mb(): return shutil.disk_usage(BASE).free/1024/1024
conn=[None]
def getconn():
    if conn[0] is None:
        conn[0]=http.client.HTTPSConnection(HOST,timeout=90)
    return conn[0]
def drop():
    try:
        if conn[0]: conn[0].close()
    except Exception: pass
    conn[0]=None
def post(body):
    import gzip,io
    c=getconn()
    c.request("POST",PATH_,body=body,headers=HDRS)
    r=c.getresponse(); raw=r.read()
    if r.status!=200: raise RuntimeError(f"HTTP {r.status} {raw[:80]!r}")
    if r.getheader("content-encoding","")=="gzip": raw=gzip.decompress(raw)
    return json.loads(raw)

def fetch(a,b,depth=0):
    """getLogs [a,b]; split on 'max results' overflow. Returns list of raw logs."""
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_getLogs","params":[{"address":TOK,
        "fromBlock":hex(a),"toBlock":hex(b),"topics":TOPICS}]}).encode()
    time.sleep(1.0/RPS)
    r=post(body)
    if "error" in r:
        msg=json.dumps(r["error"])
        if ("max results" in msg or "-32602" in msg) and b>a:
            m=(a+b)//2
            return fetch(a,m,depth+1)+fetch(m+1,b,depth+1)
        raise RuntimeError(msg[:120])
    return r["result"]

state={"next":START,"done":0,"hits":0,"events":0}
if os.path.exists(STATE):
    state.update(json.load(open(STATE))); log(f"resuming at block {state['next']:,}")
else: log(f"starting fresh at {START:,}")
TOT=(END-START)//SPAN+1
log(f"range {START:,}-{END:,}  {TOT:,} chunks  filter={len(cl)} claimants")
backoff=1.0; t0=time.time(); n0=state["done"]; consec=0
while state["next"]<=END:
    if free_mb()<MIN_FREE_MB:
        log(f"ABORT: free disk {free_mb():.0f}MB < {MIN_FREE_MB}MB"); sys.exit(1)
    a=state["next"]; b=min(a+SPAN-1,END)
    try:
        res=fetch(a,b)
        hits=[e for e in res if len(e.get("topics",[]))>1 and e["topics"][1].lower() in CLSET]
        state["scanned"]=state.get("scanned",0)+len(res)
        if hits:
            json.dump(hits,open(f"{HITS}/{a}_{b}.json","w"))
            state["hits"]+=1; state["events"]+=len(hits)
        state["next"]=b+1; state["done"]+=1; backoff=1.0; consec=0
        if state["done"]%250==0:
            json.dump(state,open(STATE,"w"))
            el=time.time()-t0; dn=max(state["done"]-n0,1); rate=dn/max(el,1)
            log(f"{state['done']:,}/{TOT:,} ({state['done']/TOT*100:.1f}%) blk {state['next']:,} "
                f"hits={state['hits']} kept={state['events']:,} scanned={state.get('scanned',0):,} eta={(TOT-state['done'])/max(rate,1e-9)/3600:.1f}h free={free_mb():.0f}MB")
    except Exception as e:
        m=str(e)[:110]; consec+=1; drop()
        if any(k in m.lower() for k in ("429","rate limit","403","too many","-32005")):
            backoff=min(backoff*2,300); log(f"throttled, backoff {backoff:.0f}s :: {m}"); time.sleep(backoff)
        elif isinstance(e,(socket.gaierror,)) or "name resolution" in m.lower():
            w=min(5*consec,120); log(f"DNS failure, wait {w}s :: {m}"); time.sleep(w)
        else:
            log(f"error (retry 5s): {m}"); time.sleep(5)
        if consec>200: log("too many consecutive failures; exiting for restart"); sys.exit(1)
json.dump(state,open(STATE,"w"))
log(f"COMPLETE chunks={state['done']:,} hit-files={state['hits']} events={state['events']:,}")
