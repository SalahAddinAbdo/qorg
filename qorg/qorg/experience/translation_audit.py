"""Full static translation extraction and missing-label audit."""
from __future__ import annotations
import ast, csv, json, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
TEXT_EXTENSIONS={'.py','.js','.html','.jinja','.j2'}
JSON_LABEL_KEYS={'label','title','description','help','placeholder','empty_message','message','header','subject'}
IGNORE_DIRS={'node_modules','__pycache__','.git','dist','build'}
BILINGUAL_TEMPLATE_PATHS={'qorg/recruitment_extensions/templates/candidate_reference_check_questionnaire.html'}
BRAND_PATTERN=re.compile(r'(?i)(?<![\w.-])q\s*(?:org|fap)(?![\w.-])')
# The namespace in developer-only help is intentional, not a user-facing name.
TECHNICAL_HELP={'Developer-only public Python method inside the qorg namespace, for example qorg.qorg.experience.providers.resolve_example.'}
PRIMARY_SURFACES=('journey_experience.js','executive_brief.js','experience_preview.js','qorg_smart_desktop_v223.js')
JS_CALL=re.compile(r"(?:__|frappe\._)\(\s*([\"'`])(.+?)\1\s*(?:,|\))",re.S)
VISIBLE_CALL=JS_CALL
TEMPLATE_CALL=re.compile(r"(?:__|_)\(\s*([\"'])(.+?)\1\s*\)",re.S)
RAW_VISIBLE=re.compile(r"(?:textContent|innerText|placeholder|title|aria-label)\s*=\s*([\"'`])([A-Za-z][^\"'`]{2,100})\1")
HTML_TEXT=re.compile(r">\s*([A-Za-z][A-Za-z0-9 ,.:;!?()\-/]{2,100})\s*<")

def _files():
 for p in ROOT.rglob('*'):
  if not p.is_file() or p.suffix.lower() not in TEXT_EXTENSIONS|{'.json'}:continue
  if any(x in IGNORE_DIRS for x in p.parts) or '/tests/' in p.as_posix() or p.name.startswith('test_'):continue
  yield p

def _python(path,source):
 out=[];issues=[]
 try:tree=ast.parse(source)
 except SyntaxError as e:return out,[{'path':str(path.relative_to(ROOT)),'line':e.lineno,'issue':'python_syntax','text':str(e)}]
 for n in ast.walk(tree):
  if not isinstance(n,ast.Call) or not n.args:continue
  fn=n.func;name=fn.id if isinstance(fn,ast.Name) else fn.attr if isinstance(fn,ast.Attribute) else ''
  if name not in {'_','__'}:continue
  arg=n.args[0]
  if isinstance(arg,ast.Constant) and isinstance(arg.value,str):out.append((arg.value,n.lineno,'python'))
  else:issues.append({'path':str(path.relative_to(ROOT)),'line':n.lineno,'issue':'dynamic_translation_key','text':name})
 return out,issues

def _metadata(path,source):
 out=[]
 try:data=json.loads(source)
 except Exception as e:return out,[{'path':str(path.relative_to(ROOT)),'line':1,'issue':'invalid_json','text':str(e)}]
 def walk(v,key=None):
  if isinstance(v,dict):
   for k,x in v.items():walk(x,k)
  elif isinstance(v,list):
   for x in v:walk(x,key)
  elif isinstance(v,str) and key in JSON_LABEL_KEYS and v.strip():out.append((v.strip(),1,'metadata'))
 walk(data);return out,[]

def _catalog(lang='ar'):
 # Native translations/ar.csv and translations/en.csv share the same source keys.
 p=ROOT/'translations'/f'{lang}.csv';result={}
 if not p.exists():return result
 with p.open(encoding='utf-8-sig',newline='') as h:
  for row in csv.reader(h):
   if len(row)>=2 and row[0].strip():result[row[0].strip()]=row[1].strip()
 return result

