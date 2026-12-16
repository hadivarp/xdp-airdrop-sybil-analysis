"""Turn the consolidation aggregate into the figures the report quotes.

Reads  data/consol_agg.json, data/consol_dests.json, data/clusters.json
Writes data/consol_summary.json (aggregates only, no sink addresses).
Also writes data/consol_sinks.csv locally for the author; that file is
gitignored and deliberately not published - see README, Finding 4.
Every number the report prints comes from here.
"""
import json, csv, collections, statistics

E = 10**18
agg = json.load(open("data/consol_agg.json"))
dcls = json.load(open("data/consol_dests.json"))
clusters = json.load(open("data/clusters.json"))
pd_ = agg["per_dest"]
pc = agg["per_claimant"]

flagged = [r for r in clusters if r["tier"] in ("HIGH", "MEDIUM")]
flagged_addrs = {m["addr"].lower() for r in flagged for m in r["members"]}

def kind(d):
    # Only contracts are published in consol_dests.json; a destination that is
    # absent from it is a plain wallet whose address is deliberately withheld.
    return "contract" if dcls.get(d, {}).get("contract") else "eoa"

# ---- destination split -------------------------------------------------
split = collections.Counter()
val = collections.Counter()
for d, v in pd_.items():
    k = kind(d)
    split[k] += 1
    val[k] += v["received"]

# ---- EOA sinks fed by 2+ distinct claimants ----------------------------
sinks = []
for d, v in pd_.items():
    if kind(d) == "eoa" and v["n_senders"] >= 2:
        sinks.append({
            "sink": d,
            "n_senders": v["n_senders"],
            "n_transfers": v["n_transfers"],
            "xdp": v["received"] / E,
            "first_blk": v["first_blk"],
            "last_blk": v["last_blk"],
            "sink_is_itself_a_claimant": v["is_claimant"],
            "senders": v["senders"],
            "flagged_senders": sorted(set(v["senders"]) & flagged_addrs),
        })
sinks.sort(key=lambda s: (-s["n_senders"], -s["xdp"]))
sink_wallets = sorted({a for s in sinks for a in s["senders"]})
sink_xdp = sum(s["xdp"] for s in sinks)

# ---- does consolidation corroborate the funding-graph clusters? --------
corrob = []
for r in flagged:
    f = r["funder"].lower()
    mem = [m["addr"].lower() for m in r["members"]]
    dests_by_member = {a: set(pc[a]["dests"]) for a in mem if a in pc}
    shared = set.intersection(*dests_by_member.values()) if len(dests_by_member) > 1 else set()
    # the funder itself receiving XDP back from the wallets it bankrolled
    back = sorted(set(pd_[f]["senders"]) & set(mem)) if f in pd_ else []
    corrob.append({
        "funder": f, "tier": r["tier"], "n": r["n"],
        "members_with_outflow": len(dests_by_member),
        "shared_destination_count": len(shared),
        "shared_eoa_destination_count": sum(1 for d in shared if kind(d) == "eoa"),
        "funder_is_sink": bool(back),
        "xdp_returned_to_funder": (pd_[f]["received"] / E) if back else 0.0,
        "xdp_moved": sum(pc[a]["sent"] for a in mem if a in pc) / E,
        "corroborated": bool(back) or bool(shared),
        "members_paying_funder_back_count": len(back),
    })

# ---- speed from claim to first outflow ---------------------------------
SPB = 0.424
lat = [v["blocks_to_first_out"] for v in pc.values()
       if v["blocks_to_first_out"] is not None and v["blocks_to_first_out"] >= 0]
lat_h = sorted(x * SPB / 3600 for x in lat)
within = lambda h: sum(1 for x in lat_h if x <= h)

# ---- held vs moved -----------------------------------------------------
moved_all = agg["xdp_moved"] / E
no_out = agg["claimants_no_outflow"]

