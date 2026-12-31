"""Places every bought part in its segment's frame and writes one STEP per part, ready for SolidWorks.

Shapes come unchanged from the makers' STEP files; only their position is set here.
"""
import math, pathlib, sys
import build123d as bd
A=pathlib.Path(__file__).resolve().parent; V=A.parent; CAD=V.parent; OUT=A/'parts'
def frame(o,x,y): return bd.Plane(origin=o,x_dir=x,z_dir=bd.Vector(*x).cross(bd.Vector(*y))).location
def write(name,solids,where=None):
    solids=[(where*s if where else s) for s in solids]; c=bd.Compound(solids); c.label=name
    bd.export_step(c,str(OUT/f'{name}.step')); b=c.bounding_box(); print(name,len(solids),'solids',[round(v,1) for v in (*b.min,*b.max)]); return solids
servo=bd.import_step(str(CAD/'ST3215.step')); body=[];horn=[]
for q in servo.children:
    (horn if '91d1' in ascii(q.label) else body).extend(q.translate((25.5,9.025,0)).solids())
def fork(L,pitch): return bd.Pos(L,0,0)*bd.Rot(-90 if pitch else 90,0,0)
made={}
made['servo_body']=write('servo_body',body)
made['horns_mid_to_yaw']=write('horns_mid_to_yaw',horn,fork(106,False))
made['horns_mid_to_pitch']=write('horns_mid_to_pitch',horn,fork(106,True))
made['horns_head']=write('horns_head',horn,fork(82,True))
# Driver board: DC jack to the rear, screw holes on the four tail posts
made['driver']=write('waveshare_servo_driver_esp32',bd.import_step(str(CAD/'Servo Driver with ESP32.step')).solids(),frame((103,15,-7.5),(-1,0,0),(0,-1,0)))
# Head sensors: all look forward (-X); the floor sensor looks 24 degrees down
c5=bd.Location((-12.7/2,-17.78/2,0)); d=math.radians(24)
made['vl53l5cx']=write('vl53l5cx_pololu_3417',bd.import_step(str(V/'vendor/vl53l5cx-carrier-model.step')).solids(),frame((8,-1.65,0),(0,1,0),(0,0,-1))*c5)
made['vl53l4cd']=write('vl53l4cd_pololu_3692',bd.import_step(str(V/'vendor/vl53l4cd-carrier-model.step')).solids(),frame((15,-15,0),(-math.sin(d),math.cos(d),0),(0,0,-1))*c5)
made['camera']=write('xiao_esp32s3_sense',bd.import_step(str(V/'vendor/xiao-s3-sense.step')).solids(),frame((26.71,13.4-6.11,-6),(0,0,1),(-1,0,0)))
printed={n:bd.import_step(str(V/f'STEP/{n}.step')).solids() for n in ('head','middle','tail')}
for n,s in printed.items(): write(n,s)
