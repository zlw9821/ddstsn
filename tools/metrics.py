import csv, sys
def metrics(path, topic='ControlCmd', deadline_us=2000.0):
    r=[]
    for x in csv.DictReader(open(path)):
        if x.get('topic')!=topic: continue
        v=x.get('latency_us')
        if v is None or v=='' : continue
        try: r.append(float(v))
        except ValueError: continue
    r.sort(); n=len(r)
    if not n: return None
    p=lambda q: r[min(n-1,int(q*n))]
    met=sum(1 for x in r if x<=deadline_us)/n*100
    return dict(n=n,p50=p(.5),p99=p(.99),p999=p(.999),mx=r[-1],meet=met)
if __name__=='__main__':
    path=sys.argv[1]; topic=sys.argv[2] if len(sys.argv)>2 else 'ControlCmd'
    m=metrics(path,topic)
    print('NO DATA' if not m else f"{topic} n={m['n']} p50={m['p50']:.0f} p99={m['p99']:.0f} p999={m['p999']:.0f} max={m['mx']:.0f} meet2ms={m['meet']:.2f}%")
