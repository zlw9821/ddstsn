"""Summarize paired faults without treating repeated messages as independent seeds."""
from collections import Counter, defaultdict
import argparse
import json
from pathlib import Path
from statistics import median


def spread(xs):
    return dict(n=len(xs),minimum=min(xs),median=median(xs),maximum=max(xs)) if xs else None


def arm_table(events):
    return dict(n=len(events), missed=dict(sorted(Counter(x['missed'] for x in events).items())),
                initial_timely=sum(x['missed']==0 for x in events),
                held_next=dict(sorted(Counter(len(x['held_followers']) for x in events).items())),
                later_missed_in_streak=dict(sorted(Counter(max(0,x['missed']-1) for x in events).items())),
                all_targeted_ack=sum(bool(x['target_ack_ms']) for x in events),
                any_retransmit=sum(x['target_attempts']>1 for x in events),
                piggyback=sum(x['piggyback'] for x in events),target_latency_ms=spread([x['target_latency_ms'] for x in events]),
                target_received_once=sum(x['window'][20]['rx_count']==1 for x in events),
                later_arrived_before_target=sum(any(w['rx_ns'] is not None and w['rx_ns']<x['window'][20]['rx_ns']
                                                    for w in x['window'][21:]) for x in events if x['window'][20]['rx_ns'] is not None),
                lower_bound_agrees=sum(x['deadline_before_target_delivery']==x['missed'] for x in events),
                extra_late_next40=sum(sum(i>=x['missed'] for i in x['late_followers']) for x in events),
                ordered_witnesses=sum(map(lambda x:len(x['held_followers']),events)))


def combine(runs):
    by_seed=defaultdict(dict)
    for r in runs:
        seed=r['seed']
        assert r['arm'] not in by_seed[seed]
        by_seed[seed][r['arm']]=r
    all_seeds=sorted(by_seed)
    assert all(set(c)=={'OneLoss','TwoLoss'} for c in by_seed.values())
    out={'seeds':all_seeds,'arms':{},'paired':[]}
    phase_cover=True
    for arm in ('OneLoss','TwoLoss'):
        members=[by_seed[s][arm] for s in all_seeds]
        faults=[e for r in members for e in r['events'] if e['fault']]
        shams=[e for r in members for e in r['events'] if not e['fault']]
        groups=[]
        for i in range(5):
            group=[e for e in faults if e['phase_bin']==i]
            seeds=sorted(r['seed'] for r in members if any(e['fault'] and e['phase_bin']==i for e in r['events']))
            if i<4 and len(seeds)<2: phase_cover=False
            groups.append(dict(bin=i,seeds=seeds,**arm_table(group)))
        ratios=Counter(min(3,int(e['age_ms']/e['heartbeat_gap_ms']*4)) for e in faults)
        out['arms'][arm]=dict(faults=arm_table(faults),shams=arm_table(shams),phase=groups,
             actual_interval_fraction_quartiles=[ratios[i] for i in range(4)],
             standalone_gap_ms=spread([e['heartbeat_gap_ms'] for e in faults]),
             backup_mbps=spread([r['links']['2'].get('bits',0)/20e6 for r in members]),
             backup_data_mbps=spread([r['links']['2'].get('data_bits',0)/20e6 for r in members]),
             backup_heartbeat_mbps=spread([r['links']['2'].get('heartbeat_bits',0)/20e6 for r in members]))
    out['coverage_pass']=phase_cover
    for seed,pair in sorted(by_seed.items()):
        a,b=pair['OneLoss'],pair['TwoLoss']
        saved=not_saved=reverse=0
        for x,y in zip(a['events'],b['events']):
            assert (x['fault'],x['seq'],x['nominal_shift_us'])==(y['fault'],y['seq'],y['nominal_shift_us'])
            if not x['fault']: continue
            u,v=x['window'][20:],y['window'][20:]
            # Compare the exact same sample IDs throughout either initial outage.
            for w,z in zip(u[:max(x['missed'],y['missed'])],v):
                assert w['seq']==z['seq']
                if not w['ontime']:
                    if z['ontime']: saved+=1
                    else: not_saved+=1
                elif not z['ontime']: reverse+=1
        rate_delta=(sum(c.get('bits',0) for c in b['links'].values())-sum(c.get('bits',0) for c in a['links'].values()))/20e6
        out['paired'].append(dict(seed=seed,saved=saved,missed_both=not_saved,reverse=reverse,aggregate_forward_delta_mbps=rate_delta))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('directory',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    runs=[json.loads(path.read_text()) for path in sorted(a.directory.glob('*/events.json'))]
    result=combine([r for r in runs if r['seed']>=2513801])
    a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
