"""Verify saved-data projections and immutable original files."""
import hashlib,json,statistics
from pathlib import Path
from build_upgrade import OUT,ROOT,verify_originals,digest

def main():
    seals=verify_originals()
    manifest=json.loads((OUT/'release-manifest.json').read_text())
    actual={str(p.relative_to(OUT)) for p in OUT.rglob('*') if p.is_file()}
    assert actual==set(manifest)|{'release-manifest.json'}
    for name,sha in manifest.items():assert digest(OUT/name)==sha,name
    data=json.loads((OUT/'review-data.json').read_text())
    for name,sha in data['source_sha256'].items():assert digest(ROOT/'results'/name)==sha
    assert len(data['windows'])==24 and len(data['points'])==576 and len(data['decisions'])==288
    assert len({(r['window_id'],r['design_id'],r['repeat']) for r in data['repeats']})==1728
    for point in data['points']:
        values=[r['p95_ns'] for r in data['repeats'] if (r['window_id'],r['design_id'])==(point['window_id'],point['design_id'])]
        assert len(values)==3 and statistics.median(values)==point['actual_p95_ns']
        assert min(values)==point['p95_min_ns'] and max(values)==point['p95_max_ns']
    originals=json.loads((ROOT/'results/policy-decisions.json').read_text())
    assert data['decisions']==[r for r in originals if r['policy'] in ['fit-fixed','point','conservative','fixed-bm25']]
    html=(OUT/'index.html').read_text()
    assert digest(OUT/'review-data.json') in html
    for marker in ['id="ui-toolbar"','id="ui-edit-bar"','id="ui-editor-modal"','id="ui-content"','No new experiment was run']:
        assert marker in html,marker
    print(json.dumps({'pass':True,'original_files_unchanged':len(seals['files']),'runtime_files':len(actual),'point_repeat_projections':576,'unchanged_saved_policy_decisions':288}))
if __name__=='__main__':main()
