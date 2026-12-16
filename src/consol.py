"""Consolidation pass: outbound XDP transfers by the 2,151 claimants.

Stage 1 (offline) parses the crawl output into per-claimant and per-destination
aggregates. Stage 2 (network, cached) classifies each destination as contract or
EOA so that "sold into a pool" can be told apart from "swept to a wallet".
Run: python3 consol.py          -> data/consol_agg.json
     python3 consol.py classify -> data/consol_dests.json
"""
import json, os, glob, collections, sys, datetime

E = 10**18
HITS = "data/consol_full"
ZERO = "0x0000000000000000000000000000000000000000"


def topic_addr(t):
    return "0x" + t[-40:].lower()


def load_events():
    """Every outbound XDP Transfer whose sender is a claimant, deduped."""
    claimers = {a.lower() for a in json.load(open("data/claimers.json"))}
    seen, evs = set(), []
    files = sorted(glob.glob(os.path.join(HITS, "*.json")))
    for p in files:
        for e in json.load(open(p)):
            key = (e["transactionHash"], e["logIndex"])
            if key in seen:
                continue
            seen.add(key)
            frm = topic_addr(e["topics"][1])
            if frm not in claimers:
                continue
            evs.append({
                "frm": frm,
                "to": topic_addr(e["topics"][2]),
                "amt": int(e["data"], 16),
                "blk": int(e["blockNumber"], 16),
                "ts": int(e["blockTimestamp"], 16),
                "tx": e["transactionHash"],
            })
    evs.sort(key=lambda x: (x["blk"], x["tx"]))
    return claimers, files, evs


def main():
    claimers, files, evs = load_events()
    claims = {c["addr"].lower(): c for c in json.load(open("data/claims_parsed.json"))}
    allocs = {a["address"].lower(): a["alloc"] for a in json.load(open("data/allocations.json"))}

    senders = collections.defaultdict(list)
    dests = collections.defaultdict(list)
    for e in evs:
        senders[e["frm"]].append(e)
        dests[e["to"]].append(e)

    # per-claimant outflow summary
    per = {}
    for a, es in senders.items():
        sent = sum(e["amt"] for e in es)
        first = min(es, key=lambda e: e["blk"])
        cb = claims[a]["blk"] if a in claims else None
        per[a] = {
            "n_out": len(es),
            "sent": sent,
            "alloc": allocs.get(a, 0),
            "first_out_blk": first["blk"],
            "first_out_ts": first["ts"],
            "claim_blk": cb,
            "blocks_to_first_out": (first["blk"] - cb) if cb else None,
            "dests": sorted({e["to"] for e in es}),
        }

    # per-destination summary
    pd = {}
    for d, es in dests.items():
        srcs = sorted({e["frm"] for e in es})
        pd[d] = {
            "n_transfers": len(es),
            "n_senders": len(srcs),
            "received": sum(e["amt"] for e in es),
            "senders": srcs,
            "first_blk": min(e["blk"] for e in es),
            "last_blk": max(e["blk"] for e in es),
            "is_claimant": d in claimers,
        }

    agg = {
        "chunk_files": len(files),
        "events_total": len(evs),
        "claimants_total": len(claimers),
        "claimants_with_outflow": len(senders),
        "claimants_no_outflow": len(claimers) - len(senders),
        "destinations": len(dests),
        "xdp_moved": sum(e["amt"] for e in evs),
        "block_range": [min(e["blk"] for e in evs), max(e["blk"] for e in evs)],
        "per_claimant": per,
        "per_dest": pd,
    }
    json.dump(agg, open("data/consol_agg.json", "w"))

    print(f"files={len(files)}  events={len(evs)}  senders={len(senders)}  dests={len(dests)}")
    print(f"claimants with outflow: {len(senders)}/{len(claimers)} "
          f"({100*len(senders)/len(claimers):.1f}%)")
    print(f"XDP moved: {agg['xdp_moved']/E:,.2f}")
    multi = [d for d, v in pd.items() if v["n_senders"] >= 2]
    print(f"destinations fed by >=2 claimants: {len(multi)}")
    print("\ntop destinations by distinct senders:")
    for d, v in sorted(pd.items(), key=lambda kv: -kv[1]["n_senders"])[:12]:
        print(f"  {d}  senders={v['n_senders']:>4}  transfers={v['n_transfers']:>4}  "
              f"xdp={v['received']/E:>16,.0f}")


if __name__ == "__main__" and len(sys.argv) == 1:
    main()


def classify():
    """eth_getCode each destination: contract (sold/staked/bridged) vs EOA (swept)."""
    import rpc
    agg = json.load(open("data/consol_agg.json"))
    pd = agg["per_dest"]
    # Full map is kept locally (gitignored); only the contract entries are
    # published - a destination absent from data/consol_dests.json is an EOA.
    FULL = "data/consol_dests_full.json"
    out = {}
    if os.path.exists(FULL):
        out = json.load(open(FULL))
    todo = [d for d in pd if d not in out]
    print(f"classifying {len(todo)} of {len(pd)} destinations")
    for i, d in enumerate(todo, 1):
        try:
            code = rpc.call("eth_getCode", [d, "latest"])
            out[d] = {"contract": len(code) > 2, "codesize": max(0, (len(code) - 2) // 2)}
        except Exception as ex:
            out[d] = {"contract": None, "err": str(ex)[:60]}
        if i % 100 == 0:
            json.dump(out, open(FULL, "w"))
            print(f"  {i}/{len(todo)}")
    json.dump(out, open(FULL, "w"))
    json.dump({d: v for d, v in out.items() if v.get("contract")},
              open("data/consol_dests.json", "w"))
    ok = [d for d in out if out[d].get("contract") is not None]
    print(f"done: {len(ok)} classified, "
          f"{sum(1 for d in ok if out[d]['contract'])} contracts, "
          f"{sum(1 for d in ok if not out[d]['contract'])} EOAs, "
          f"{len(out)-len(ok)} failed")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "classify":
    classify()
