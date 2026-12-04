import json, hashlib, sqlite3, subprocess, xml.etree.ElementTree as ET
from pathlib import Path
from storsteinen_regions import BASE, SHA, SID, TAN, TID, NS, digest, svg, mask, iou

ROOT=Path(__file__).resolve().parents[2]
OUT=BASE/"nordic-scenes/storsteinen-regions-001"
T=BASE/"nordic-scenes/tanum-eligibility-001"
ELIGIBLE=["left-upper-animal","left-mid-animal","left-lower-animal","central-left-animal","lower-left-solid-animal","lower-left-small-animal","central-solid-figure","central-upper-animal"]
def write(p,r): p.write_text(json.dumps(r,indent=2)+"\n",encoding="utf8")
def verify(export,reference,w,h):
    root=ET.parse(export).getroot(); assert root.get("viewBox")==f"0 0 {w} {h}"
    paths=list(root.iter(NS+"path")); old=list(ET.parse(reference).getroot().iter(NS+"path"))
    assert len(paths)==len(old)==len({p.get("id") for p in paths})
    assert {p.get("id") for p in paths}=={p.get("id") for p in old}
    parent={c:n for n in root.iter() for c in n}
    for p in paths:
        assert p.get("fill-rule")=="evenodd"
        n=p
        while n is not None:
            assert not n.get("transform")
            n=parent.get(n)
    def items(ps): return [{"element_id":p.get("id"),"path_d":p.get("d")} for p in ps]
    prior={p.get("id"):p for p in old}
    individual={p.get("id"):iou(mask(svg(items([p]),w,h)),mask(svg(items([prior[p.get("id")]]),w,h))) for p in paths}
    a,b=mask(svg(items(paths),w,h)),mask(svg(items(old),w,h))
    assert min(individual.values())>=.999 and int((a^b).sum())==0
    normalized=export.with_name("figma-paths.svg");normalized.write_bytes(svg(items(paths),w,h))
    return {"figma_export_sha256":digest(export),"normalized_path_export_sha256":digest(normalized),"native_viewbox":root.get("viewBox"),"element_iou":individual,"roundtrip_differing_pixels":int((a^b).sum())}
