import json
from bardal_regions import OUT, SOURCE, SHA, EXPORT, EXPORT_SHA, sha, svg, mask, compare, export_paths


def main():
    draft_file=OUT/"partition.json"
    draft=json.loads(draft_file.read_text(encoding="utf8"))
    assert sha(SOURCE)==SHA and sha(EXPORT)==EXPORT_SHA
    local=draft["candidate_records"]+draft["unresolved_records"]
    expected={r["element_id"]:r for r in local}
    c=OUT/"figma-candidate.svg"
    u=OUT/"figma-unresolved.svg"
    candidates=export_paths(c)
    unresolved=export_paths(u)
    actual={r["element_id"]:r for r in candidates+unresolved}
    assert len(candidates)==9 and len(unresolved)==2 and len(actual)==len(expected)==11
    assert set(actual)==set(expected)
    checks={}
    for k in actual:
        assert actual[k]["fill"].lower()==expected[k]["fill"].lower()
        checks[k]=compare(mask(svg([actual[k]])),mask(svg([expected[k]])))
        assert checks[k]["different_pixels"]==0 and checks[k]["iou"]==1
    full=compare(mask(svg(export_paths(EXPORT))),mask(svg(candidates+unresolved)))
    assert full["different_pixels"]==0 and full["iou"]==1
    clean={}
    for name,items in (("candidate",candidates),("unresolved",unresolved),("composition",candidates+unresolved)):
        p=OUT/("figma-clean-"+name+".svg")
        p.write_bytes(svg(items))
        clean[name]=sha(p)
    report={"source_sha256":SHA,"native_viewbox":draft["native_viewbox"],"figma_board_id":"9:316","figma_revision_id":"36:15","figma_composition_id":"36:19","figma_candidate_id":"36:25","figma_unresolved_id":"36:20","candidate_regions":9,"unresolved_vectors":2,"assigned_source_components":37,"unresolved_source_components":692,"source_mask_min_iou":min(r["source_mask_comparison"]["iou"] for r in draft["candidate_records"]),"source_mask_comparisons":{r["element_id"]:r["source_mask_comparison"] for r in draft["candidate_records"]},"base_export_sha256":sha(EXPORT),"candidate_export_sha256":sha(c),"unresolved_export_sha256":sha(u),"clean_export_sha256":clean,"full_comparison":full,"individual_roundtrip":checks,"milestone_eligible_ids":draft["milestone_eligible_ids"],"local_partition_sha256":sha(draft_file),"status":"verified_geometry_review_proposal_not_archaeological_approval"}
    (OUT/"figma-validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("individual_roundtrip","source_mask_comparisons")},indent=2))


if __name__=="__main__":
    main()
