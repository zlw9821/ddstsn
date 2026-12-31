"""Paired, phase-balanced confirmation with a fixed isolated model fixture."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
PILOT=HERE.parent/'single_frame_pilot'
spec=importlib.util.spec_from_file_location('isolated_pilot',PILOT/'run_pilot.py')
pilot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
runtime=pilot.runtime
STUDY=Path.home()/'rtdots_single_frame_confirmation_20261126'
PREVIOUS=Path.home()/'rtdots_single_frame_pilot_20261126'
RANGE=range(2513801,2513813)
SLOTS=list(range(1350,4501,450))


def schedule(seed):
    group=seed-2513801
    delays=[3500,2280,1080,0]
    random.Random(seed).shuffle(delays)
    first_fault=1350 if group%2==0 else 1800
    first_single=group%4 in (0,3)
    return dict(seed=seed,delays_us=delays,first_fault=first_fault,
                arms=['OneLoss','TwoLoss'] if first_single else ['TwoLoss','OneLoss'])


def replace_once(text,old,new):
    if text.count(old)!=1: raise ValueError(old)
    return text.replace(old,new)


def prepare():
    # Keep pilot source and previous binaries intact. Rebuild only the test publisher.
    src=STUDY/'source'
    shutil.copytree(pilot.previous.STUDY/'source',src,dirs_exist_ok=True)
    pub=src/'src/dds_pub.cpp'
    s=pub.read_text()
    key='    while (g_running.load(std::memory_order_relaxed)) {\n        if (locked && !control)'
    s=replace_once(s,key,'''    int delays_us[4] = {};
    const char *phase_plan=std::getenv("TEST_PHASE_PLAN_US");
    if (control && (!phase_plan || std::sscanf(phase_plan,"%d,%d,%d,%d",
            &delays_us[0],&delays_us[1],&delays_us[2],&delays_us[3])!=4))
        std::abort();
'''+key)
    key='            std::this_thread::sleep_until(Clock::time_point(std::chrono::nanoseconds(requested_ready_ns)));'
    s=replace_once(s,key,'''            // Only the interval preceding the test sample changes.
            for (unsigned i=0; i<8; ++i) {
                const unsigned slot=1350+450*i;
                if (seq<slot && seq+40>=slot)
                    requested_ready_ns+=1000LL*delays_us[i/2];
            }
'''+key)
    pub.write_text(s)
    subprocess.run(['cmake','-S',src,'-B',STUDY/'build'],check=True)
    subprocess.run(['cmake','--build',STUDY/'build','--target','dds_pub','-j2'],check=True)
    endpoint=STUDY/'endpoint'
    endpoint.mkdir(exist_ok=True)
    for name in ['dds_pub','dds_sub','pub.xml','sub.xml','setup.sh']:
        target=STUDY/'build/dds_pub' if name=='dds_pub' else (PREVIOUS/'endpoint'/name).resolve(strict=True)
        if not (endpoint/name).exists(): (endpoint/name).symlink_to(target)
    shutil.copytree(PREVIOUS/'fixture_ned',STUDY/'fixture_ned',dirs_exist_ok=True)
    script=STUDY/'run_plain.sh'
    script.write_text((PREVIOUS/'run_plain.sh').read_text().replace(str(PREVIOUS),str(STUDY)))
    s=(PILOT/'Fixture.cc').read_text()
    s=replace_once(s,'constexpr unsigned targetSequence = 2200;','unsigned targetSequence = FIRST_TEST_SEQUENCE;')
    s=replace_once(s,'source==forward && originalTree<0','source==forward && targetSequence<=4500')
    s=replace_once(s,'if (isFixture(p->peekDataAsBytes()->getBytes())) originalTree=p->getTreeId();',
                   '''if (isFixture(p->peekDataAsBytes()->getBytes())) {
                originalTree=p->getTreeId();
                faultUsed=false;
                targetSequence+=900;
            }''')
    fixture=STUDY/'Fixture.cc'
    fixture.write_text(s)
    for first in (1350,1800):
        subprocess.run(['clang++','-std=c++17','-O3','-DNDEBUG','-shared','-fPIC',f'-DFIRST_TEST_SEQUENCE={first}',
                        '-I'+str(PILOT),'-I'+str(pilot.previous.INET/'src'),
                        '-I'+str(runtime.ROOT.parent/'omnetpp/include'),fixture,'-o',STUDY/f'libFixture{first}.so'],check=True)
    files=[pub,script,fixture,endpoint/'dds_pub',endpoint/'dds_sub',STUDY/'libFixture1350.so',STUDY/'libFixture1800.so']
    (STUDY/'identities.json').write_text(json.dumps({str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},indent=2))


def measure(plan,arm,qualification=False,base_env=None):
    label=f"{plan['seed']}_{arm}"
    previous=sorted(STUDY.glob(label+'_try*'))
    for run in previous:
        if (run/'receipt.json').exists() and json.loads((run/'receipt.json').read_text())['valid']:
            return run
    for attempt in range(len(previous),len(previous)+2):
        run=STUDY/(label+f'_try{attempt+1}')
        run.mkdir()
        args=['-l',str(STUDY/f"Fixture{plan['first_fault']}"),f'--*.observer.outputDirectory="{run}"',f"--seed-set={plan['seed']}"]
        env=dict(base_env) if base_env is not None else json.loads((PREVIOUS/'OnePath/inputs.json').read_text())
        env.update(CONFIG=arm,LABEL=run.name,EXTRAARGS=shlex.join(args),RESULTDIR=str(run/'results'))
        env['DDSPUBENV']+=' TEST_PHASE_PLAN_US='+','.join(map(str,plan['delays_us']))
        pilot.previous.save(run/'inputs.json',env)
        pilot.previous.save(run/'plan.json',{**plan,'arm':arm,'qualification':qualification})
        state=runtime.snapshot()
        assert state['/sys/devices/system/cpu/intel_pstate/max_perf_pct']=='100' and state['/sys/devices/system/cpu/intel_pstate/no_turbo']=='0'
        print('Cooling',run.name,flush=True)
        time.sleep(60*(attempt+1))
        before=runtime.counters()
        try:
            with (run/'runner.log').open('x') as out:
                rc=subprocess.run(['bash',STUDY/'run_plain.sh'],env={**os.environ,**env},stdout=out,stderr=subprocess.STDOUT).returncode
            after=runtime.counters()
        finally:
            for k,v in state.items():
                if Path(k).read_text().strip()!=v:
                    subprocess.run(['sudo','-n','tee',k],input=v+'\n',text=True,stdout=subprocess.DEVNULL,check=True)
        exits={p:re.findall('^'+p.upper()+r'_EXIT=(-?\d+)$',(run/(p+'.log')).read_text(),re.M) if (run/(p+'.log')).exists() else [] for p in ['sim','pub','sub']}
        heat={k:after[k]-v for k,v in before.items() if after[k]!=v}
        progress=bool(re.search(r'FIDELITY_GATE .* -> PASS',(run/'runner.log').read_text()))
        valid=rc==0 and progress and all(x==['0'] for x in exits.values()) and not heat and len(before)==len(after)==24
        if valid:
            pilot.previous.check_rates(run,1000)
            assert (run/'loaded_library_sha256.txt').read_text().split()[0]==(PREVIOUS/'OnePath/loaded_library_sha256.txt').read_text().split()[0]
        pilot.previous.save(run/'receipt.json',dict(valid=valid,rc=rc,progress=progress,exits=exits,heat=heat,before=before,after=after))
        if valid:
            print('Completed',run.name,flush=True)
            return run
        if not heat: raise RuntimeError(run)
    raise RuntimeError(label)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('step',choices=['qualify','main','reserve'])
    step=parser.parse_args().step
    STUDY.mkdir(exist_ok=True)
    with (Path.home()/'.rtdots_experiment.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        runtime.common.idle()
        protocol=STUDY/'protocol.md'
        if protocol.exists(): assert protocol.read_bytes()==(HERE/'PROTOCOL.md').read_bytes()
        else: shutil.copy2(HERE/'PROTOCOL.md',protocol)
        if step=='qualify':
            plan=schedule(2513799)
            pilot.previous.save(STUDY/'schedule.json',[schedule(s) for s in RANGE])
            prepare()
            measure(plan,'OnePath',True)
        else:
            plans=json.loads((STUDY/'schedule.json').read_text())
            for plan in (plans[:8] if step=='main' else plans[8:]):
                for arm in plan['arms']: measure(plan,arm)
