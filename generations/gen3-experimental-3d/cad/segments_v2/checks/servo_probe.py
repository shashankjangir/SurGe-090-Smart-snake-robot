"""Probes solid material along y at each screw position, and the case outline the cradle must clear."""
import build123d as bd
s=bd.import_step(r"../ST3215.step"); P=[(c.label,c.translate((25.5,9.025,0))) for c in s.children]
def spans(x,z,lo=-22,hi=22):
    line=bd.Edge.make_line((x,lo,z),(x,hi,z)); out=[]
    for l,p in P:
        for so in p.solids():
            r=so.intersect(line)
            if r is None: continue
            for e in (r if isinstance(r,(list,tuple)) else [r]):
                for q in e.edges(): b=q.bounding_box(); out.append((round(b.min.Y,2),round(b.max.Y,2),ascii(l)[:9]))
    return sorted(out)
for x,z in ((8.3,10.25),(29,10.25),(32.75,10.25),(32.75,10)):
    print('axis',x,z,spans(x,z)); print('   rim 1.3 out',spans(x-1.3,z)[:1],spans(x-1.3,z)[-1:]); print('   rim 2.6 out',spans(x-2.6,z)[:1],spans(x-2.6,z)[-1:])
print('horn hole',spans(7,0)); print('horn between',spans(5,5)); print('centre',spans(0,0)); print('centre ring 3',spans(3,0))
case=[p for l,p in P if l in('ZK_122','SG-ZIJI_15','XG-ZIJI_16')]
for x0,x1 in ((-11,-4),(-4,4),(4,12),(12,20),(20,28),(28,36)):
    for z0,z1 in ((0,6.6),(6.6,9),(9,12.6)):
        b=bd.Pos((x0+x1)/2,0,(z0+z1)/2)*bd.Box(x1-x0,60,z1-z0); lo=9;hi=-9
        for p in case:
            for so in p.solids():
                r=so.intersect(b)
                if r is None: continue
                for q in (r if isinstance(r,(list,tuple)) else [r]):
                    bb=q.bounding_box(); lo=min(lo,bb.min.Y);hi=max(hi,bb.max.Y)
        print('case x',x0,x1,'z',z0,z1,'y %.2f..%.2f'%(lo,hi))
