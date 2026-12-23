"""Reconcile historical census geography and the new 2026 legal district codes.
No population disaggregation or centroid reassignment for administrative changes."""
import csv,json, pathlib
from collections import defaultdict
def csvrows(path):
    with open(path,encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def load_boundary(path):
    topo=json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    sc=topo["transform"]["scale"]; tr=topo["transform"]["translate"]
    arcs=[]
    for arc in topo["arcs"]:
        x=y=0; points=[]
        for dx,dy in arc:
            x+=dx;y+=dy;points.append([x*sc[0]+tr[0],y*sc[1]+tr[1]])
        arcs.append(points)
    def ring(indices):
        out=[]
        for i in indices:
            part=arcs[i] if i>=0 else list(reversed(arcs[~i]))
            out.extend(part if not out else part[1:])
        if out[0]!=out[-1]:out.append(out[0])
        return out
    result={}
    for g in next(iter(topo["objects"].values()))["geometries"]:
        code=g["properties"]["SIG_CD"]
        a=g["arcs"]
        poly=[list(map(ring,a))] if g["type"]=="Polygon" else [list(map(ring,p)) for p in a]
        result[code]={"type":"MultiPolygon","coordinates":poly}
    return result
def crosswalk(root):
    p=csvrows(root/"population.csv"); regions=csvrows(root/"source_regions.csv")
    geom=load_boundary(root/"boundary.topojson")
    if {r["code"] for r in p}!=set(geom):raise ValueError("Population and geometry keys differ")
    old={r["name"]:r["code"] for r in p}
    by_name=defaultdict(list)
    for r in p:
        province,name=(r["name"].split(" ",1) if " " in r["name"] else (r["name"],r["name"]));by_name[name].append((province,r["code"]))
    # Stable union: old Incheon Jung+Dong -> new Jemulpo+Yeongjong.
    aliases={"23010":"IC_PORT","23020":"IC_PORT"}
    combined=defaultdict(list)
    for r in p:
        code=r["code"]
        combined[aliases.get(code,code)].append((r,geom[code]))
    mapping=[]
    for r in regions:
        code=r["code"]; province=r["province"]; district=r["district"]
        full=province+" "+district; rule="same_name"
        if province=="인천광역시" and district in {"제물포구","영종구"}:
            unit="IC_PORT";rule="incheon_port_union"
        elif province=="인천광역시" and district in {"서해구","검단구"}:
            unit=old["인천광역시 서구"];rule="incheon_seo_union"
        elif province=="경기도" and district.startswith("화성시 "):
            unit=old["경기도 화성시"];rule="hwaseong_union"
        elif province==district and province in old:
            unit=old[province]
        elif full in old:
            unit=aliases.get(old[full],old[full])
        else:
            # Province rename/merge does not change the old analysis geography.
            provs={"전남광주통합특별시":{"전라남도","광주광역시"},
                   "전북특별자치도":{"전라북도","전북특별자치도"},
                   "강원특별자치도":{"강원도","강원특별자치도"}}.get(province,set())
            options=[k for p,k in by_name[district] if p in provs]
            if len(options)!=1:raise ValueError("Unmapped source district: "+full)
            unit=aliases.get(options[0],options[0]);rule="renamed_province"
        mapping.append((code,unit,full,rule))
    if len(mapping)!=len({r[0] for r in mapping}) or set(r[1] for r in mapping)!=set(combined):
        raise ValueError("Coverage or duplicate source code")
    boundaries=[]
    for unit,parts in combined.items():
        first=parts[0][0];name="인천광역시 중·동구 통합권" if unit=="IC_PORT" else first["name"]
        province=name.split(" ",1)[0]
        pop=sum(int(r["2026-06"]) for r,_ in parts)
        coords=[poly for _,geo in parts for poly in geo["coordinates"]]
        boundaries.append((unit,name,province,pop,json.dumps({"type":"MultiPolygon","coordinates":coords})))
    return boundaries,mapping