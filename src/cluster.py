import json,collections,datetime,csv
E=10**18; SPB=0.424; B0,T0=51893855,1790577057
def ts(b): return datetime.datetime.fromtimestamp(T0+(b-B0)*SPB,datetime.UTC)
allocs={a["address"]:a for a in json.load(open("data/allocations_enriched.json"))}
claims={c["addr"]:c for c in json.load(open("data/claims_parsed.json"))}
fund=json.load(open("data/funding.json"))
ok={k:v for k,v in fund.items() if "fund_block" in v}
prof={p["funder"]:p for p in json.load(open("data/funder_profiles.json"))}
# rebuild funder -> claimants from the full resolved set
f=collections.defaultdict(list)
for k,v in ok.items():
    for x in v.get("funders",[]): f[x["from"]].append((k,int(x["value"])))
INFRA_NONCE=10000
out=[]
for funder,g in sorted(f.items(),key=lambda kv:-len(kv[1])):
    if len(g)<2: continue
    p=prof.get(funder)
    nonce=p["nonce"] if p else None; isc=p["contract"] if p else None
    if nonce is None: continue
    members=[]
    for a,v in g:
        al=allocs.get(a,{}); cm=claims.get(a)
        members.append({"addr":a,"funded_wei":v,"alloc":al.get("alloc",0),
                        "fund_block":ok[a]["fund_block"],"claim_block":cm["blk"] if cm else None})
    members.sort(key=lambda m:m["fund_block"])
    vals=[m["funded_wei"] for m in members]
    fbs=[m["fund_block"] for m in members]
    cbs=[m["claim_block"] for m in members if m["claim_block"]]
    lat=[m["claim_block"]-m["fund_block"] for m in members if m["claim_block"] and m["claim_block"]>=m["fund_block"]]
    sig={}
    small_ctr = isc and nonce<1000 and p.get("codesize",0)<200
    sig["private_funder"]= (nonce<1000) and ((not isc) or small_ctr)
    sig["identical_amounts"]= len(vals)-len(set(vals))>0
    sig["tight_funding"]= (max(fbs)-min(fbs))<20000      # <2.4 h
    sig["tight_claims"]= len(cbs)>1 and (max(cbs)-min(cbs))<20000
    sig["fast_claim"]= len(lat)>0 and sum(lat)/len(lat)<50000
    sig["dust_funding"]= max(vals)<=10**16               # <=0.01 ETH
    score=sum(sig.values())
    tier="HIGH" if (sig["private_funder"] and score>=4) else ("MEDIUM" if (sig["private_funder"] and score>=3) else ("LOW" if sig["private_funder"] else "EXCLUDED-INFRA"))
    out.append({"funder":funder,"nonce":nonce,"contract":isc,"n":len(g),
                "alloc_total":sum(m["alloc"] for m in members),"score":score,"tier":tier,
                "signals":sig,"members":members})
out.sort(key=lambda r:(r["tier"]!="HIGH",r["tier"]!="MEDIUM",-r["score"],-r["n"]))
json.dump(out,open("data/clusters.json","w"),indent=1)
print(f"{'tier':<16}{'funder':<44}{'n':>3}{'nonce':>10}{'score':>6}  {'XDP total':>14}")
for r in out:
    print(f"{r['tier']:<16}{r['funder']:<44}{r['n']:>3}{r['nonce']:>10,}{r['score']:>6}  {r['alloc_total']/E:>14,.2f}")
flagged=[r for r in out if r["tier"] in ("HIGH","MEDIUM")]
print(f"\nflagged clusters: {len(flagged)}  wallets: {sum(r['n'] for r in flagged)}  XDP: {sum(r['alloc_total'] for r in flagged)/E:,.2f}")
print(f"excluded as infrastructure: {sum(1 for r in out if r['tier']=='EXCLUDED-INFRA')} funders covering {sum(r['n'] for r in out if r['tier']=='EXCLUDED-INFRA')} claimants")
with open("out/clustered_wallets.csv","w",newline="") as fh:
    w=csv.writer(fh); w.writerow(["address","cluster_id","confidence_tier","signals_tripped","funder","funder_nonce","funded_eth","allocation_xdp","fund_block","claim_block","claim_time_utc"])
    for i,r in enumerate(out):
        if r["tier"]=="EXCLUDED-INFRA": continue
        for m in r["members"]:
            w.writerow([m["addr"],f"C{i+1:03d}",r["tier"],
                        ";".join(k for k,v in r["signals"].items() if v),
                        r["funder"],r["nonce"],f"{m['funded_wei']/E:.6f}",f"{m['alloc']/E:.4f}",
                        m["fund_block"],m["claim_block"] or "",
                        ts(m["claim_block"]).isoformat() if m["claim_block"] else ""])
print("wrote out/clustered_wallets.csv")
