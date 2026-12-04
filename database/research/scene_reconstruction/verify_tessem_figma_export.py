import json
from tessem_regions import OUT,SOURCE,SHA,OLD_C,OLD_U,C_SHA,U_SHA,sha,svg,mask,compare,paths


def main():
    draft_file=OUT/"partition.json"
    draft=json.loads(draft_file.read_text(encoding="utf8"))
    assert sha(SOURCE)==SHA and sha(OLD_C)==C_SHA and sha(OLD_U)==U_SHA
    prior=paths(OLD_C)
    expected={r["element_id"]:r for r in prior+draft["new_records"]+draft["unresolved_records"]}
    c=OUT/"figma-candidate.svg"
    u=OUT/"figma-unresolved.svg"
    candidates=paths(c)
    unresolved=paths(u)
    actual={r["element_id"]:r for r in candidates+unresolved}
    assert len(candidates)==33 and len(unresolved)==1 and len(actual)==len(expected)==34
    assert set(actual)==set(expected)
    for r in prior:
        assert actual[r["element_id"]]==r,r["element_id"]
    checks={}
    for k in actual:
        assert actual[k]["fill"].lower()==expected[k]["fill"].lower()
        checks[k]=compare(mask(svg([actual[k]])),mask(svg([expected[k]])))
        assert checks[k]["different_pixels"]==0 and checks[k]["iou"]==1,(k,checks[k])
    full=compare(mask(svg(prior+paths(OLD_U))),mask(svg(candidates+unresolved)))
    assert full["different_pixels"]==0 and full["iou"]==1
    clean={}
    for name,items in (("candidate",candidates),("unresolved",unresolved),("composition",candidates+unresolved)):
        p=OUT/("figma-clean-"+name+".svg")
        p.write_bytes(svg(items))
        clean[name]=sha(p)
    report={"source_sha256":SHA,"native_viewbox":draft["native_viewbox"],"figma_board_id":"9:344","figma_revision_id":"46:97","figma_composition_id":"46:101","figma_candidate_id":"46:105","figma_unresolved_id":"46:102","prior_candidate_regions":8,"new_candidate_regions":25,"candidate_regions":33,"unresolved_vectors":1,"assigned_source_components":26,"unresolved_source_components":22,"unchanged_prior_paths":8,"source_mask_min_iou":min(r["source_mask_comparison"]["iou"] for r in draft["new_records"]),"source_mask_comparisons":{r["element_id"]:r["source_mask_comparison"] for r in draft["new_records"]},"base_candidate_sha256":sha(OLD_C),"base_unresolved_sha256":sha(OLD_U),"candidate_export_sha256":sha(c),"unresolved_export_sha256":sha(u),"clean_export_sha256":clean,"full_comparison":full,"individual_roundtrip":checks,"milestone_eligible_ids":draft["eligible_ids"],"local_partition_sha256":sha(draft_file),"status":"verified_geometry_review_proposal_not_archaeological_approval"}
    (OUT/"figma-validation.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("individual_roundtrip","source_mask_comparisons")},indent=2))


if __name__=="__main__":
    main()
