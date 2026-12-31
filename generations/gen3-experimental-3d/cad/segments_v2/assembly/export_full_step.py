"""Writes STEP/full_snake.step: the straight robot with named links and parts. Y is up, as in SolidWorks. A STEP file holds no joints."""
import copy, pathlib
import build123d as bd
H=pathlib.Path(__file__).resolve().parent; OUT=H.parent/'STEP/full_snake.step'
COL={'head':'#d98c3f','middle':'#5b7fa6','tail':'#6a9a62','servo_body':'#2b2d31','waveshare_servo_driver_esp32':'#1f6f4a'}
read={}
def part(name,label,at):
    if name not in read: read[name]=bd.Compound(bd.import_step(str(H/f'parts/{name}.step')).solids())
    p=copy.copy(read[name]); p.location=at; p.label=label; p.color=bd.Color(COL.get(name,'#9aa0a8')); return p
at=[bd.Location()]
for j in range(1,13): at.append(at[-1]*bd.Pos(82 if j==1 else 106,0,0)*bd.Rot(-90 if j%2 else 90,0,0))
links=[]
for n,w in enumerate(at):
    if n==0: it=[('head','head'),('horns_head','horns_st3215'),('xiao_esp32s3_sense','camera_xiao_s3_sense'),('vl53l5cx_pololu_3417','distance_front_vl53l5cx'),('vl53l4cd_pololu_3692','distance_floor_vl53l4cd')]
    elif n==12: it=[('tail','tail'),('servo_body','servo_st3215'),('waveshare_servo_driver_esp32','servo_driver_esp32')]
    else: it=[('middle','middle'),('servo_body','servo_st3215'),('horns_mid_to_yaw' if n%2 else 'horns_mid_to_pitch','horns_st3215')]
    links.append(bd.Compound(children=[part(a,b,w) for a,b in it],label='link_head' if n==0 else 'link_tail_servo_id12' if n==12 else f'link_mid_servo_id{n:02d}'))
print('parts',sum(len(l.children) for l in links),'written',bd.export_step(bd.Compound(children=links,label='full_snake'),str(OUT)),OUT.stat().st_size//1024,'KB',flush=True)
