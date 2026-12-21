"""Apply win-rule.md to a measure_planner.py output file: python win_table.py runs/decision.txt"""
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1]) if l.startswith("{")]
cells = {}
for r in rows:
    cells.setdefault((r["scenario"], r["profile"]), {}).setdefault(r["policy"], {})[r["seed"]] = r
allwin = True
print("scenario profile | seeds won | ref mean | imp mean | gain% | ref worst | imp worst | broke | slowest(ref/imp) | win")
for (sc, pr), pols in cells.items():
    ref, imp = pols["reference"], pols["improved"]
    seeds = sorted(ref)
    broke = sum(1 for s in seeds if imp[s].get("loss") is None) + sum(1 for s in seeds if ref[s].get("loss") is None)
    if broke:
        win = False; print(sc, pr, "BROKE", broke); allwin = False; continue
    rl = [ref[s]["loss"] for s in seeds]; il = [imp[s]["loss"] for s in seeds]
    won = sum(1 for a, b in zip(rl, il) if b < a)
    rm, im = sum(rl) / len(rl), sum(il) / len(il)
    gain = 100 * (rm - im) / rm
    win = gain >= 2 and won >= 4 and max(il) <= max(rl)
    allwin &= win
    print(f"{sc} {pr} | {won}/5 | {rm:.0f} | {im:.0f} | {gain:.1f} | {max(rl)} | {max(il)} | 0 | "
          f"{max(ref[s]['slowest'] for s in seeds)}/{max(imp[s]['slowest'] for s in seeds)} | {win}")
print("ALL WIN" if allwin else "NOT ALL WIN")
