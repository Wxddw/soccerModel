"""Replay only; serialize labels separately from pregame inputs.
Usage: python replay.py FREEZE INPUT LABELS (emits report to stdout).
"""
import json
import math
import sys
from datetime import datetime

W = ("胜", "平", "负")
J = ("让胜", "让平", "让负")
G = ("0", "1", "2", "3", "4", "5", "6", "7+")
H = tuple(a+b for a in W for b in W)

def sign(d):
    return W[0 if d>0 else 2 if d<0 else 1]

def score(t):
    return tuple(map(int,t.split(':')))

def result(t):
    h,a = score(t)
    return sign(h-a)

def rank(labels, probs):
    return sorted(labels, key=lambda k: (-probs[k], labels.index(k)))

def eval_swap(rows, domain, threshold, candidate):
    cases=[]
    for r in rows:
        old=r[domain+'_pick']
        p=r[domain+'_p']
        if candidate in old: continue
        gap=p[old[-1]]-p[candidate]
        if gap>threshold+1e-12: continue
        cases.append({'id':r['id'],'drop':old[-1],'add':candidate,'gap_pp':100*gap,
                      'rescue':r[domain+'_actual']==candidate,
                      'harm':r[domain+'_actual']==old[-1]})
    return {'swaps':cases,'rescued':sum(x['rescue'] for x in cases),
            'lost':sum(x['harm'] for x in cases),'coverage_mass_cost_pp':sum(x['gap_pp'] for x in cases)}

def htft(q,f):
    n=len(q)
    binp=[[math.comb(t,k)*f**k*(1-f)**(t-k) for k in range(t+1)] for t in range(n)]
    p=dict.fromkeys(H,0.)
    for h,row in enumerate(q):
        for a,m in enumerate(row):
            ft=sign(h-a)
            for hh,u in enumerate(binp[h]):
                for aa,v in enumerate(binp[a]):
                    p[sign(hh-aa)+ft]+=m*u*v
    return p

def validate_goals(l):
    def at(t):
        hh=aa=0
        for m,team,_ in l['goals']:
            in_first_half = m<=45 if isinstance(m,int) else m.startswith('45+')
            incl = t==90 or (in_first_half if t==45 else isinstance(m,int) and m<=t or in_first_half)
            if incl:
                hh+=team=='H'
                aa+=team=='A'
        return f'{hh}:{aa}'
    for field,t in [('ht',45),('at80',80),('ft',90)]:
        assert at(t) == l[field], (l['id'],field,at(t),l[field])

def parse_time(x):
    return datetime.fromisoformat(x)

