"""Join DDS receipts, the two modeled cables and actual writer heartbeat times."""
import argparse
import bisect
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'single_frame_pilot'))
from analyze import decode, read_rows

PERIOD=5_000_000
DEADLINE=2_000_000
SLOTS=range(1350,4501,450)


def heartbeats(frame):
    """Writer GUID and sequence range, independent of whether DATA is piggybacked."""
    u=14+4*(frame[14]&15)
    d=frame[u+8:u+int.from_bytes(frame[u+4:u+6],'big')]
    if d[:4]!=b'RTPS': return []
    p=20
    result=[]
    while p+4<=len(d):
        order='little' if d[p+1]&1 else 'big'
        length=int.from_bytes(d[p+2:p+4],order)
        end=p+4+length if length else len(d)
        assert end<=len(d)
        if d[p]==7:
            x=d[p+4:end]
            assert len(x)>=28
            last=int.from_bytes(x[16:20],order)*2**32+int.from_bytes(x[20:24],order)
            result.append((d[8:20].hex(),x[4:8].hex(),last))
        p=end
    return result


def wire(path):
    with path.open() as fp:
        for line in fp:
            row=line.rstrip().split('\t')
            frame=bytes.fromhex(row[-1])
            port,items=decode(frame)
            yield int(row[0]),int(row[-2]),port,items,frame


