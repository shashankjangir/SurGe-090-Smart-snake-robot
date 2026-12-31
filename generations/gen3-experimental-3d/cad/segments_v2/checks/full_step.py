"""Reads STEP/full_snake.step back: counts parts and confirms every servo axis is where its joint should be."""
import pathlib, build123d as bd
s=bd.import_step(str(pathlib.Path(__file__).resolve().parents[1]/'STEP/full_snake.step')); b=s.bounding_box()
names=[c.label for l in s.children for c in l.children]; print('links',len(s.children),[l.label for l in s.children][:3],'...',s.children[-1].label,'parts',len(names),'servos',names.count('servo_st3215'),'middles',names.count('middle'),'size',[round(v,1) for v in b.size])
bad=[]
for j,l in enumerate(s.children[:-1],1):       # each link holds the horns of the next joint
    q=[c for c in l.children if c.label=='horns_st3215'][0].bounding_box(); x=(q.min.X+q.max.X)/2; along='Y' if q.size.Y>30 else 'Z'
    if abs(x-(82+106*(j-1)))>.05 or along!=('Z' if j%2 else 'Y'): bad.append((j,x,along))
print('joints out of place:',bad)
