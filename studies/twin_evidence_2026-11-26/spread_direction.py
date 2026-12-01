"""30 Nov 2026: spread and direction of the 5-min forecast errors, for a reviewer's questions.
Reads study1_pairs.csv (449 forecast pairs from 117 changes). Prints, per forecast:
mean absolute error, SD of the error (pooled over pairs, and over changes after averaging each change's pairs),
mean signed error (forecast minus measured), share too high and too low."""
import csv, statistics as st, collections, sys
rows=list(csv.DictReader(open(sys.argv[1] if len(sys.argv)>1 else 'study1_pairs.csv')))
print('pairs',len(rows),'changes',len({r['uid'] for r in rows}))
for k,name in (('twin','twin as specified'),('nc','no change'),('noslope','slope term off')):
  for sub,flt in (('all',lambda r:True),('increases',lambda r:r['sign']=='1'),('decreases',lambda r:r['sign']=='-1')):
    R=[r for r in rows if flt(r)]
    se=[float(r['se_'+k]) for r in R]; ae=[abs(x) for x in se]
    g=collections.defaultdict(list)
    for r in R: g[r['uid']].append(float(r['se_'+k]))
    ch=[st.mean(v) for v in g.values()]
    print(f"{name:18s} {sub:9s} n_pairs={len(R):3d} n_changes={len(ch):3d} MAE={st.mean(ae):5.2f} "
          f"SD_signed_pairs={st.stdev(se):5.2f} SD_signed_changes={st.stdev(ch):5.2f} bias={st.mean(se):+5.2f} "
          f"too_high={sum(x>0 for x in se)/len(se):.0%} too_low={sum(x<0 for x in se)/len(se):.0%} "
          f"low_by_5plus={sum(x<=-5 for x in se)/len(se):.0%} high_by_5plus={sum(x>=5 for x in se)/len(se):.0%}")


# 30 Nov 2026, a reviewer's outline: false positives and false negatives. A forecast "calls a BP drop" when it is below
# 65 mmHg; the truth is the measured 60 s mean MAP 5 min after the forecast origin (column "target").
COL={'twin':'f_twin','nc':'f_nochange','noslope':'f_noslope'}
print("\nBP-drop calls (below 65 mmHg), per forecast pair")
for k,name in (('twin','twin as specified'),('nc','no change'),('noslope','slope term off')):
    tp=fp=fn=tn=0
    for r in rows:
        pred=float(r[COL[k]])<65; real=float(r['target'])<65
        tp+=pred and real; fp+=pred and not real; fn+=(not pred) and real; tn+=(not pred) and not real
    print(f"{name:18s} real drops={tp+fn} caught={tp} missed={fn} | no drop={fp+tn} false calls={fp} "
          f"| caught {tp/(tp+fn):.0%}, false-call rate {fp/(fp+tn):.0%}, share of calls that were real {tp/max(1,tp+fp):.0%}")

# New drops only: pairs where BP now (the no-change forecast) is 65 mmHg or more, so a drop is still to come.
print("\nNew BP drops only (BP now >= 65 mmHg), per forecast pair")
NEW=[r for r in rows if float(r['f_nochange'])>=65]
for k,name in (('twin','twin as specified'),('noslope','slope term off')):
    tp=fp=fn=tn=0
    for r in NEW:
        pred=float(r[COL[k]])<65; real=float(r['target'])<65
        tp+=pred and real; fp+=pred and not real; fn+=(not pred) and real; tn+=(not pred) and not real
    print(f"{name:18s} pairs={len(NEW)} real drops={tp+fn} caught={tp} missed={fn} | no drop={fp+tn} false calls={fp} "
          f"| caught {tp/max(1,tp+fn):.0%}, false-call rate {fp/max(1,fp+tn):.0%}")
