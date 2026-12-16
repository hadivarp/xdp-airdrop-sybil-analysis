"""Regenerate the consolidation-dependent parts of out/chartdata.js.

The claim curve, funder network and gas heatmap are unchanged by this pass and
are carried over from the existing file. Only D.summary and D.sankey are
rebuilt, from the full-set consolidation data.
"""
import json, os

E = 10**18
s = json.load(open("data/summary.json"))
c = json.load(open("data/consol_summary.json"))
agg = json.load(open("data/consol_agg.json"))
dcls = json.load(open("data/consol_dests.json"))
pd_ = agg["per_dest"]

CHARTS = "docs/chartdata.js" if os.path.isdir("docs") else "out/chartdata.js"
src = open(CHARTS).read()
D = json.loads(src[src.index("{"): src.rstrip().rstrip(";").rindex("}") + 1])

# ---- stat tiles --------------------------------------------------------
D["summary"] = {
    "eligible": s["eligible"],
    "claimed": s["claimed_addresses"],
    "clusters": s["clusters"],
    "wallets": s["cluster_wallets"],
    "xdp": s["cluster_xdp"],
    "pct_of_sample_value": s["pct_of_sample_value"],
    "infra_claimants": s["infra_claimants"],
    "corroborated": s["clusters_corroborated"],
    "with_outflow": s["claimants_with_outflow"],
    "pct_with_outflow": s["pct_with_outflow"],
    "sinks": s["eoa_sinks_multi"],
    "sink_wallets": s["eoa_sink_wallets"],
}

# ---- sankey: where the tokens went, full set ---------------------------
# derived in-process: the sink addresses are deliberately not published
sink_set = {d for d, v in pd_.items()
            if not dcls.get(d, {}).get("contract") and v["n_senders"] >= 2}

CONTRACT = "contract — router / pool / deposit"
SHARED = "wallet — shared by 2+ claimants"
SINGLE = "wallet — single claimant"


def kind(d):
    if dcls.get(d, {}).get("contract"):
        return CONTRACT
    return SHARED if d in sink_set else SINGLE


buckets = {CONTRACT: 0, SHARED: 0, SINGLE: 0}
for d, v in pd_.items():
    buckets[kind(d)] += v["received"]

# Contracts are public infrastructure and are named. Plain wallets are people:
# their addresses are withheld here, as they are everywhere else in this report.
def label(d):
    return d if dcls.get(d, {}).get("contract") else "(wallet address withheld)"

D["sankey"] = {
    "agg": [[k, buckets[k] / E] for k in (CONTRACT, SHARED, SINGLE)],
    "total": sum(buckets.values()) / E,
    "top": [[label(d), pd_[d]["received"] / E, kind(d)]
            for d in sorted(pd_, key=lambda x: -pd_[x]["received"])[:12]],
}
D["sankey_dest"] = [[label(d), pd_[d]["n_senders"], pd_[d]["received"] / E, kind(d)]
                    for d in sorted(pd_, key=lambda x: -pd_[x]["n_senders"])[:20]]
D["consol"] = {
    "claimants_with_outflow": s["claimants_with_outflow"],
    "claimants_no_outflow": s["claimants_no_outflow"],
    "destinations": s["destinations"],
    "contracts": s["dest_contracts"],
    "eoas": s["dest_eoas"],
    "sinks": s["eoa_sinks_multi"],
    "sink_wallets": s["eoa_sink_wallets"],
    "sink_xdp": s["eoa_sink_xdp"],
    "median_h": s["latency_median_h"],
    "corroborated": s["clusters_corroborated"],
    "funder_is_sink": s["clusters_funder_is_sink"],
}

open(CHARTS, "w").write("const D=" + json.dumps(D) + ";\n")
print("sankey buckets:")
for k, v in buckets.items():
    print(f"  {k:36s} {v/E:>14,.0f}  ({100*v/sum(buckets.values()):>4.1f}%)")
print(f"  {'TOTAL':36s} {sum(buckets.values())/E:>14,.0f}")
print(f"\nwrote {CHARTS}  ({len(json.dumps(D)):,} bytes)")
