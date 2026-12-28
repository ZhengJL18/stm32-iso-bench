"""Binary STL review. Do not infer watertightness from a signed volume alone."""
from collections import defaultdict
import math
import struct

from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.StlAPI import StlAPI_Writer

from cad_geometry import box, need, solids, valid, volume

RECORD = struct.Struct('<12fH')


def difference(a, b):
    return tuple(x-y for x,y in zip(a,b))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def inspect_mesh(data, *, places=6):
    """Check paired manifold edges, windings, normals, component volumes and bounds.

    Equality uses quantized coordinates in mm. Degenerate faces are fatal.
    A disconnected part cannot be mistaken for a single connected shell.
    """
    need(len(data)>=84, 'short STL header')
    count = struct.unpack_from('<I',data,80)[0]
    need(count and len(data)==84+RECORD.size*count, 'bad STL length')
    edges = {}
    vertex = {}
    bounds = [[math.inf]*3, [-math.inf]*3]
    graph = defaultdict(set)
    volumes = []
    for i,row in enumerate(RECORD.iter_unpack(memoryview(data)[84:])):
        need(all(math.isfinite(x) for x in row[:12]), 'nonfinite STL')
        coords = [row[j:j+3] for j in (3,6,9)]
        a,b,c = coords
        normal = cross(difference(b,a),difference(c,a))
        need(math.hypot(*normal) > 1e-12, 'degenerate STL face', i)
        need(dot(normal,row[:3])>0, 'inverted STL normal', i)
        volumes.append(dot(a,normal)/6)
        vs = []
        for point in coords:
            for dim,x in enumerate(point):
                bounds[0][dim] = min(bounds[0][dim], x)
                bounds[1][dim] = max(bounds[1][dim], x)
            p = tuple(round(x,places) for x in point)
            vs.append(vertex.setdefault(p,len(vertex)))
        need(len(set(vs))==3, 'collapsed STL triangle',i)
        for u,v in zip(vs,vs[1:]+vs[:1]):
            need((u,v) not in edges, 'duplicate STL edge',i)
            edges[u,v] = i
            if (v,u) in edges:
                other = edges[v,u]
                graph[i].add(other)
                graph[other].add(i)
    need(all((v,u) in edges for u,v in edges), 'unpaired STL edge')
    unseen = set(range(count))
    shell_volumes = []
    while unseen:
        frontier = [unseen.pop()]
        region = []
        while frontier:
            tri = frontier.pop()
            region.append(volumes[tri])
            new = graph[tri].intersection(unseen)
            frontier.extend(new)
            unseen.difference_update(new)
        shell = math.fsum(region)
        need(shell>0, 'inside-out shell')
        shell_volumes.append(shell)
    return dict(triangles=count, vertices=len(vertex), shells=len(shell_volumes),
                volume_mm3=math.fsum(shell_volumes), bounds=bounds[0]+bounds[1])


def export_mesh(shape, path, chord=.012, angle=.1):
    need(valid(shape),path.name,'invalid B-rep')
    triangulator = BRepMesh_IncrementalMesh(shape,chord,False,angle,False)
    need(triangulator.IsDone(),path.name,'tessellation failed')
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    path.parent.mkdir(parents=True,exist_ok=True)
    need(writer.Write(shape,str(path)),path.name,'STL export failed')
    # Replace the free-form binary header with a deterministic review label.
    raw = path.read_bytes()
    header = f'RM27 derivative {path.stem} / mm / HOLD / not a source mesh'.encode('ascii')
    need(len(header)<=80,'STL header too long')
    path.write_bytes(header.ljust(80)+raw[80:])
    return compare_mesh(shape,path)


def compare_mesh(shape,path):
    info = inspect_mesh(path.read_bytes())
    cad = volume(shape)
    err = abs(info['volume_mm3']-cad)/cad
    deviation = max(abs(x-y) for x,y in zip(info['bounds'],box(shape)))
    need(info['shells']==len(solids(shape)),path.name,'shell count',info['shells'])
    need(err<.005,path.name,'STL relative volume error',err)
    need(deviation<.04,path.name,'STL boundary error',deviation)
    info.update(volume_err_fraction=err,bounds_err_mm=deviation)
    return info


def mesh_controls(data):
    """Reject truncated, flipped, collapsed, and geometrically open meshes."""
    def reject(raw, why):
        try:
            inspect_mesh(raw)
        except ValueError as exc:
            need(why in str(exc),'unrelated STL fault',exc)
            return
        raise RuntimeError('mesh fault accepted '+why)
    reject(data[:-1], 'bad STL length')
    bad = bytearray(data)
    normal = struct.unpack_from('<3f',bad,84)
    struct.pack_into('<3f',bad,84,*(-v for v in normal))
    reject(bad,'inverted STL normal')
    bad = bytearray(data)
    bad[108:120] = bad[96:108]
    reject(bad,'degenerate STL face')
    bad = bytearray(data[:-50])
    struct.pack_into('<I',bad,80,(len(bad)-84)//50)
    reject(bad,'unpaired STL edge')
    return 4
