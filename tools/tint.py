import sys,json
from pxr import Usd,UsdShade
s=Usd.Stage.Open(sys.argv[1]);r={}
for p in s.Traverse(Usd.TraverseInstanceProxies()):
    if p.IsA(UsdShade.Material):
        for c in p.GetChildren():
            i=UsdShade.Shader(c).GetInput('diffuse_tint') if c.IsA(UsdShade.Shader) else None
            if i and i.Get() is not None:r[p.GetName()]=list(i.Get())
print(json.dumps(r))