summary = {
    "crawl": {
        "chunk_files": agg["chunk_files"],
        "block_range": agg["block_range"],
        "events": agg["events_total"],
    },
    "claimants_total": agg["claimants_total"],
    "claimants_with_outflow": agg["claimants_with_outflow"],
    "claimants_no_outflow": no_out,
    "pct_with_outflow": round(100 * agg["claimants_with_outflow"] / agg["claimants_total"], 1),
    "xdp_moved": moved_all,
    "destinations_total": agg["destinations"],
    "dest_contracts": split["contract"],
    "dest_eoas": split["eoa"],
    "dest_unclassified": split["unclassified"],
    "xdp_to_contracts": val["contract"] / E,
    "xdp_to_eoas": val["eoa"] / E,
    "xdp_to_unclassified": val["unclassified"] / E,
    "multi_sender_dests_all": sum(1 for v in pd_.values() if v["n_senders"] >= 2),
    "eoa_sinks_multi": len(sinks),
    "eoa_sink_wallets": len(sink_wallets),
    "eoa_sink_xdp": sink_xdp,
    "largest_eoa_sink": {k: sinks[0][k] for k in ("n_senders", "xdp")} if sinks else None,
    "flagged_wallets": len(flagged_addrs),
    "flagged_with_outflow": sum(1 for a in flagged_addrs if a in pc),
    "clusters_total": len(flagged),
    "clusters_sharing_a_destination": sum(1 for c in corrob if c["shared_destination_count"]),
    "clusters_funder_is_sink": sum(1 for c in corrob if c["funder_is_sink"]),
    "clusters_corroborated": sum(1 for c in corrob if c["corroborated"]),
    "wallets_paying_funder_back": sum(c["members_paying_funder_back_count"] for c in corrob),
    "xdp_returned_to_funders": sum(c["xdp_returned_to_funder"] for c in corrob),
    "latency_median_h": round(statistics.median(lat_h), 2) if lat_h else None,
    "latency_n": len(lat_h),
    "moved_within_1h": within(1), "moved_within_24h": within(24), "moved_within_7d": within(24 * 7),
    "corroboration": corrob,
}
json.dump(summary, open("data/consol_summary.json", "w"), indent=1)

with open("data/consol_sinks.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["sink_address", "distinct_claimant_senders", "transfers", "xdp_received",
                "first_block", "last_block", "sink_is_itself_a_claimant",
                "flagged_cluster_senders"])
    for s in sinks:
        w.writerow([s["sink"], s["n_senders"], s["n_transfers"], f"{s['xdp']:.4f}",
                    s["first_blk"], s["last_blk"], s["sink_is_itself_a_claimant"],
                    ";".join(s["flagged_senders"])])

print(f"claimants with outflow : {summary['claimants_with_outflow']}/{summary['claimants_total']}"
      f" ({summary['pct_with_outflow']}%)   never moved: {no_out}")
print(f"XDP moved              : {moved_all:,.2f}")
print(f"destinations           : {agg['destinations']}  "
      f"contracts={split['contract']} eoa={split['eoa']} unclassified={split['unclassified']}")
print(f"  value to contracts   : {val['contract']/E:,.0f}")
print(f"  value to EOAs        : {val['eoa']/E:,.0f}")
print(f"EOA sinks (>=2 senders): {len(sinks)}  feeding wallets={len(sink_wallets)}  "
      f"XDP={sink_xdp:,.0f}")
print(f"clusters corroborated  : {summary['clusters_corroborated']} of {len(flagged)}"
      f"  (funder-is-sink {summary['clusters_funder_is_sink']}, "
      f"shared-destination {summary['clusters_sharing_a_destination']})")
print(f"  wallets paying funder back: {summary['wallets_paying_funder_back']}"
      f"  XDP returned: {summary['xdp_returned_to_funders']:,.0f}")
print(f"median claim->first move: {summary['latency_median_h']} h  "
      f"(<=1h {within(1)}, <=24h {within(24)}, <=7d {within(24*7)} of {len(lat_h)})")
print("\ntop EOA sinks:")
for s in sinks[:10]:
    print(f"  {s['sink']}  senders={s['n_senders']:>3}  xdp={s['xdp']:>14,.0f}"
          f"  flagged={len(s['flagged_senders'])}")
