"""Reconstruct the isolated model loss, RTPS repair, application deadlines and link cost."""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

TARGET = 2200
PERIOD = 5_000_000
LIMIT = 2_000_000


def decode(frame):
    # Entry captures precede VLAN/R-tag encapsulation by the switches.
    if frame[12:14] != b'\x08\x00' or frame[23:24] != b'\x11':
        return None, []
    u = 14 + (frame[14] & 15)*4
    port = int.from_bytes(frame[u+2:u+4], 'big')
    d = frame[u+8:u+int.from_bytes(frame[u+4:u+6], 'big')]
    if d[:4] != b'RTPS': return port, []
    prefix, dst = d[8:20].hex(), None
    items = []
    p = 20
    while p+4 <= len(d):
        typ, flags = d[p:p+2]
        order = 'little' if flags&1 else 'big'
        num = lambda s: int.from_bytes(s,order)
        length = num(d[p+2:p+4])
        end = p+4+length if length else len(d)
        assert end<=len(d)
        x = d[p+4:end]
        if typ==0x0e: dst=x[:12].hex()
        if typ==0x07 and port==7501:
            items.append(dict(kind="heartbeat"))
        if typ==0x15 and flags&4 and port==7501:
            i=4+num(x[2:4])
            if flags&2:
                while i+4<=len(x):
                    pid,n=num(x[i:i+2]),num(x[i+2:i+4])
                    i+=4
                    if pid==1: break
                    i+=n
            assert i+16<=len(x) and x[i:i+2] in (b'\x00\x00',b'\x00\x01')
            endian='little' if x[i+1] else 'big'
            stamp=int.from_bytes(x[i+4:i+12],endian)
            seq=int.from_bytes(x[i+12:i+16],endian)
            sn=num(x[12:16])*2**32+num(x[16:20])
            items.append(dict(kind="data",seq=seq,stamp=stamp,sn=sn,writer=x[8:12].hex(),prefix=prefix))
        if typ==0x06:
            base=num(x[8:12])*2**32+num(x[12:16])
            n=num(x[16:20])
            assert n<=256 and len(x)>=24+4*((n+31)//32)
            requested=[]
            for j in range(n):
                k=20+4*(j//32)
                if num(x[k:k+4]) & (1<<(31-j%32)): requested.append(base+j)
            items.append(dict(kind="ack",writer=x[4:8].hex(),dst=dst,requested=requested))
        p=end
    return port,items


def scan_wire(path):
    with path.open() as stream:
        for line in stream:
            row=line.rstrip().split('\t')
            wall,tree=int(row[0]),int(row[-2])
            port,items=decode(bytes.fromhex(row[-1]))
            yield wall,tree,port,items


def read_rows(path,sep=','):
    with path.open() as stream:
        yield from csv.DictReader(stream,delimiter=sep)


def analyze(run):
    cfg=json.loads((run/'inputs.json').read_text())
    assert json.loads((run/'receipt.json').read_text())['valid']
    cell=cfg['CONFIG']
    dual=cell.startswith('Two')
    loss=cell.endswith('Loss')
    publog=(run/'pub.log').read_text()
    assert 'heartbeat_period set to 5 ms' in publog
    start,stop=map(int,re.search(r'MEASURE-WINDOW\] start_ns=(\d+) stop_ns=(\d+)',publog).groups())
    assert stop-start==20_000_000_000
    origin=json.loads((run/'origin.json').read_text())
    base=origin['base_ns']
    tick=10**(-9-origin['scale_exp'])
    pub={int(r['seq']):r for r in read_rows(run/'publisher_send.csv') if r['topic']=='ControlCmd'}
    sub=defaultdict(list)
    for r in read_rows(run/'latency_log.csv'):
        if r['topic']=='ControlCmd':
            k=int(r['seq'])
            assert (int(r['recv_ns'])-int(pub[k]['send_ns']))//1000==int(r['latency_us'])
            sub[k].append(int(r['recv_ns']))
    fresh=set()
    highest=-1
    for stamp,k in sorted((min(stamps),k) for k,stamps in sub.items()):
        if k>highest:
            fresh.add(k)
            highest=k
    data=defaultdict(list)
    ports={}
    heartbeat_trees=set()
    for wall,tree,port,items in scan_wire(run/'entry_wire.tsv'):
        ports[tree]=port
        for x in items:
            if x['kind']=='heartbeat':
                heartbeat_trees.add(tree)
            if x['kind']=='data':
                assert x['stamp']==int(pub[x['seq']]['send_ns'])
                data[x['seq']].append((wall,tree,x))
    entries=data[TARGET]
    ref=entries[0][2]
    data_trees={tree for attempts in data.values() for _,tree,_ in attempts}
    assert all(x['sn']==ref['sn'] and x['prefix']==ref['prefix'] and x['writer']==ref['writer'] for _,_,x in entries)
    target_acks=[]
    for wall,tree,port,items in scan_wire(run/'reverse.tsv'):
        for x in items:
            if x['kind']=='ack' and x['writer']==ref['writer'] and x['dst']==ref['prefix'] and ref['sn'] in x['requested']:
                target_acks.append(wall)
    branches=defaultdict(Counter)
    losses=[]
    traces=defaultdict(list)
    for r in read_rows(run/'paths.tsv','\t'):
        arm,t,tree,bits,discarded=map(int,(r['branch'],r['time'],r['tree'],r['bits'],r['discarded']))
        assert arm in (1,2) and bits>0
        traces[tree].append((arm,discarded))
        if discarded: losses.append((arm,tree))
        if (start-base)*tick<=t<(stop-base)*tick:
            branches[arm]['bits']+=bits
            branches[arm]['frames']+=1
            if ports.get(tree)==7501:
                branches[arm]['control_bits']+=bits
                branches[arm]['control_frames']+=1
                if tree in data_trees:
                    branches[arm]['data_bits']+=bits
                    branches[arm]['data_frames']+=1
                elif tree in heartbeat_trees:
                    branches[arm]['heartbeat_bits']+=bits
                    branches[arm]['heartbeat_frames']+=1
    orig_tree=entries[0][1]
    assert sorted(traces[orig_tree])==([(1,int(loss)),(2,0)] if dual else [(1,int(loss))]), (traces[orig_tree],orig_tree)
    assert losses==([(1,orig_tree)] if loss else [])
    assert (branches[2]['control_bits']>0)==dual
    served={}
    for line in (run/'services.tsv').read_text().splitlines():
        tree,raw,tc,gate=map(int,line.split())
        if tc==4:
            assert tree not in served
            served[tree]=(base+raw/tick,gate)
    measured=sorted(k for k,r in pub.items() if start<=int(r['planned_ns'])<stop)
    assert len(measured)==4000 and all(pub[k]['accepted']=='1' for k in measured)
    assert all(int(pub[k+1]['planned_ns'])-int(pub[k]['planned_ns'])==PERIOD for k in measured[:-1])
    assert cfg['DDSTOPICS']=='ControlCmd' and cfg['DDSHB']=='5'
    assert TARGET in measured and TARGET-20>=min(measured) and TARGET+200<=max(measured)
    def detail(k):
        ready=int(pub[k]['ready_ns'])
        received=min(sub[k]) if sub[k] else None
        paths=[traces[tree] for wall,tree,item in data[k]]
        exits=[(served[tree][0]-ready)/1e6 for _,tree,_ in data[k] if tree in served]
        return dict(seq=k,ready_ns=ready,recv_ns=received,
                    ready_sub_ms=(received-ready)/1e6 if received else None,
                    timely=k in fresh and 0<=received-ready<=LIMIT,
                    rx_count=len(sub[k]),ingress_ms=[(w-ready)/1e6 for w,tree,_ in data[k]],
                    copies=paths,model_exit_ms=exits)
    window=[detail(k) for k in range(TARGET-20,TARGET+201)]
    first=next((x['seq'] for x in window if x['seq']>=TARGET and x['timely']),None)
    ready=int(pub[TARGET]['ready_ns'])
    rate={str(a):dict(branches[a],mbps=branches[a]['bits']/20e6,
                      control_mbps=branches[a]['control_bits']/20e6) for a in (1,2)}
    missing_exit=[k for k in range(TARGET,TARGET+11) if not any(tree in served for w,tree,item in data[k])]
    return dict(cell=cell,target=TARGET,writer_sn=ref['sn'],discard_count=len(losses),
                targeted_ack_ms=[(w-ready)/1e6 for w in target_acks],
                target_attempts=detail(TARGET),first_timely=first,missed_cycles=first-TARGET if first is not None else None,
                pre20_late=sum(not x['timely'] for x in window[:20]),
                late_next200=[x['seq'] for x in window if x['seq']>TARGET and not x['timely']],
                missing_exit_first11=missing_exit,branch_rate=rate,window=window)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    result={}
    for file in sorted(args.root.glob('*/receipt.json')):
        if not json.loads(file.read_text())['valid']: continue
        r=analyze(file.parent)
        if r['cell'] in result: raise ValueError("Multiple valid runs in one cell")
        result[r['cell']]=r
    assert set(result)=={'OnePath','OneLoss','TwoPaths','TwoLoss'}
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
