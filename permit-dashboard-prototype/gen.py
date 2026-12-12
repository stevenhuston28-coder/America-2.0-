import csv, random, datetime as dt
random.seed(7)
types=[("ADU",1,"Pre-approved plan"),("Single-family",1,"By-right"),("Duplex",2,"By-right"),("Fourplex",4,"By-right"),("Multifamily",None,"Discretionary")]
areas=["North End","Riverside","Downtown","East Hill","South Side"]
reviewers=["Planner 1","Planner 2","Planner 3","Building official"]
asof=dt.date(2026,12,11)
rows=[]
for i in range(1,91):
    t,u,path=random.choices(types,weights=[22,25,18,12,13])[0]
    if u is None: u=random.choice([8,12,16,24,36,48])
    sub=dt.date(2026,1,5)+dt.timedelta(days=int(335*random.random()**0.6))
    # process gets faster over year (dashboard effect)
    m=sub.month
    comp=sub+dt.timedelta(days=random.randint(3,25) if m<6 else random.randint(2,14))
    base={"Pre-approved plan":(15,45),"By-right":(30,95),"Discretionary":(80,200)}[path]
    speed=1.0 if m<6 else 0.7
    dur=int(random.randint(*base)*speed)
    dec=comp+dt.timedelta(days=dur)
    r=dict(permit_id=f"P-26-{i:03d}",housing_type=t,units=u,area=random.choice(areas),review_path=path,
           submitted=sub.isoformat(),complete=comp.isoformat() if comp<=asof else "",decided="",
           outcome="",stage="",reviewer=random.choice(reviewers),next_step="")
    if comp>asof:
        r["stage"]="Completeness check"; r["next_step"]="Staff completeness review"
    elif dec<=asof:
        r["decided"]=dec.isoformat()
        r["outcome"]=random.choices(["Approved","Denied","Withdrawn"],weights=[88,5,7])[0]
        r["stage"]="Decided"; r["next_step"]="None"
    else:
        st=random.choice(["Zoning review","Building review","Comment window","Waiting on applicant"] + (["Hearing scheduled"] if path=="Discretionary" else []))
        r["stage"]=st
        r["next_step"]={"Zoning review":"Zoning comments to applicant","Building review":"Plan check sign-off","Comment window":"21-day comment window closes","Waiting on applicant":"Applicant to submit revisions","Hearing scheduled":"Planning commission hearing"}[st]
    rows.append(r)
rows.sort(key=lambda r:r["submitted"])
with open("sample_permits.csv","w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(rows), sum(1 for r in rows if r["decided"]), sum(1 for r in rows if not r["decided"]))