def run(frozen, inputs, labels):
    assert labels['sales_date']==inputs['cutoff_hkt'][:10]=='2026-12-10'
    lookup=lambda a:{x['id']:x for x in a}
    source, observed=lookup(inputs['matches']),lookup(labels['matches'])
    assert len(frozen)==len(source)==len(observed)==10
    assert {x['id'] for x in frozen}==source.keys()==observed.keys()
    rows=[]; hf_probe={f:[] for f in (.35,.40,.45,.50,.55)}
    for x in frozen:
        i=x['id']; l=observed[i]; r=source[i]
        validate_goals(l)
        assert parse_time(inputs['cutoff_hkt'])<parse_time(r['kickoff'])
        assert x['formal_grant'] is None and x['stake_u']==0
        h,a=score(l['ft'])
        w,j,g,t = sign(h-a),'让'+sign(h-a+r['line']),G[min(7,h+a)],result(l['ht'])+result(l['ft'])
        assert j==l['jc']
        sc=[item[0] for item in x['rank']['score']]
        jp,gp,hp=dict(zip(J,x['j_matrix'])),dict(zip(G,x['g'])),dict(x['ht'])
        wp=dict(zip(W,x['w']))
        gr=rank(G,gp)
        row=dict(id=i,home=r['home'],away=r['away'],ft=l['ft'],ht=l['ht'],at80=l['at80'],
            actual_w=w,jc_actual=j,goal_actual=g,htft_actual=t,score_actual=l['ft'],
            jc_line=r['line'],jc_p=jp,goal_p=gp,htft_p=hp,wdl_p=wp,score_actual_p=x['q'][h][a],
            score_pick=sc,wdl_pick=x['rank']['w'],jc_pick=x['rank']['j'],goal_pick=x['rank']['g'],htft_pick=x['rank']['ht'],
            jc_raw_pick=x['rank']['raw_handicap'],goal_raw_pick=x['rank']['raw_goal'],htft_market_pick=x['rank']['htMarket'],
            olc=x['olc'],goal_gap23_pp=100*(gp[gr[1]]-gp[gr[2]]),goal_gap34_pp=100*(gp[gr[2]]-gp[gr[3]]),
            goal_first_out=gr[3],goals=l['goals'],events=l['notable_extra_events'])
        assert row['goal_pick']==gr[:3]
        assert len(row['jc_pick'])==2
        for f, trials in hf_probe.items():
            p=htft(x['q'],f)
            assert all(abs(sum(v for k,v in p.items() if k[1]==outcome)-wp[outcome])<1e-8 for outcome in W)
            if f==.45: assert max(abs(p[k]-hp[k]) for k in H)<1e-8
            ordered=rank(H,p)
            trials.append(dict(id=i,top1=ordered[0],top2=ordered[:2],prob=p[t],
                logloss=-math.log(p[t]),brier=sum((v-(k==t))**2 for k,v in p.items()),a=t))
        rows.append(row)
    count=lambda f:sum(f(r) for r in rows)
    stats=dict(wdl_top1=count(lambda r:r['actual_w'] in r['wdl_pick'][:1]),wdl_top2=count(lambda r:r['actual_w'] in r['wdl_pick']),
        jc_top1=count(lambda r:r['jc_actual'] in r['jc_pick'][:1]),jc_top2=count(lambda r:r['jc_actual'] in r['jc_pick']),
        goal_top1=count(lambda r:r['goal_actual'] in r['goal_pick'][:1]),goal_top2=count(lambda r:r['goal_actual'] in r['goal_pick'][:2]),
        goal_top3=count(lambda r:r['goal_actual'] in r['goal_pick']),score_top3=count(lambda r:r['score_actual'] in r['score_pick']),
        htft_top1=count(lambda r:r['htft_actual'] in r['htft_pick'][:1]),htft_top2=count(lambda r:r['htft_actual'] in r['htft_pick']),
        halftime_equals_fulltime=count(lambda r:r['htft_actual'][0]==r['htft_actual'][1]),
        shift_after_80=count(lambda r:result(r['at80'])!=result(r['ft'])),
        goals_first_half=sum(sum((m<=45 if isinstance(m,int) else m.startswith('45+')) for m,_,_ in r['goals']) for r in rows),
        goals_full=sum(len(r['goals']) for r in rows),
        jc_actual_replacements=count(lambda r:r['jc_pick']!=r['jc_raw_pick']),
        goal_actual_replacements=count(lambda r:r['goal_pick']!=r['goal_raw_pick']))
    hf={f:dict(top1=sum(x['a']==x['top1'] for x in a),top2=sum(x['a'] in x['top2'] for x in a),
        mean_logloss=sum(x['logloss'] for x in a)/len(rows),mean_brier=sum(x['brier'] for x in a)/len(rows),
        changed_top2=[x['id'] for x in a if x['top2']!=next(r['htft_pick'] for r in rows if r['id']==x['id'])])
        for f,a in hf_probe.items()}
    lead1=[r for r in rows if abs(score(r['at80'])[0]-score(r['at80'])[1])==1]
    return dict(sample='Settled baseline forward result; counterfactuals are development only',
                rows=rows,summary=stats,hf_fixed_share_sensitivity=hf,
                cps_5_for_third={pp:eval_swap(rows,'goal',pp/100,'5') for pp in [2,5,8]},
                emc_draw_for_second={pp:eval_swap(rows,'jc',pp/100,'让平') for pp in [2,5,8]},
                one_goal_leads_at_80=[(r['id'],r['at80'],r['ft']) for r in lead1])

if __name__=='__main__':
    print(json.dumps(run(*(json.load(open(f,encoding='utf8')) for f in sys.argv[1:4])),ensure_ascii=False,indent=2))

