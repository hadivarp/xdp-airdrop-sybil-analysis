import json,os,sys,time,urllib.request,urllib.error
CLM="0x13125738747498eEf7B17ccd9a0cce395BAb733F"
EPS=[("https://base.drpc.org",100),("https://base-pokt.nodies.app",50)]
START,END=51893855,52350000
OUT="data/claim_logs"; os.makedirs(OUT,exist_ok=True)
STATE="data/crawl_state.json"
def rpc(url,method,params,timeout=40):
    req=urllib.request.Request(url,data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode(),
        headers={"content-type":"application/json","user-agent":"airdrop-research/1.0 (read-only; polite 1rps)"})
    return json.load(urllib.request.urlopen(req,timeout=timeout))
done=set()
if os.path.exists(STATE): done=set(json.load(open(STATE)))
cur=START; i=0; ok=0; fail=0; t_start=time.time(); backoff=1.0
while cur<=END:
    ep,span=EPS[i%len(EPS)]; i+=1
    hi=min(cur+span-1,END); key=f"{cur}_{hi}"
    if key in done: cur=hi+1; continue
    p={"address":CLM,"fromBlock":hex(cur),"toBlock":hex(hi)}
    try:
        time.sleep(max(0,1.0-(time.time()%1.0)) if False else 1.0)   # <=1 req/s
        r=rpc(ep,"eth_getLogs",[p])
        if "error" in r: raise RuntimeError(json.dumps(r["error"])[:120])
        res=r["result"]
        if res: json.dump(res,open(f"{OUT}/{key}.json","w"))
        done.add(key); ok+=1; backoff=1.0; cur=hi+1
        if ok%100==0:
            json.dump(sorted(done),open(STATE,"w"))
            pct=(cur-START)/(END-START)*100; el=time.time()-t_start
            print(f"[{el/60:6.1f}m] {pct:5.1f}%  blk {cur:,}  ok={ok} fail={fail}  eta={el/max(pct,0.01)*(100-pct)/60:.0f}m",flush=True)
    except Exception as e:
        fail+=1; msg=str(e)[:80]
        if "429" in msg or "limit" in msg.lower():
            backoff=min(backoff*2,60); print(f"  backoff {backoff:.0f}s ({msg})",flush=True); time.sleep(backoff)
        else:
            time.sleep(2)
        if fail>400: print("too many failures, stopping",flush=True); break
json.dump(sorted(done),open(STATE,"w"))
print(f"DONE ok={ok} fail={fail} elapsed={(time.time()-t_start)/60:.1f}m",flush=True)
