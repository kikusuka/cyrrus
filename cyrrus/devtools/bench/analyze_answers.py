import json, collections, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = json.load(open(sys.argv[1], encoding="utf-8"))
rows = d["rows"]
agg = collections.defaultdict(lambda: collections.Counter())
for r in rows:
    agg[(r["scenario"], r["strategy"])][r["category"]] += 1
strats = ["cyrrus", "bm25_all", "recent_n", "full_dump", "no_memory"]
for sc in sorted({r["scenario"] for r in rows}):
    line = "%-22s" % sc
    for s in strats:
        c = agg.get((sc, s), {})
        t = sum(c.values())
        line += " %s=%.2f" % (s[:6], c.get("correct", 0) / t if t else 0)
    print(line)
print()
for r in rows:
    if r["strategy"] == "cyrrus" and r["category"] != "correct":
        print(r["scenario"], "|", r["query"], "|", r["category"],
              "| inj", r["injected_tokens"], "|", r["answer"][:60])
