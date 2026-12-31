"""Exact fit checks on the exported STEP files with the official servo. Usage: fit.py servo|boards|sweep [parent child sign]"""
import sys, math, pathlib
import build123d as bd
H=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(H.parents[3]/'.scratch/gen3-body-calcs'))
def load(n): return bd.import_step(str(H/f'STEP/{n}.step')).solids()[0]
def box(x,y,z): return bd.Pos(*[(a+b)/2 for a,b in (x,y,z)])*bd.Box(*[b-a for a,b in (x,y,z)])
def rod(o,d,r,l): return bd.Solid.make_cylinder(r,l,bd.Plane(origin=o,z_dir=d))
def vol(a,b):
    r=a.intersect(b)
    if r is None: return 0.
    return sum(q.volume for q in (r if isinstance(r,(list,tuple)) else [r]))
def servo():
    c=[(ascii(q.label),q.translate((25.5,9.025,0))) for q in bd.import_step(str(H.parent/'ST3215.step')).children]
    case=[s for l,q in c if 'ZK' in l or 'ZIJI' in l for s in q.solids()]; horn=[s for l,q in c if '91d1' in l for s in q.solids()]
    return case,horn
SIDE=-90 if 'pitch' in sys.argv else 90   # pitch joints: child up is +Z; yaw joints: child up is +Y
def turn(p,L,t): return p.rotate(bd.Axis.X,SIDE).rotate(bd.Axis.Z,t).translate((L,0,0))   # child into parent frame
JOINT={'middle':106,'head':82}
def screws(L):
    m3=[]
    for s in (1,-1):
        for dx,dy in ((7,0),(-7,0),(0,7),(0,-7)): m3+=[rod((L+dx,dy,s*16.5),(0,0,s),1.5,8.1),rod((L+dx,dy,s*24.6),(0,0,s),2.9,2.2)]
    return m3
def case_screws(): return [rod((x,14.1,z),(0,1,0),1.0,4) for x in (8.3,29) for z in(10.25,-10.25)]+[rod((x,18.1,z),(0,1,0),1.9,1.4) for x in (8.3,29) for z in(10.25,-10.25)]
mode=sys.argv[1]
if mode=='servo':
    case,horn=servo()
    for n in ('middle','tail'):
        p=load(n); print(n,'servo overlap mm3',round(sum(vol(p,s) for s in case+horn),2),'case gap',round(min(p.distance_to(s) for s in case),2),'horn gap',round(min(p.distance_to(s) for s in horn),2))
        print('  case screws overlap (thread bites the servo, not the print):',round(sum(vol(p,s) for s in case_screws()),2))
        drv=[rod((x,19.5,z),(0,1,0),1.9,60) for x in (8.3,29) for z in(10.25,-10.25)]; print('  driver path blocked mm3',round(sum(vol(p,s) for s in drv),2))
        plug=box((16,33),(-25.5,-18.5),(-9,9)); print('  plug room blocked mm3',round(vol(p,plug),2))
        print('  sliding in, overlap at each mm-offset:',[round(sum(vol(p,s.translate((-d,0,0))) for s in case+horn),1) for d in (2,6,12,20,28,36,44)])
    for n,L in JOINT.items():
        p=load(n); cc=[turn(s,L,0) for s in case]; hh=[turn(s,L,0) for s in horn]
        print(n,'fork: horn overlap',round(sum(vol(p,s) for s in hh),2),'horn gap',round(min(p.distance_to(s) for s in hh),3),'case gap',round(min(p.distance_to(s) for s in cc),2),'M3 overlap',round(sum(vol(p,s) for s in screws(L)),2))
        bite=[round(sum(vol(h,s) for h in hh),1) for s in screws(L)[::2]]; hitc=[round(sum(vol(c,s) for c in cc),2) for s in screws(L)[::2]]; print('  each M3 in horn mm3',bite,'touching the servo case mm3',hitc)
        d=[rod((L+dx,dy,s*26.8),(0,0,s),2.9,60) for s in (1,-1) for dx,dy in ((7,0),(-7,0),(0,7),(0,-7))]; print('  driver path blocked',round(sum(vol(p,q) for q in d),2))
        print('  fork sliding back over horns, overlap:',[round(sum(vol(p,s.translate((d_,0,0))) for s in hh+cc),2) for d_ in (1,4,8,14,22,30)])
if mode=='boards':
    from detail import comp
    for n in ('middle','head','tail'):
        p=load(n); c=comp['mid' if n=='middle' else n]
        for k,b in c.items():
            if k in ('servo','case'): continue
            v=vol(p,box(*b)); print(n,k,'OK' if v<1e-3 else f'CLASH {v:.1f} mm3',end='; ')
        print()
    b=bd.import_step(str(H.parent/'Servo Driver with ESP32.step')); q=b.bounding_box(); print('driver board STEP size',[round(v,1) for v in (q.size.X,q.size.Y,q.size.Z)])
if mode=='sweep':
    par,ch,sg=sys.argv[2],sys.argv[3],int(sys.argv[4]); case,horn=servo(); P,C=load(par),load(ch); L=JOINT[par]
    fixed=[P]+screws(L)[1::2]; mov=[C]+case+case_screws()[4:]; out=[]
    for t in (0,60,90,105,120):
        m=[turn(s,L,sg*t) for s in mov]; d=P.distance_to(m[0]); e=min(P.distance_to(s) for s in m[1+len(case):]); f=min(P.distance_to(s) for s in m[1:1+len(case)])
        h=min(a.distance_to(m[0]) for a in fixed[1:]); out.append((t,round(d,2),round(f,2),round(e,2),round(h,2)))
    print(par,'>',ch,sg,'angle: print-print, print-servo, print-case screws, horn screws-print'); print('  ',out)
if mode=='fault':   # each check must notice a planted mistake
    case,horn=servo(); p=load('middle')
    print('servo moved 1 mm: overlap',round(sum(vol(p,s.translate((0,0,1))) for s in case),1)); print('screw moved 3 mm: overlap',round(vol(p,rod((11.3,15,10.25),(0,1,0),1.0,4)),1))
    q=turn(load('middle'),100,120); print('joint 6 mm too short at 120: gap',round(p.distance_to(q),2),'overlap',round(vol(p,q),1)); print('pack 3 mm too long: overlap',round(vol(p,box((37.4,54.6),(-29,24),(-9,9))),1))
