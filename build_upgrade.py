"""Build the evidence-review upgrade without changing original files."""
import base64,hashlib,json,re,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'site-v2'
EXP=ROOT/'experiments/latency-calibration-v2'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify_originals():
    seals=json.loads((EXP/'original-file-seals.json').read_text())
    for row in seals['files']:assert digest(ROOT/row['path'])==row['sha256'],row['path']
    return seals

def main():
    seals=verify_originals()
    if OUT.exists():shutil.rmtree(OUT)
    OUT.mkdir()
    for row in seals['files']:
        p=Path(row['path'])
        if p.parts[0]=='website':
            target=OUT/'original'/Path(*p.parts[1:]);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,target)
    shutil.copytree(ROOT/'website/fonts',OUT/'fonts')
    shutil.copyfile(ROOT/'website/favicon.svg',OUT/'favicon.svg')
    read=lambda n:json.loads((ROOT/'results'/n).read_text())
    summary=read('summary.json')
    repeat_rows=[json.loads(line) for line in (ROOT/'results/test-replays.jsonl').read_text().splitlines()]
    payload={'windows':read('test-windows.json'),'points':read('window-designs.json'),'decisions':[r for r in read('policy-decisions.json') if r['policy'] in ['fit-fixed','point','conservative','fixed-bm25']], 'repeats':[{'window_id':r['window_id'],'design_id':r['design_id'],'repeat':r['repeat'],'p95_ns':sorted(r['nanoseconds'])[(95*len(r['nanoseconds'])+99)//100-1]} for r in repeat_rows], 'reference_budget_ns':summary['reference_budget_ns'],'upper_factor':summary['upper_factor'],'source_sha256':{n:digest(ROOT/'results'/n) for n in ['summary.json','window-designs.json','policy-decisions.json','test-windows.json','test-replays.jsonl']},'limitations':['Saved local timings; no new benchmark','Authored repeated-query workloads, not production traffic','Dependent timing repeats','Cache128 never faces more than32 distinct query IDs','Reader review thresholds are post-hoc; no deployment guarantee']}
    (OUT/'review-data.json').write_text(json.dumps(payload,separators=(',',':'))+'\n')
    for n in ['review.mjs','review-model.mjs']:shutil.copyfile(ROOT/'ui-src'/n,OUT/n)
    css=''
    for family in ['bricolage-grotesque','manrope']:
        css+=(ROOT/f'website/fonts/{family}/font-face.css').read_text().replace('url("./',f'url("fonts/{family}/')+'\n'
    css+=(ROOT/'ui-src/review.css').read_text()
    editor=(ROOT/'templates/editor.html').read_text()
    editor=editor.replace('let fs = parseFloat(localStorage.getItem("ui-font-scale") || "1");','const uiStore={getItem(k){try{return localStorage.getItem(k)}catch{return null}},setItem(k,v){try{localStorage.setItem(k,v)}catch{}}};\n  let fs = parseFloat(uiStore.getItem("ui-font-scale") || "1");')
    editor=editor.replace('localStorage.setItem("ui-font-scale", fs)','uiStore.setItem("ui-font-scale", fs)').replace('localStorage.getItem("ui-toolbar-pos")','uiStore.getItem("ui-toolbar-pos")').replace('localStorage.setItem("ui-toolbar-pos", JSON.stringify(pos))','uiStore.setItem("ui-toolbar-pos", JSON.stringify(pos))')
    editor=editor.replace('    closeSourceEditor();\n  }\n  document','    closeSourceEditor();\n    document.dispatchEvent(new Event("ui-content-restored"));\n  }\n  document')
    editor=editor.replace('    const html =\n', '    const staticContent = content.cloneNode(true);\n    staticContent.querySelectorAll("button,input,select,textarea,script").forEach(el => el.remove());\n    staticContent.querySelectorAll("*").forEach(el => [...el.attributes].filter(a => a.name.startsWith("on")).forEach(a => el.removeAttribute(a.name)));\n    const html =\n').replace('      content.innerHTML +\n      "\\n</body>', '      staticContent.innerHTML +\n      "\\n</body>')
    template=(ROOT/'ui-src/template.html').read_text()
    for key,value in {'CSS':css,'EDITOR':editor,'DATA_SHA':digest(OUT/'review-data.json'),'APP_SRI':'sha256-'+base64.b64encode(hashlib.sha256((OUT/'review.mjs').read_bytes()).digest()).decode()}.items():template=template.replace('{{'+key+'}}',value)
    assert '{{' not in template
    (OUT/'index.html').write_text(template)
    manifest={str(p.relative_to(OUT)):digest(p) for p in sorted(OUT.rglob('*')) if p.is_file()}
    (OUT/'release-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    verify_originals()
    print(json.dumps({'original_files_unchanged':len(seals['files']),'runtime_files':len(manifest)+1,'points':len(payload['points']),'decisions':len(payload['decisions']),'repeats':len(payload['repeats'])}))
if __name__=='__main__':main()
