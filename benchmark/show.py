import json, sys
for l in open(sys.argv[1], encoding="utf-8"):
    r = json.loads(l)
    if r["mode"] == "concurrent": print("concurrent", r["ok"], r["seconds"]); continue
    print("OK " if r["ok"] else "BAD", r["mode"][:6], r["group"], r["seconds"], r["route"], "|", r["said"][:60], "" if r["ok"] else f"\n      -> {r['summary'][:260]} {r['wrong']} {r['miss']} {r['used']}")
