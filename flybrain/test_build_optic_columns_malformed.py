import sys,types
def stub(name,**kw):
    m=types.ModuleType(name)
    for k,v in kw.items(): setattr(m,k,v)
    sys.modules[name]=m; return m
def bad(*fns):
    for fn in fns:
        try: fn()
        except ValueError: continue
        raise AssertionError("no ValueError")
def load_pkg(modname,filename,pkg="pkg"):
    import importlib.util
    if pkg not in sys.modules:
        p=types.ModuleType(pkg); p.__path__=[]; sys.modules[pkg]=p
    import os; spec=importlib.util.spec_from_file_location(f"{pkg}.{modname}",os.path.join(os.path.dirname(os.path.abspath(__file__)),filename))
    m=importlib.util.module_from_spec(spec); sys.modules[f"{pkg}.{modname}"]=m; spec.loader.exec_module(m); return m
import zipfile, tempfile, os
stub("pyarrow"); stub("pyarrow.feather",read_table=lambda *a,**k:None)
stub("scipy"); stub("scipy.sparse",csr_matrix=object)
stub("pkg.data",DATA=".")
m=load_pkg("build","build.py")
NS="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
def book(rows):
    fd,path=tempfile.mkstemp(suffix=".xlsx"); os.close(fd)
    strings=["ME_L_col_1_2","ME_R_col_3_4"]
    ss=f'<sst xmlns="{NS}">'+ "".join(f"<si><t>{s}</t></si>" for s in strings)+"</sst>"
    def sheet(data):
        out=[f'<worksheet xmlns="{NS}"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row>']
        for i,(a,b) in enumerate(data,2):
            out.append(f'<row r="{i}"><c r="A{i}" t="s"><v>{a}</v></c><c r="B{i}"><v>{b}</v></c></row>')
        return "".join(out)+"</sheetData></worksheet>"
    with zipfile.ZipFile(path,"w") as z:
        z.writestr("xl/sharedStrings.xml",ss)
        z.writestr("xl/worksheets/sheet1.xml",sheet(rows))
        z.writestr("xl/worksheets/sheet2.xml",sheet([]))
    return path
assert m.optic_columns(book([(0,"42")]))=={42:("L",1,2)}
bad(lambda:m.optic_columns(book([(0,"42.5")])),lambda:m.optic_columns(book([(0,"abc")])),
 lambda:m.optic_columns(book([(0,"42"),(1,"42")])))
print("ok")
