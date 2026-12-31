"""Lists the servo's cylindrical holes, in the segment frame (x back, horn axis along y)."""
import build123d as bd, collections
s=bd.import_step(r"../ST3215.step")
for c in s.children:
    m=c.translate((25.5,9.025,0)); b=m.bounding_box()
    print(ascii(c.label),'x %.2f..%.2f y %.2f..%.2f z %.2f..%.2f'%(b.min.X,b.max.X,b.min.Y,b.max.Y,b.min.Z,b.max.Z))
    seen=collections.defaultdict(list)
    for f in m.faces().filter_by(bd.GeomType.CYLINDER):
        r=f.radius
        if r is None or r>3.2: continue
        ax=f.axis_of_rotation.direction; p=f.axis_of_rotation.position; q=f.bounding_box()
        if abs(ax.Y)>.99: seen[(round(p.X,2),round(p.Z,2),round(r*2,2))].append((round(q.min.Y,2),round(q.max.Y,2)))
    for k,v in sorted(seen.items()): print('   hole x %.2f z %.2f dia %.2f'%k,'y',sorted(set(v)))
