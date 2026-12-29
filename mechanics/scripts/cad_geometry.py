"""Read engineering STEP data with OpenCascade. Units are mm and mm³.

Use XCAF component names to identify parts. One assembly occurrence may contain
more than one solid. Keep the part coordinates and the assembly coordinates.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import math
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.STEPControl import STEPControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID, TopAbs_VERTEX
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool as ST
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

ROOT = Path(__file__).resolve().parents[2]
MECH = ROOT / 'mechanics'
CAD = MECH / 'cad'
KIT = CAD / 'c09_v3_1_feeder'
OUT = ROOT / 'build/mechanics'
ASSEMBLIES = {'miner': CAD/'v2_2_step/mining_car_v2.step', 'launcher': CAD/'v2_2_step/launcher_v2.step'}


def need(ok, *detail):
    if not ok:
        raise ValueError(' '.join(map(str, detail)))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entities(shape, kind):
    walker = TopExp_Explorer(shape, kind)
    while walker.More():
        yield walker.Current()
        walker.Next()


def solids(shape):
    return [TopoDS.Solid_s(s) for s in entities(shape, TopAbs_SOLID)]


def vertices(shape):
    return sorted({tuple(round(v, 8) for v in BRep_Tool.Pnt_s(TopoDS.Vertex_s(pt)).Coord())
                   for pt in entities(shape, TopAbs_VERTEX)})


def valid(shape):
    return not shape.IsNull() and BRepCheck_Analyzer(shape).IsValid()


def volume(shape):
    prop = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, prop)
    return prop.Mass()


def box(shape):
    bounds = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, bounds, False, False)
    return bounds.Get()


def spans(bounds):
    return [b-a for a,b in zip(bounds[:3], bounds[3:])]


def centre(bounds):
    return [(a+b)/2 for a,b in zip(bounds[:3], bounds[3:])]


def box_gap(a, b):
    return math.hypot(*(max(x-v, u-y, 0) for x,y,u,v in zip(a[:3], a[3:], b[:3], b[3:])))


def overlap(a, b):
    if box_gap(box(a), box(b)) > 1e-5:
        return 0.
    op = BRepAlgoAPI_Common(a, b)
    need(op.IsDone() and not op.Shape().IsNull(), 'common-volume operation failed')
    result = sum(volume(s) for s in solids(op.Shape()))
    need(result > -1e-6 and math.isfinite(result), 'invalid intersection', result)
    return max(0., result)


def gap(a, b, witness=False):
    solver = BRepExtrema_DistShapeShape(a, b)
    need(solver.IsDone() and solver.NbSolution() > 0, 'failed distance query')
    if witness:
        return (solver.Value(), solver.PointOnShape1(1).Coord(), solver.PointOnShape2(1).Coord())
    return solver.Value()


def move(shape, x=0, y=0, z=0):
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(x, y, z))
    return shape.Moved(TopLoc_Location(tr))


def rotate(shape, origin, axis, degrees):
    tr = gp_Trsf()
    tr.SetRotation(gp_Ax1(gp_Pnt(*origin), gp_Dir(*axis)), math.radians(degrees))
    return shape.Moved(TopLoc_Location(tr))


def hole_axes(shape, radius=1.7):
    axes = set()
    for f in entities(shape, TopAbs_FACE):
        geom = BRepAdaptor_Surface(TopoDS.Face_s(f))
        if geom.GetType() != GeomAbs_Cylinder:
            continue
        cyl = geom.Cylinder()
        if abs(cyl.Radius()-radius) < .001 and abs(cyl.Axis().Direction().Z()) > .99999:
            axes.add(tuple(round(x, 5) for x in cyl.Location().Coord()[:2]))
    return sorted(axes)


def read_step(path):
    reader = STEPControl_Reader()
    need(reader.ReadFile(str(path)) == IFSelect_RetDone and reader.TransferRoots() > 0,
         path.name, 'STEP import')
    shape = reader.OneShape()
    need(not shape.IsNull(), path.name, 'empty STEP')
    return shape


@dataclass(frozen=True)
class Part:
    key: str
    local: object
    world: object


def _occurrences(label, frame):
    if ST.IsReference_s(label):
        linked = TDF_Label()
        need(ST.GetReferredShape_s(label, linked), 'unresolved assembly reference')
        yield from _occurrences(linked, frame.Multiplied(ST.GetLocation_s(label)))
    elif ST.IsAssembly_s(label):
        children = TDF_LabelSequence()
        need(ST.GetComponents_s(label, children, False), 'empty assembly')
        for i in range(1, children.Length()+1):
            yield from _occurrences(children.Value(i), frame)
    else:
        key = TDataStd_Name()
        need(label.FindAttribute(TDataStd_Name.GetID_s(), key), 'unnamed STEP part')
        ref = key.Get().ToExtString().split('_')[0]
        local = ST.GetShape_s(label)
        yield Part(ref, local, local.Moved(frame))


def assembly(file):
    doc = TDocStd_Document(TCollection_ExtendedString('XCAF'))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    need(reader.ReadFile(str(file)) == IFSelect_RetDone and reader.Transfer(doc), file.name, 'XCAF import')
    labels = TDF_LabelSequence()
    XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()).GetFreeShapes(labels)
    need(labels.Length() == 1, file.name, 'unexpected assembly roots')
    return list(_occurrences(labels.Value(1), TopLoc_Location()))


def compound(items):
    from OCP.TopoDS import TopoDS_Compound
    from OCP.BRep import BRep_Builder
    shape=TopoDS_Compound()
    builder=BRep_Builder()
    builder.MakeCompound(shape)
    for obj in items:
        builder.Add(shape,obj)
    return shape


def write_step(shape,path):
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    path.parent.mkdir(parents=True,exist_ok=True)
    writer=STEPControl_Writer()
    need(writer.Transfer(shape,STEPControl_AsIs)==IFSelect_RetDone,'STEP transfer',path.name)
    need(writer.Write(str(path))==IFSelect_RetDone,'STEP export',path.name)
    actual=read_step(path)
    need(len(solids(actual))==len(solids(shape)),path.name,'number of solids changed')
    need(abs(volume(actual)-volume(shape))<.1 and math.dist(box(shape),box(actual))<.001,
         path.name,'STEP roundtrip')
    return actual
