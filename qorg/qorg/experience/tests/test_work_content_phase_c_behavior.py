import ast, pathlib, types
ROOT=pathlib.Path(__file__).resolve().parents[1] / 'my_work.py'
class Obj(dict):
    def get(self,k,default=None):return super().get(k,default)
class FakeDB:
    def __init__(self,rows,defs):self.rows=rows;self.defs=defs
    def exists(self,dt,name):return dt=='DocType' and name=='QOrg Work Content' or (dt=='Widget Definition' and name in self.defs)
def run(rows=None,defs=None,settings=None,profile=None,user='alice',requested=None):
    rows=rows or [];defs=defs or {};settings=settings or {};profile=profile or {}
    calls=[];db=FakeDB(rows,defs)
    frappe=types.SimpleNamespace(session=types.SimpleNamespace(user=user),db=db,PermissionError=PermissionError,DoesNotExistError=KeyError,throw=lambda *a: (_ for _ in ()).throw(PermissionError()),get_single=lambda x:Obj(my_work_content=rows),get_doc=lambda dt,n:Obj(defs[n]))
    import sys
    attention=types.ModuleType('qorg.qorg.experience.attention');attention.get_provider_registry=lambda:{k:types.SimpleNamespace(label=k) for k in ['todo','workflow','budget_alerts','project_deliverables','project_activities','evaluation_assignments','current_responsibility','workflow_current_user','owned_workflow_drafts']}
    for name in ['qorg','qorg.qorg','qorg.qorg.experience']:
        sys.modules.setdefault(name,types.ModuleType(name))
    sys.modules['qorg.qorg.experience.attention']=attention
    tree=ast.parse(ROOT.read_text());fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='build_my_work')
    def collect(ctx,selected,limit):calls.append(list(selected));return {'items':[],'total':0}
    ns={'frappe':frappe,'validate_company':lambda c,u:c,'effective_page_settings':lambda _:settings,'get_effective_experience':lambda **kw:profile,'collect_attention':collect,'get_recent_activity':lambda **kw:[],'bind_page_widgets':lambda *a,**kw:[],'now_datetime':lambda:'now','DEFAULT_PROVIDERS':('workflow','todo','current_responsibility','evaluation_assignments','owned_workflow_drafts')}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(ROOT),'exec'),ns)
    result=ns['build_my_work'](user=requested or user)
    return result,calls

def definition(key):return {'enabled':1,'work_provider_key':key,'data_source_type':'Registered Provider','widget_type':'List','label':key}
def row(name,section='My Responsibilities',enabled=1):return {'enabled':enabled,'widget_definition':name,'section':section}
def test_default():
    result,calls=run();assert result['work_content_managed'] is False;assert 'todo' in calls[0]
def test_configured():
    result,calls=run([row('a','Needs Attention')],{'a':definition('todo')});assert calls==[['todo']];assert result['work_content'][0]['section']=='Needs Attention'
def test_disabled_all():
    result,calls=run([row('a',enabled=0)],{'a':definition('todo')});assert calls==[[]];assert result['work_content_managed'] is True
def test_no_unregistered_or_duplicate():
    result,calls=run([row('a'),row('b'),row('c')],{'a':definition('todo'),'b':definition('todo'),'c':definition('evil')});assert calls==[['todo']]
def test_page_visibility_switch():
    result,calls=run([row('a')],{'a':definition('todo')},{'my_work_show_tasks':False});assert calls==[[]];assert result['work_content']==[]
def test_invalid_section():
    result,calls=run([row('a','Invalid')],{'a':definition('todo')});assert calls==[[]]
def test_profile_disable_all():
    result,calls=run(profile={'attention_providers':[]});assert calls==[[]]
def test_cross_user_denied():
    import unittest
    with unittest.TestCase().assertRaises(PermissionError):run(requested='bob')
