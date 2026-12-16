import json,os,time,threading,urllib.request,queue
EPS=["https://mainnet.base.org","https://base-rpc.publicnode.com","https://base.drpc.org"]
HEAD=66791466; ALLOC_BLK=51893855
top=json.load(open("data/top300.json"))
OUT="data/funding.json"
res=json.load(open(OUT)) if os.path.exists(OUT) else {}
todo=[t["address"] for t in top if t["address"] not in res]
print(f"top300: {len(top)}, cached {len(res)}, todo {len(todo)}",flush=True)
q=queue.Queue(); [q.put(a) for a in todo]
lock=threading.Lock(); st={"ok":0,"fail":0,"t0":time.time(),"calls":0}
gate=threading.Semaphore(1); last=[0.0]
def pace(rps=3.0):
    with gate:
        d=time.time()-last[0]
        if d<1.0/rps: time.sleep(1.0/rps-d)
        last[0]=time.time()
def rpc(url,method,params,_try=0):
    pace()
    with lock: st["calls"]+=1
    req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),
        headers={"content-type":"application/json","user-agent":"airdrop-research/1.0 (read-only)"})
    try:
        r=json.load(urllib.request.urlopen(req,timeout=35))
    except Exception as e:
        if _try<5:
            time.sleep(2.0*(_try+1))
            return rpc(EPS[(EPS.index(url)+1+_try)%len(EPS)],method,params,_try+1)
        raise
    if "error" in r: raise RuntimeError(str(r["error"])[:80])
    return r["result"]
def bal(url,a,b): return int(rpc(url,"eth_getBalance",[a,hex(b)]),16)
def worker(url):
    while True:
        try: a=q.get_nowait()
        except queue.Empty: return
        try:
            # upper bound: first sampled block with balance>0
            hi=None
            for b in [HEAD,ALLOC_BLK+2_000_000,ALLOC_BLK+200_000,ALLOC_BLK+20_000,ALLOC_BLK+2000,ALLOC_BLK]:
                if b<=HEAD and bal(url,a,b)>0: hi=b
            if hi is None:
                with lock: res[a]={"err":"no positive balance found"}; st["fail"]+=1
                continue
            lo=0
            if bal(url,a,lo)>0: lo=0; hi=0
            else:
                while lo<hi:   # first block with balance>0
                    m=(lo+hi)//2
                    if bal(url,a,m)>0: hi=m
                    else: lo=m+1
            fb=lo
            blk=rpc(url,"eth_getBlockByNumber",[hex(fb),True])
            funders=[]
            for tx in blk.get("transactions",[]):
                if (tx.get("to") or "").lower()==a.lower() and int(tx.get("value","0x0"),16)>0:
                    funders.append({"from":tx["from"].lower(),"value":str(int(tx["value"],16)),"hash":tx["hash"],
                                    "gasPrice":str(int(tx.get("gasPrice","0x0"),16)),"nonce":int(tx.get("nonce","0x0"),16)})
            with lock:
                res[a]={"fund_block":fb,"ts":int(blk["timestamp"],16),"funders":funders,
                        "internal":len(funders)==0}
                st["ok"]+=1
                if st["ok"]%25==0:
                    json.dump(res,open(OUT,"w")); el=time.time()-st["t0"]
                    print(f"[{el/60:5.1f}m] {st['ok']}/{len(todo)} calls={st['calls']} fail={st['fail']} eta={el/max(st['ok'],1)*(len(todo)-st['ok'])/60:.0f}m",flush=True)
        except Exception as e:
            with lock: st["fail"]+=1; res[a]={"err":str(e)[:90]}
ths=[threading.Thread(target=worker,args=(EPS[i%3],),daemon=True) for i in range(3)]
[t.start() for t in ths]; [t.join() for t in ths]
json.dump(res,open(OUT,"w"))
print(f"DONE ok={st['ok']} fail={st['fail']} calls={st['calls']} elapsed={(time.time()-st['t0'])/60:.1f}m",flush=True)