def main():
    partition=json.loads((OUT/"partition.json").read_text(encoding="utf8"))
    s=verify(OUT/"figma.svg",OUT/"candidate.svg",2360,778)
    t=verify(T/"figma.svg",BASE/"nordic-scenes/batch-002"/TID/"candidate-motifs.svg",1110,1294)
    conn=sqlite3.connect("file:"+str(BASE/"catalog.sqlite3").replace("\\","/")+"?mode=ro",uri=True)
    matches={sha:conn.execute("select source_id from sources where lower(sha256)=?",(sha,)).fetchall() for sha in [SHA,TAN]}
    assert all(not m for m in matches.values()),matches
    write(OUT/"verification.json",s);write(T/"verification.json",t)
    chosen=[SID+"-"+name for name in ELIGIBLE]
    withheld=sorted(set(s["element_iou"])-set(chosen))
    assert len(chosen)==8 and len(withheld)==6
    records=[]
    for sha,sid,site,ref,url,board,candidate,verification,eligible,excluded,manifest,reason in [
        (SHA,SID,"Storsteinen, Alta","Knut Helskog tracing of approximately half the panel, as captioned; later website author's blue additions excluded","https://helleristninger.com/helleristninger.fld/image127.jpg","9:366","43:25",s,chosen,withheld,"data/nordic-scenes/storsteinen-regions-001/partition.json","Eight visually separable animal/figure-like forms selected by comparing original pixels and overlay. Six small upright or ambiguous/contact-bearing groups withheld. The frame is only a partial tracing. No attribution to a prehistoric artist, dating, or completeness claimed."),
        (TAN,TID,"Tanum 271:1, surface A","Tommy Andersson and Andreas Toreld, 2014, hallristning.se, as captioned","https://helleristninger.com/helleristninger.fld/image079.jpg","9:2","9:8",t,sorted(t["element_iou"]),[],"data/nordic-scenes/tanum-eligibility-001/verification.json","Three visibly separate human-like figures from the captioned plate; source heading, scale bar, rock edge, arrows, publication caption and tiny unresolved ink excluded. Previous Batch 002 groups newly reconciled, not newly drawn in this run.")]:
        record={"source_id":"source:"+sha,"source_sha256":sha,"source_url":url,"site":site,"reference":ref,"figma_board":board,"figma_candidate":candidate,"figma_export_sha256":verification["figma_export_sha256"],"normalized_path_export_sha256":verification["normalized_path_export_sha256"],"submission_id":None,"eligible_ids":eligible,"excluded_from_count":excluded,"minimum_element_iou":min(verification["element_iou"].values()),"roundtrip_differing_pixels":verification["roundtrip_differing_pixels"],"review_status":"candidate_not_approved","local_manifest":manifest,"eligibility_reason":reason,"integration_blocker":"No exact source-hash catalogue match; equivalent independent verification recorded. Reuse rights unverified; do not publish. Cross-observation identity remains provisional."}
        records.append(record)
        write(ROOT/"docs/milestone-candidates"/("storsteinen-001.json" if sha==SHA else "tanum-271-1-a.json"),{"schema_version":1,"goal":10000,"unit":"source-identified primary motif-like candidate group","scope":"Source-specific eligibility, not archaeological authentication.","records":[record]})
    report={"schema_version":1,"date":"2026-12-01","status":"verified_editable_candidate_review_pending","contributor":"Petroglyf Nordic scene reconstruction agent","figma_page_url":"https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=3-2","figma_board_url":"https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=9-366","figma_candidate_url":"https://www.figma.com/design/dOPvaWA8tmgTXTdrdirHKz/petroglyf.iverfinne.no?node-id=43-25","source_sha256":SHA,"source_id":"source:"+SHA,"scene_id":SID,"native_viewbox":"0 0 2360 778","reference":records[0]["reference"],"source_image_url":records[0]["source_url"],"prior_candidate":"9:372","archive_preserved":True,"unresolved_comments":0,"candidate_elements":14,"selected_source_components":14,"unresolved_components":592,"prior_unresolved_layer_preserved":True,"candidate_source_iou":{r["element_id"]:r["source_mask_iou"] for r in partition["candidate_records"]},"verified_export":s,"catalogue_exact_hash_matches":matches,"milestone_records":records,"milestone_reconciliation":{"goal":10000,"prior_explicit_eligible_live_ids":188,"new_candidate_eligible":8,"earlier_batch_newly_reconciled":3,"conservative_total":199,"remaining":9801,"note":"188 prior IDs verified present in live Figma against four origin/main registers and committed Bardal and Leiknes records. Raw live vector count 2814 is not a motif count."},"fleet_coordination":"Ten jobs observed; seven pending review, three failed. No overlap, no AWS work; existing fleet proposal board shfa_134311 has another contributor's correction frame.","failed_attempts":["Installed skill registry returned no Figma skill; connector guidance used for scoped operations. Linked project conversation not recovered; repo and current explicit workflow used.","No catalogue-matched submission pack for either source; equivalent exact native frame path render checks performed."],"next_source_id":"hs-f593d5d16813cca2b5506141","next_action":"Continue Storsteinen isolated right-hand figures and source attribution; reconcile concurrent Leiknes and other eligible records. Avoid ambiguous central contact clusters."}
    write(ROOT/"research/scene_reconstruction/storsteinen-regions-001-handoff.json",report)
    print("Verified",len(s["element_iou"]),len(t["element_iou"]),"minimum IoU",min(s["element_iou"].values()),min(t["element_iou"].values()),"zero differing pixels",s["roundtrip_differing_pixels"],t["roundtrip_differing_pixels"],"catalogue exact matches",matches,"eligible",len(chosen)+len(t["element_iou"]),flush=True)
if __name__=="__main__": main()
