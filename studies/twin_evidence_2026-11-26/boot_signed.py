import csv, random, collections
rows=[r for r in csv.DictReader(open('study1_pairs.csv')) if r['sign']=='1']
by=collections.defaultdict(list)
for r in rows: by[r['caseid']].append(r)
cases=sorted(by)
print('pairs',len(rows),'cases',len(cases))
rng=random.Random(20261126)
cols=['se_nc','se_noslope','se_twin']
def mean(rs,c): return sum(float(r[c]) for r in rs)/len(rs)
print({c:round(mean(rows,c),2) for c in cols})
out={c:[] for c in cols}
for b in range(2000):
    samp=[]
    for _ in cases: samp+=by[rng.choice(cases)]
    for c in cols: out[c].append(mean(samp,c))
for c in cols:
    v=sorted(out[c]); print(c, round(v[49],2), round(v[1949],2))
