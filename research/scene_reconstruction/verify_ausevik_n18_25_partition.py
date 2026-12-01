import json
from pathlib import Path

from shapely.ops import unary_union

from partition_ausevik_n18_25 import OUT, SOURCE, SOURCE_SHA, EXPORT, EXPORT_SHA, PARENT, parse
from verify_ausevik_n33_proposal import paths, flat, mask, compare, sha


def main():
    draft_path = OUT / "partition.json"
    draft = json.loads(draft_path.read_text(encoding="utf8"))
    assert sha(SOURCE) == SOURCE_SHA and sha(EXPORT) == EXPORT_SHA
    assert draft["source_sha256"] == SOURCE_SHA
    assert draft["symmetric_difference_area"] == 0 and draft["overlap_area"] == 0
    files = [EXPORT, OUT.parent / "figma-22-988-unresolved.svg", OUT / "figma-005-candidate.svg", OUT / "figma-005-unresolved.svg"]
    oldc, oldu, newc, newu = map(paths, files)
    old = oldc | oldu
    new = newc | newu
    expected = paths(OUT / "candidate.svg") | paths(OUT / "unresolved.svg")
    assert len(oldc) == 17 and len(oldu) == 37 and len(old) == 54
    assert len(newc) == 20 and len(newu) == 41 and len(new) == 61
    assert len(expected) == 8 and set(new) == (set(old) - {PARENT}) | set(expected)
    unchanged = set(old) - {PARENT}
    for k in unchanged:
        assert all(old[k].get(a) == new[k].get(a) for a in ("d", "fill", "fill-rule")), k
    checks = {}
    for k in expected:
        assert new[k].get("fill") == expected[k].get("fill")
        checks[k] = compare(mask(flat([expected[k]])), mask(flat([new[k]])))
        assert checks[k]["iou"] == 1 and checks[k]["different_pixels"] == 0
    partition = compare(mask(flat([old[PARENT]])), mask(flat([new[k] for k in expected])))
    full = compare(mask(flat(old.values())), mask(flat(new.values())))
    assert partition["different_pixels"] <= 1 and full["different_pixels"] <= 1
    parent_geometry = parse(old[PARENT].get("d"))
    pieces = [parse(new[k].get("d")) for k in expected]
    union = unary_union(pieces)
    area_error = parent_geometry.symmetric_difference(union).area
    overlap = sum(p.area for p in pieces) - union.area
    assert area_error < .1 and abs(overlap) < .1
    clean = {}
    for name, items in (("candidate", newc), ("unresolved", newu), ("composition", new)):
        p = OUT / ("figma-005-clean-" + name + ".svg")
        p.write_bytes(flat(items.values()))
        clean[name] = sha(p)
    report = {
        "source_sha256": SOURCE_SHA,
        "native_viewbox": "0 0 2226 884",
        "parent_element_id": PARENT,
        "figma_board_id": "9:110",
        "figma_base_revision_id": "22:983",
        "figma_revision_id": "26:112",
        "figma_composition_id": "26:116",
        "figma_candidate_id": "26:157",
        "figma_unresolved_id": "26:117",
        "candidate_regions": len(newc),
        "unresolved_regions": len(newu),
        "touching_groups": 3,
        "unchanged_paths": len(unchanged),
        "partition_comparison": partition,
        "full_comparison": full,
        "local_vector_symmetric_difference_area": draft["symmetric_difference_area"],
        "local_vector_overlap_area": draft["overlap_area"],
        "figma_vector_symmetric_difference_area": area_error,
        "figma_vector_overlap_area": overlap,
        "updated_vector_checks": checks,
        "raw_export_sha256": {p.name: sha(p) for p in files},
        "clean_export_sha256": clean,
        "local_partition_sha256": sha(draft_path),
        "status": "verified_geometry_review_proposal_not_archaeological_approval",
    }
    (OUT / "figma-005-validation.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k != "updated_vector_checks"}, indent=2))


if __name__ == "__main__":
    main()
