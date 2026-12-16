import json,os,time,threading,urllib.request,queue
EPS=["https://mainnet.base.org","https://base-rpc.publicnode.com"]
claims=json.load(open("data/claims_parsed.json"))
OUT="data/claim_txs.json"
res=json.load(open(OUT)) if os.path.exists(OUT) else {}
todo=[c["tx"] for c in claims if c["tx"] not in res]
print(f"{len(claims)} claims, {len(res)} cached, {len(todo)} to fetch",flush=True)
q=queue.Queue(); [q.put(t) for t in todo]
lock=threading.Lock(); st={"ok":0,"fail":0,"t0":time.time()}
gate=threading.Semaphore(1); last=[0.0]
def pace(rps=4.0):
    with gate:
        d=time.time()-last[0]
        if d<1.0/rps: time.sleep(1.0/rps-d)
        last[0]=time.time()
def worker(url):
    while True:
        try: tx=q.get_nowait()
        except queue.Empty: return
        for att in range(4):
            try:
                pace()
                req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,
                    "method":"eth_getTransactionByHash","params":[tx]}).encode(),
                    headers={"content-type":"application/json","user-agent":"airdrop-research/1.0 (read-only)"})
                r=json.load(urllib.request.urlopen(req,timeout=30))
                if "error" in r or not r.get("result"): raise RuntimeError(str(r)[:60])
                t=r["result"]
                with lock:
                    res[tx]={"from":t["from"].lower(),"nonce":int(t["nonce"],16),
                             "gasPrice":int(t.get("gasPrice","0x0"),16),"gas":int(t["gas"],16),
                             "maxFee":int(t["maxFeePerGas"],16) if t.get("maxFeePerGas") else None,
                             "maxPrio":int(t["maxPriorityFeePerGas"],16) if t.get("maxPriorityFeePerGas") else None,
                             "type":t.get("type"),"input_len":len(t.get("input","0x"))-2}
                    st["ok"]+=1
                    if st["ok"]%200==0:
                        json.dump(res,open(OUT,"w")); el=time.time()-st["t0"]
                        print(f"[{el/60:5.1f}m] {st['ok']}/{len(todo)} fail={st['fail']} eta={el/max(st['ok'],1)*(len(todo)-st['ok'])/60:.0f}m",flush=True)
                break
            except Exception as e:
                if att==3:
                    with lock: st["fail"]+=1
                else: time.sleep(1.5*(att+1))
ths=[threading.Thread(target=worker,args=(EPS[i%2],),daemon=True) for i in range(3)]
[t.start() for t in ths]; [t.join() for t in ths]
json.dump(res,open(OUT,"w"))
print(f"DONE ok={st['ok']} fail={st['fail']} total={len(res)} elapsed={(time.time()-st['t0'])/60:.1f}m",flush=True)
