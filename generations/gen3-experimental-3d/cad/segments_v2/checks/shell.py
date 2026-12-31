"""Finds unplanned holes: fires rays outward from the board space and reports where no wall is met."""
import sys, math, collections
import build123d as bd
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.gp import gp_Lin, gp_Pnt, gp_Dir
CASE={'middle':((62,64,66,68,70,72),0),'head':((42,44,46,48),0),'tail':((66,72,80,90,100),0)}
for n in sys.argv[1:] or CASE:
    s=bd.import_step(f'STEP/{n}.step').solids()[0]; I=IntCurvesFace_ShapeIntersector(); I.Load(s.wrapped,1e-6)
    print(n)
    for x in CASE[n][0]:
        row=''
        for a in range(0,360,10):
            t=math.radians(a); I.Perform(gp_Lin(gp_Pnt(x,0,0),gp_Dir(0,math.cos(t),math.sin(t))),0,80)
            row+='.' if I.NbPnt()==0 else '#'
        print('  x',x,row,' (each mark 10 deg, from +Y toward +Z; . = open)')
