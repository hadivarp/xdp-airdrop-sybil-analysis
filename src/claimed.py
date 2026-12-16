import json,os,time,threading,urllib.request,queue
CLM="0x13125738747498eEf7B17ccd9a0cce395BAb733F"
EPS=["https://mainnet.base.org","https://base-rpc.publicnode.com"]   # NOT drpc (crawler owns it)
allocs=json.load(open("data/allocations.json"))
OUT="data/claimed.json"
res=json.load(open(OUT)) if os.path.exists(OUT) else {}
todo=[a["address"] for a in allocs if a["address"] not in res]
print(f"{len(allocs)} allocations, {len(res)} cached, {len(todo)} to fetch",flush=True)
q=queue.Queue(); [q.put(a) for a in todo]
lock=threading.Lock(); st={"ok":0,"fail":0,"t0":time.time()}
gate=threading.Semaphore(1); last=[0.0]
def pace(rps=6.0):
    with gate:
        d=time.time()-last[0]
        if d<1.0/rps: time.sleep(1.0/rps-d)
        last[0]=time.time()
def worker(url):
    while True:
        try: addr=q.get_nowait()
        except queue.Empty: return
        for att in range(4):
            try:
                pace()
                data="0xc884ef83"+"0"*24+addr[2:].lower()   # claimed(address)
                req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":"eth_call",
                    "params":[{"to":CLM,"data":data},"latest"]}).encode(),
                    headers={"content-type":"application/json","user-agent":"airdrop-research/1.0 (read-only)"})
                r=json.load(urllib.request.urlopen(req,timeout=30))
                if "error" in r: raise RuntimeError(str(r["error"])[:80])
                with lock:
                    res[addr]=int(r["result"],16); st["ok"]+=1
                    if st["ok"]%300==0:
                        json.dump(res,open(OUT,"w")); el=time.time()-st["t0"]
                        print(f"[{el/60:5.1f}m] {st['ok']}/{len(todo)} fail={st['fail']} eta={el/max(st['ok'],1)*(len(todo)-st['ok'])/60:.0f}m",flush=True)
                break
            except Exception as e:
                if att==3:
                    with lock: st["fail"]+=1
                else: time.sleep(1.2*(att+1))
ths=[threading.Thread(target=worker,args=(EPS[i%2],),daemon=True) for i in range(4)]
[t.start() for t in ths]; [t.join() for t in ths]
json.dump(res,open(OUT,"w"))
print(f"DONE ok={st['ok']} fail={st['fail']} total={len(res)} elapsed={(time.time()-st['t0'])/60:.1f}m",flush=True)
