"""Exact clashes of bought parts with the prints and each other. Usage: bought_parts.py tail | head | skip pitch|yaw ANGLE"""
import sys, pathlib, itertools, build123d as bd
A=pathlib.Path(__file__).resolve().parents[1]/'assembly/parts'
def S(n,where=None): return [(where*s if where else s) for s in bd.import_step(str(A/f'{n}.step')).solids()]
def bb(p): b=p.bounding_box(); return tuple(b.min),tuple(b.max)
def clash(a,b):
    B=[(q,bb(q)) for q in b]; tot=0; hits=0; tested=0
    for p in a:
        lo,hi=bb(p)
        for q,(l,h) in B:
            if any(hi[k]<l[k] or h[k]<lo[k] for k in range(3)): continue
            tested+=1; r=p.intersect(q)
            v=sum(w.volume for w in (r if isinstance(r,(list,tuple)) else [r])) if r is not None else 0
            if v>1e-3: hits+=1; tot+=v
    return f'{tot:.2f} mm3 in {hits} places ({tested} pairs tested)'
m=sys.argv[1]
if m=='tail':
    d=S('waveshare_servo_driver_esp32'); print('driver / tail print',clash(d,S('tail')),flush=True); print('driver / servo 12',clash(d,S('servo_body')))
if m=='head':
    n=['head','xiao_esp32s3_sense','vl53l5cx_pololu_3417','vl53l4cd_pololu_3692']; P={k:S(k) for k in n}
    for a,b in itertools.combinations(n,2): print(a,'/',b,clash(P[b],P[a]),flush=True)
if m=='skip':       # a middle against the segment after next: skip pitch|yaw angle
    M=S('middle')[0]; first=sys.argv[2]=='pitch'; a=int(sys.argv[3])
    J=lambda pitch,t: bd.Pos(106,0,0)*bd.Rot(0,0,t)*bd.Rot(-90 if pitch else 90,0,0)
    for b in (-120,0,120): print('first joint',sys.argv[2],a,'next',b,'gap mm',round(M.distance_to(J(first,a)*J(not first,b)*M),1),flush=True)