def run():
 extracted={};issues=[];raw=[];files=0
 for path in _files():
  files+=1;source=path.read_text(encoding='utf-8',errors='replace');suffix=path.suffix.lower();found=[]
  if suffix=='.py':found,local=_python(path,source);issues.extend(local)
  elif suffix=='.json':found,local=_metadata(path,source);issues.extend(local)
  else:
   rx=JS_CALL if suffix=='.js' else TEMPLATE_CALL
   origin='javascript' if suffix=='.js' else 'template'
   found=[(m.group(2).strip(),source.count('\n',0,m.start())+1,origin) for m in rx.finditer(source)]
   if suffix=='.js':
    for m in RAW_VISIBLE.finditer(source):
     line_text=source[source.rfind('\n',0,m.start())+1:source.find('\n',m.end()) if source.find('\n',m.end())!=-1 else len(source)]
     if 'querySelector' in line_text or 'querySelectorAll' in line_text: continue
     raw.append({'path':str(path.relative_to(ROOT)),'line':source.count('\n',0,m.start())+1,'text':m.group(2).strip(),'kind':'javascript_visible_assignment'})
   else:
    for m in HTML_TEXT.finditer(source):
     if str(path.relative_to(ROOT)) in BILINGUAL_TEMPLATE_PATHS: continue
     raw.append({'path':str(path.relative_to(ROOT)),'line':source.count('\n',0,m.start())+1,'text':m.group(1).strip(),'kind':'html_text'})
  for text,line,origin in found:
   if text and '${' not in text:extracted.setdefault(text,[]).append({'path':str(path.relative_to(ROOT)),'line':line,'origin':origin})
 catalog=_catalog();english=_catalog('en');missing=[]
 for message,locations in sorted(extracted.items()):
  if any('A'<=c<='z' for c in message) and (not catalog.get(message) or catalog.get(message)==message):missing.append({'message':message,'locations':locations[:5]})
 def visible_brand(text):
  return bool(BRAND_PATTERN.search(re.sub(r"<!--.*?-->", "", text, flags=re.S))) and text not in TECHNICAL_HELP
 brand=[{'message':m,'locations':loc[:5]} for m,loc in extracted.items()
        if visible_brand(m) and (not english.get(m) or visible_brand(english[m])
                                  or not catalog.get(m) or visible_brand(catalog[m]))]
 origins={o:sum(1 for refs in extracted.values() for x in refs if x['origin']==o) for o in ('python','javascript','template','metadata')}
 return {'contract_version':'translation-audit-v2','files_scanned':files,'message_count':len(extracted),'messages':sorted(extracted),'origins':origins,'arabic_catalog_entries':len(catalog),'missing_arabic':missing,'missing_arabic_count':len(missing),'raw_visible_strings':raw,'raw_visible_count':len(raw),'duplicate_message_count':sum(len(v)>1 for v in extracted.values()),'application_name_review':brand,'issues':issues,'ok':not issues and not brand}

def render_markdown(r):
 lines=['# Translation and missing-label audit','',f"- Files scanned: {r['files_scanned']}",f"- Extracted messages: {r['message_count']}",f"- Arabic catalog entries: {r['arabic_catalog_entries']}",f"- Missing Arabic candidates: {r['missing_arabic_count']}",f"- Raw visible-string candidates: {r['raw_visible_count']}",f"- Structural issues: {len(r['issues'])}",'','## Coverage by origin']
 lines += [f'- {k}: {v}' for k,v in r['origins'].items()]
 lines += ['','## Missing Arabic candidates']+[f"- `{x['message']}`" for x in r['missing_arabic'][:300]]
 lines += ['','## Raw visible-string candidates']+[f"- `{x['path']}:{x['line']}`: {x['text']}" for x in r['raw_visible_strings'][:300]]
 lines += ['','## Application-name review']+[f"- `{x['message']}`" for x in r['application_name_review']]
 return '\n'.join(lines)+'\n'