def analyze(run):
    plan=json.loads((run/'plan.json').read_text())
    arm=plan['arm']
    dual=arm.startswith('Two')
    assert json.loads((run/'receipt.json').read_text())['valid']
    conf=json.loads((run/'inputs.json').read_text())
    assert conf['DDSTOPICS']=='ControlCmd' and conf['DDSHB']=='5' and conf['CONFIG']==arm
    log=(run/'pub.log').read_text()
    assert 'heartbeat_period set to 5 ms' in log
    start,stop=map(int,re.search(r'MEASURE-WINDOW\] start_ns=(\d+) stop_ns=(\d+)',log).groups())
    origin=json.loads((run/'origin.json').read_text())
    base,ticks=origin['base_ns'],10**(-9-origin['scale_exp'])
    assert stop-start==20_000_000_000
    pub={int(r['seq']):r for r in read_rows(run/'publisher_send.csv') if r['topic']=='ControlCmd'}
    sub=defaultdict(list)
    for r in read_rows(run/'latency_log.csv'):
        if r['topic']=='ControlCmd':
            k=int(r['seq'])
            rx=int(r['recv_ns'])
            assert (rx-int(pub[k]['send_ns']))//1000==int(r['latency_us'])
            sub[k].append(rx)
    measured=sorted(k for k,r in pub.items() if start<=int(r['planned_ns'])<stop)
    assert len(measured)==4000 and all(pub[k]['accepted']=='1' for k in measured)
    ready={k:int(r['ready_ns']) for k,r in pub.items()}
    fresh=set()
    highest=-1
    for t,k in sorted((min(ts),k) for k,ts in sub.items()):
        if k>highest:
            fresh.add(k)
            highest=k
    timely={k for k in fresh if 0<=min(sub[k])-ready[k]<=DEADLINE}
    data=defaultdict(list)
    kind={}
    advertised={}
    for wall,tree,port,items,frame in wire(run/'entry_wire.tsv'):
        if port!=7501: continue
        ads=heartbeats(frame)
        if ads: advertised[tree]=ads
        payload=[x for x in items if x['kind']=='data']
        kind[tree]='data' if payload else 'heartbeat' if ads else 'other'
        for x in payload:
            assert x['stamp']==int(pub[x['seq']]['send_ns'])
            data[x['seq']].append((tree,x,wall))
    gids={(x['prefix'],x['writer']) for k in SLOTS for _,x,_ in data[k]}
    assert len(gids)==1
    guid=gids.pop()
    requested=defaultdict(list)
    for wall,tree,port,items,frame in wire(run/'reverse.tsv'):
        for x in items:
            if x['kind']=='ack' and (x['dst'],x['writer'])==guid:
                for sn in x['requested']: requested[sn].append(wall)
    primary={}
    copies=defaultdict(list)
    losses=set()
    sends=defaultdict(Counter)
    clocks=[]
    for r in read_rows(run/'paths.tsv','\t'):
        branch,t,tree,bits,drop=map(int,(r['branch'],r['time'],r['tree'],r['bits'],r['discarded']))
        assert bits>0 and branch in (1,2)
        copies[tree].append(branch)
        if drop:
            assert branch==1 and tree not in losses
            losses.add(tree)
        if branch==1:
            primary[tree]=t
            if kind.get(tree)=='heartbeat' and any(h[:2]==guid for h in advertised[tree]):
                clocks.append(t)
        if (start-base)*ticks<=t<(stop-base)*ticks:
            sends[branch]['bits']+=bits
            if tree in kind: sends[branch][kind[tree]+'_bits']+=bits
    clocks.sort()
    served={}
    with (run/'services.tsv').open() as fp:
        for line in fp:
            tree,t,tc,gate=map(int,line.split())
            if tc==4:
                assert tree not in served
                served[tree]=t
    results=[]
    expected_losses=set()
    for j,k in enumerate(SLOTS):
        real=arm.endswith('Loss') and (k-plan['first_fault'])%900==0
        delay=1000*plan['delays_us'][j//2]
        for n in range(k-40,k+41):
            r=pub[n]
            assert int(r['requested_ready_ns'])-int(r['planned_ns'])==(delay if n<k else 0)
            if n>k-40: assert int(r['planned_ns'])-int(pub[n-1]['planned_ns'])==PERIOD
        target=data[k]
        tree,original,_=target[0]
        sn=original['sn']
        assert all(x['sn']==sn and (x['prefix'],x['writer'])==guid for _,x,_ in target)
        assert sorted(copies[tree])==([1,2] if dual else [1])
        if real: expected_losses.add(tree)
        assert (tree in losses)==real
        t=primary[tree]
        h=bisect.bisect_left(clocks,t)
        assert 0<h<len(clocks)
        age=(t-clocks[h-1])/ticks
        until=(clocks[h]-t)/ticks
        bound=min(4,int(age//1_250_000))
        episodes=[]
        for n in range(k-20,k+41):
            rx=min(sub[n]) if sub[n] else None
            departures=[served[v] for v,_,_ in data[n] if v in served]
            episodes.append(dict(seq=n,ready_ns=ready[n],rx_ns=rx,ontime=n in timely,
                                 model_departures=departures,attempts=len(data[n]),rx_count=len(sub[n])))
        after=episodes[20:]
        first=next((w['seq'] for w in after if w['ontime']),None)
        missed=first-k if first is not None else None
        target_rx=after[0]['rx_ns']
        target_departures=after[0]['model_departures']
        held=[]
        if real and not dual and len(target)>1 and target_rx and target_departures:
            for w in after[1:]:
                if (w['attempts']==1 and w['rx_ns'] is not None and w['rx_ns']>=target_rx and
                    len(w['model_departures'])==1 and w['model_departures'][0]<min(target_departures)):
                    held.append(w['seq']-k)
        forced=None
        if target_rx:
            forced=sum(w['ready_ns']+DEADLINE<target_rx for w in after)
            assert all(not w['ontime'] for w in after if w['ready_ns']+DEADLINE<target_rx and w['rx_ns']>=target_rx)
        results.append(dict(seq=k,fault=real,nominal_shift_us=delay/1000,
                            age_ms=age/1e6,next_standalone_ms=until/1e6,heartbeat_gap_ms=(age+until)/1e6,
                            phase_bin=bound,piggyback=any(hb[:2]==guid for hb in advertised.get(tree,[])),
                            missed=missed,late_followers=[w['seq']-k for w in after[1:] if not w['ontime']],
                            held_followers=held,deadline_before_target_delivery=forced,
                            target_latency_ms=(target_rx-ready[k])/1e6 if target_rx else None,
                            target_ack_ms=[(t-ready[k])/1e6 for t in requested[sn]],
                            target_attempts=len(target),pre20_late=sum(not w['ontime'] for w in episodes[:20]),
                            window=episodes))
    assert losses==expected_losses and bool(sends[2]['bits'])==dual
    return dict(seed=plan['seed'],arm=arm,receipt=run.name,events=results,
                run_periods=len(measured),run_ontime=sum(k in timely for k in measured),
                links={str(i):dict(sends[i]) for i in (1,2)})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    a.output.write_text(json.dumps(analyze(a.run),indent=1,allow_nan=False)+'\n')
