"""Recompute every headline figure the report quotes, from data/ only.

Writes data/summary.json. Nothing in the prose may cite a number that this
script does not produce.
"""
import json, collections, statistics

E = 10**18

allocs = json.load(open("data/allocations.json"))
claimers = {a.lower() for a in json.load(open("data/claimers.json"))}
claims = json.load(open("data/claims_parsed.json"))
clusters = json.load(open("data/clusters.json"))
funding = json.load(open("data/funding.json"))
consol = json.load(open("data/consol_summary.json"))

# ---- distribution ------------------------------------------------------
alloc_total = sum(a["alloc"] for a in allocs)
by_addr = {a["address"].lower(): a["alloc"] for a in allocs}
claimed_total = sum(v for k, v in by_addr.items() if k in claimers)
lapsed = [k for k in by_addr if k not in claimers]
batches = collections.Counter(a["tx"] for a in allocs)

# ---- round-number allocations -----------------------------------------
whole = [a for a in allocs if a["alloc"] % E == 0]
round_big = [a for a in allocs if a["alloc"] in (100_000 * E, 200_000 * E)]
r100 = sum(1 for a in round_big if a["alloc"] == 100_000 * E)
r200 = sum(1 for a in round_big if a["alloc"] == 200_000 * E)

# ---- clustering (top-300 scope) ---------------------------------------
flagged = [r for r in clusters if r["tier"] in ("HIGH", "MEDIUM")]
infra = [r for r in clusters if r["tier"] == "EXCLUDED-INFRA"]
flagged_wallets = sum(r["n"] for r in flagged)
flagged_xdp = sum(r["alloc_total"] for r in flagged)
sample = sorted(by_addr.items(), key=lambda kv: -kv[1])
sample = [k for k, v in sample if k in claimers][:300]
sample_xdp = sum(by_addr[k] for k in sample)
resolved = sum(1 for k, v in funding.items() if "fund_block" in v)
internal_only = sum(1 for k, v in funding.items()
                    if "fund_block" in v and not v.get("funders"))
unresolved = sum(1 for k, v in funding.items() if "fund_block" not in v)

s = {
    # distribution
    "pool": 100_000_000,
    "eligible": len(allocs),
    "allocated_xdp": alloc_total / E,
    "claimed_addresses": len(claimers),
    "claimed_xdp": claimed_total / E,
    "claim_rate_pct": round(100 * len(claimers) / len(allocs), 1),
    "lapsed_addresses": len(lapsed),
    "lapsed_xdp": sum(by_addr[k] for k in lapsed) / E,
    "alloc_batches": len(batches),
    "alloc_batch_sizes": sorted(batches.values(), reverse=True),
    # round numbers
    "non_whole_allocations": len(allocs) - len(whole),
    "non_whole_pct": round(100 * (len(allocs) - len(whole)) / len(allocs), 1),
    "round_100k": r100,
    "round_200k": r200,
    "round_total_addresses": len(round_big),
    "round_total_xdp": sum(a["alloc"] for a in round_big) / E,
    # clustering, top-300 scope
    "cluster_scope": "top 300 claimants by allocation",
    "sample": len(sample),
    "sample_xdp": sample_xdp / E,
    "sample_share_of_claimed_pct": round(100 * sample_xdp / claimed_total, 1),
    "funding_resolved": resolved,
    "funding_internal_only": internal_only,
    "funding_unresolved": unresolved,
    "shared_funders": len(clusters),
    "infra_funders": len(infra),
    "infra_claimants": sum(r["n"] for r in infra),
    "clusters": len(flagged),
    "cluster_wallets": flagged_wallets,
    "cluster_xdp": flagged_xdp / E,
    "pct_of_sample_wallets": round(100 * flagged_wallets / len(sample), 1),
    "pct_of_sample_value": round(100 * flagged_xdp / sample_xdp, 1),
    # consolidation, all-claimant scope
    "consol_scope": "all 2,151 claimants",
    "consol_chunk_files": consol["crawl"]["chunk_files"],
    "consol_block_range": consol["crawl"]["block_range"],
    "consol_events": consol["crawl"]["events"],
    "claimants_with_outflow": consol["claimants_with_outflow"],
    "claimants_no_outflow": consol["claimants_no_outflow"],
    "pct_with_outflow": consol["pct_with_outflow"],
    "xdp_moved": consol["xdp_moved"],
    "destinations": consol["destinations_total"],
    "dest_contracts": consol["dest_contracts"],
    "dest_eoas": consol["dest_eoas"],
    "xdp_to_contracts": consol["xdp_to_contracts"],
    "xdp_to_eoas": consol["xdp_to_eoas"],
    "eoa_sinks_multi": consol["eoa_sinks_multi"],
    "eoa_sink_wallets": consol["eoa_sink_wallets"],
    "eoa_sink_xdp": consol["eoa_sink_xdp"],
    "latency_median_h": consol["latency_median_h"],
    "moved_within_1h": consol["moved_within_1h"],
    "moved_within_24h": consol["moved_within_24h"],
    "latency_n": consol["latency_n"],
    "clusters_corroborated": consol["clusters_corroborated"],
    "clusters_funder_is_sink": consol["clusters_funder_is_sink"],
    "clusters_sharing_a_destination": consol["clusters_sharing_a_destination"],
}
json.dump(s, open("data/summary.json", "w"), indent=1)
for k, v in s.items():
    print(f"{k:34s} {v}")
