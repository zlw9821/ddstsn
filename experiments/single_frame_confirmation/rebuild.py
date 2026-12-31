"""Rebuild the result table from the archived observations, one run at a time."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import tarfile
import tempfile

from recalculate import analyze
from summarize import combine


def paper_delivery(runs):
    """Reconstruct Table 3 and match later samples across paths by seed and sequence."""
    example_seed, target = 2513801, 2250
    table = {seq: {} for seq in range(target, target + 4)}
    faults = {}
    for run in runs:
        for event in run['events']:
            if not event['fault']:
                continue
            seed, seq, arm = run['seed'], event['seq'], run['arm']
            samples = {row['seq']: row for row in event['window']}
            faults[seed, seq, arm] = event, samples
            if (seed, seq) == (example_seed, target):
                for sample_seq, cells in table.items():
                    row = samples[sample_seq]
                    cells[arm] = row['rx_ns'] - row['ready_ns']

    held_late = held_on_time = saved_targets = saved_followers = 0
    for (seed, seq, arm), (single, samples) in faults.items():
        if arm != 'OneLoss':
            continue
        _, dual_samples = faults[seed, seq, 'TwoLoss']
        for offset in single['held_followers']:
            if samples[seq + offset]['ontime']:
                held_on_time += 1
            else:
                held_late += 1
        for offset in range(single['missed']):
            assert not samples[seq + offset]['ontime']
            if dual_samples[seq + offset]['ontime']:
                if offset == 0:
                    saved_targets += 1
                else:
                    saved_followers += 1

    assert all(set(cells) == {'OneLoss', 'TwoLoss'} for cells in table.values())
    return {
        'seed': example_seed,
        'fault_target': target,
        'table3_ready_to_first_take_ns': table,
        'single_path_held_followers': {
            'missed_own_deadline': held_late,
            'met_own_deadline': held_on_time,
        },
        'same_sequences_on_time_with_frer_in_initial_outage': {
            'fault_targets': saved_targets,
            'followers': saved_followers,
        },
    }


def rebuild(root,out):
    files=sorted((root/'observations').glob('*.tar.xz'))
    expected=json.loads((root/'run_checksums.json').read_text())
    assert {f.name for f in files}==set(expected)
    runs=[]
    table=[]
    for file in files:
        info=expected[file.name]
        assert hashlib.sha256(file.read_bytes()).hexdigest()==info['archive']
        with tempfile.TemporaryDirectory() as tmp:
            with tarfile.open(file) as archive:
                for m in archive.getmembers():
                    assert (m.isfile() or m.isdir()) and '..' not in Path(m.name).parts and not Path(m.name).is_absolute()
                archive.extractall(tmp,filter='data')
            name=file.name.removesuffix('.tar.xz')
            result=analyze(Path(tmp)/name)
        full=json.dumps(result,indent=1,allow_nan=False)+'\n'
        assert hashlib.sha256(full.encode()).hexdigest()==info['remote_full_result']
        if result['seed']<2513801: continue
        runs.append(result)
        for e in result['events']:
            table.append(dict(seed=result['seed'],arm=result['arm'],seq=e['seq'],fault=int(e['fault']),
                last_heartbeat_ms=e['age_ms'],next_heartbeat_ms=e['next_standalone_ms'],phase_bin=e['phase_bin'],
                carried_heartbeat=int(e['piggyback']),missed=e['missed'],target_latency_ms=e['target_latency_ms'],
                later_missed_in_streak=max(0,e['missed']-1),later_missed_next_40=' '.join(map(str,e['late_followers'])),
                held_after_network_exit=' '.join(map(str,e['held_followers'])),bound=e['deadline_before_target_delivery'],
                data_attempts=e['target_attempts'],acknack_ms=' '.join(map(str,e['target_ack_ms']))))
    summary=combine(runs)
    assert len(runs)==2*len(summary['seeds']) and len(summary['seeds']) in (8,12)
    out.mkdir(exist_ok=True,parents=True)
    (out/'results.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    (out/'paper_delivery.json').write_text(json.dumps(paper_delivery(runs), indent=2) + '\n')
    with (out/'episodes.csv').open('w',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=table[0].keys())
        writer.writeheader()
        writer.writerows(table)
    print('Verified',len(files),'archives including qualification;',len(table),'formal positions.')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('evidence',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    rebuild(args.evidence,args.output)
