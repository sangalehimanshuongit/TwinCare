# Added analysis, 26 Nov 2026, after the protocol. Descriptive.
# How much of the miss after a step comes from the settled lead (37 % of the step not yet arrived at 5 min)?
import csv, random, collections
rows=list(csv.DictReader(open('study1_pairs.csv')))
print('origins', collections.Counter(r['origin'] for r in rows))
for o in sorted(set(r['origin'] for r in rows), key=float):
    sub=[r for r in rows if r['origin']==o]
    by=collections.defaultdict(list)
    for r in sub:
        mbar=float(r['mbar']); kp=float(r['Kp']); tgt=float(r['target'])
        a_full=abs(mbar+kp-tgt); a_63=abs(mbar+0.63*kp-tgt); a_nc=abs(mbar-tgt)
        by[r['caseid']].append((a_full,a_63,a_nc,abs(0.37*kp),a_63-a_full))
    cases=sorted(by); allv=[v for c in cases for v in by[c]]
    m=lambda vs,i: sum(v[i] for v in vs)/len(vs)
    rng=random.Random(20261126); bs=[]
    for b in range(2000):
        s=[]
        for _ in cases: s+=by[rng.choice(cases)]
        bs.append(m(s,4))
    bs.sort()
    print('origin',o,'n',len(sub),'cases',len(cases),'MAE full',round(m(allv,0),2),'MAE 63%',round(m(allv,1),2),'MAE nc',round(m(allv,2),2),'mean lead',round(m(allv,3),2),'diff 63-full',round(m(allv,4),2),(round(bs[49],2),round(bs[1949],2)))
