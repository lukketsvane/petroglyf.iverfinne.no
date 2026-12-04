import hashlib
import io
import json
import sqlite3
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
import cv2
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SOURCE_ID="wikimedia_122019441"
OUT=ROOT/"data/nordic-scene-candidates/NR-003"
NS="http://www.w3.org/2000/svg"
ORIGINS=[(1000,1400),(170,1370),(550,1750),(0,1060),(850,1050)]
REGIONS=[
    (3,"unlabelled-D","short_line",(542,255,555,286)),
    (3,"unlabelled-E","short_line",(671,202,680,219)),
    (3,"unlabelled-F","dot",(469,299,486,315)),
    (3,"unlabelled-G","dot",(690,328,706,344)),
    (1,"unlabelled-H","dot",(140,223,158,244)),
    (1,"unlabelled-I","dot",(126,246,143,264)),
    (1,"unlabelled-J","dot",(173,229,186,244)),
    (1,"unlabelled-K","dot",(160,261,181,282)),
    (1,"unlabelled-L","dot",(134,287,148,302)),
    (1,"unlabelled-M","dot",(146,294,159,310)),
    (1,"unlabelled-N","dot",(229,227,244,244)),
    (1,"unlabelled-O","dot",(259,315,272,330)),
    (1,"unlabelled-P","line_fragment",(314,279,334,329)),
    (1,"unlabelled-Q","line_fragment",(337,274,345,287)),
    (1,"unlabelled-R","dot",(131,319,148,335)),
    (1,"unlabelled-S","angular_mark",(81,404,108,428)),
    (1,"unlabelled-T","unclassified_dot_cluster",(95,501,142,540)),
    (1,"unlabelled-U","dot",(488,298,505,314)),
    (3,"174","oval",(79,381,115,429)),
    (3,"unlabelled-C","unclassified_dot_cluster",[(53,416),(78,416),(78,429),(155,415),(155,549),(52,549)]),
    (3,"175","angular_mark",(590,176,632,215)),
    (3,"176","divided_outline",(531,193,556,236)),
    (3,"177","incomplete_curve",(491,227,523,279),[(478,238,508,254)]),
    (3,"178","oval_with_dot",(575,220,612,278),[(605,221,635,239)]),
    (3,"179","incomplete_curve",(630,219,664,264)),
    (3,"180","incomplete_outline",(635,253,670,301),[(646,270,664,299)]),
    (3,"181","paired_divided_ovals",(676,228,730,290)),
    (3,"182","divided_oval",(398,306,428,361)),
    (3,"183","divided_oval_and_line",[(441,323),(481,321),(493,313),(499,298),(506,298),(506,319),(483,341),(484,373),(441,373)]),
    (3,"184","quartered_oval",(550,292,606,356)),
    (3,"185","oval",(609,297,649,351)),
    (3,"186","oval",(648,296,679,341)),
    (3,"187","parallel_lines",[(683,309),(756,262),(784,261),(784,279),(710,332),(698,332)],[(740,291,772,308)]),
    (3,"188","paired_divided_ovals",(383,360,444,435)),
    (3,"189","quartered_oval",(476,370,535,437),[(527,375,553,394)]),
    (3,"190","incomplete_and_closed_outlines",[(577,367),(644,367),(646,435),(617,435),(598,416),(577,416)],[(631,366,657,390)]),
    (3,"191","incomplete_outline",(654,373,685,433)),
    (3,"192","radial_mark",(335,442,366,475)),
    (3,"193","outline_and_dots",(379,441,426,508),[(367,463,393,479)]),
    (3,"194","divided_oval",(426,436,471,502),[(466,445,497,462)]),
    (3,"195","paired_incomplete_outlines",[(480,470),(536,470),(542,478),(552,491),(554,529),(480,529)],[(514,477,540,496)]),
    (3,"196","oval",(541,433,576,486)),
    (3,"197","paired_ovals",(575,427,630,486)),
    (4,"198","paired_divided_ovals",(21,216,96,288)),
    (3,"199","incomplete_outline",(842,254,875,290)),
    (4,"200","angular_mark",(120,241,159,275)),
    (4,"201","fragmented_angular_mark",(160,263,194,306)),
    (4,"202","oval",[(113,264),(133,270),(135,285),(129,306),(120,326),(105,332),(93,327),(90,310),(96,286)]),
    (4,"203","oval",[(68,307),(86,306),(93,313),(103,331),(104,364),(68,364)]),
    (4,"204","incomplete_oval",[(133,298),(159,298),(159,360),(122,360),(123,327),(128,313)]),
    (4,"205","filled_curved_mark",(0,410,68,449)),
    (4,"206","divided_oval",(66,428,104,482)),
    (4,"207","oval",(97,399,132,452),[(129,404,157,421)]),
    (3,"208","paired_ovals",(756,442,818,504)),
    (3,"209","angular_mark",(795,497,826,526)),
    (3,"210","incomplete_oval",(853,469,892,514)),
    (4,"211","oval",(146,486,180,536),[(171,529,199,545)]),
    (4,"212","paired_ovals",(200,452,269,523),[(245,517,275,534)]),
    (4,"213","incomplete_curve",(538,218,558,246),[(554,217,583,234)]),
    (4,"214","oval_and_curve",(487,268,520,333)),
    (4,"215","incomplete_curve",(634,277,657,339),[(609,294,638,312)]),
    (4,"216","divided_oval",(689,265,720,315)),
    (4,"217","line_and_dot",(648,354,668,384)),
    (0,"218","divided_oval",[(230,53),(270,53),(275,65),(273,79),(272,115),(231,116)]),
    (0,"219","curved_line",[(274,68),(434,68),(434,114),(275,114),(272,84)],[(345,77,379,96)]),
    (0,"220","boat_candidate",[(282,113),(570,113),(570,225),(398,230),(395,218),(334,218),(327,204),(282,184)],[(394,121,426,140)]),
    (0,"221","oval",[(340,217),(367,217),(367,270),(340,270)]),
    (0,"222","divided_oval",[(368,216),(393,216),(393,267),(368,267)]),
    (0,"unlabelled-A","unclassified_outline",[(338,270),(373,270),(373,319),(338,319)]),
    (0,"251","divided_oval",(152,290,183,352)),
    (0,"252","incomplete_curve",(190,290,222,330)),
    (0,"253","incomplete_curve",(222,299,245,330),[(235,299,265,317)]),
    (0,"254","divided_oval",[(209,405),(230,405),(233,456),(210,458)]),
    (0,"255","oval",(159,405,187,463)),
    (0,"256","divided_oval",(185,405,209,459)),
    (0,"257","fragmented_line",[(237,367),(250,368),(248,399),(237,412),(230,412)]),
    (0,"258","curved_line",[(241,401),(265,403),(265,450),(239,450),(239,416)]),
    (0,"259","dotted_curve",(287,419,323,449)),
    (0,"260","angular_mark",[(330,408),(340,408),(338,447),(378,448),(378,482),(311,482),(311,445)],[(343,448,379,469)]),
    (0,"261","incomplete_oval",(350,371,388,427)),
    (0,"262","oval",(420,384,469,442)),
    (0,"263","oval_with_dot",[(181,459),(189,449),(212,451),(219,462),(217,479),(209,496),(181,496)]),
    (0,"264","divided_oval",(229,457,255,503)),
    (0,"265","paired_ovals",[(268,480),(299,481),(303,504),(313,509),(313,552),(267,552)]),
    (0,"unlabelled-B","dot",(337,492,350,509)),
    (0,"266","incomplete_dotted_outline",[(400,511),(432,507),(433,555),(400,555)]),
    (0,"268","incomplete_outline",(234,591,266,622)),
    (0,"269-right","divided_oval",(323,561,354,604)),
    (0,"276","oval",(278,707,309,766)),
    (0,"277","oval",(308,670,346,730)),
    (1,"223","oval_with_dot",(186,230,227,300)),
    (1,"224","divided_oval",(231,247,268,301)),
    (1,"225","paired_ovals",(280,211,343,277)),
    (1,"226","divided_oval",(391,246,431,304)),
    (1,"227","incomplete_outline",[(52,338),(91,338),(91,359),(68,365),(68,383),(82,385),(82,406),(52,407)],[(68,363,96,385)]),
    (1,"228","radial_mark_candidate",[(99,345),(145,345),(149,365),(149,393),(97,393)]),
    (1,"229","divided_oval_and_line",[(150,327),(185,327),(188,385),(184,396),(168,419),(146,421),(146,387)]),
    (1,"230","nested_oval",(78,428,131,492)),
    (1,"231","oval",[(205,450),(227,450),(247,482),(247,503),(217,504),(205,482)]),
    (1,"232","oval_with_dots",[(235,434),(269,434),(273,497),(251,499),(243,478),(233,451)]),
    (1,"233","dotted_outline",(272,350,313,442)),
    (1,"234","quartered_oval",(510,227,572,293)),
    (1,"235","angular_mark",(511,311,539,335)),
    (1,"236","complex_outline",[(546,311),(578,311),(578,369),(571,390),(550,387),(543,375),(543,335)]),
    (1,"237","complex_outline",[(513,379),(544,375),(553,390),(569,396),(569,441),(565,458),(513,458)]),
    (1,"238","radial_mark",[(567,400),(591,400),(600,412),(600,435),(580,445),(569,439)]),
    (1,"239","divided_oval",(596,362,652,432)),
    (1,"240","radial_mark",(649,330,702,385)),
    (1,"241","ring",(653,294,675,317)),
    (1,"242","fragmented_mark",(615,245,633,263)),
    (1,"243","incomplete_curve",(653,257,679,292)),
    (1,"244","oval",(680,262,712,327)),
    (1,"245","fragmented_mark",(713,274,731,296)),
    (1,"246","incomplete_outline",(498,536,553,599)),
    (1,"247","paired_divided_ovals",(731,586,791,639),[(781,630,810,645)]),
    (1,"248","divided_oval",[(759,458),(820,458),(820,505),(812,520),(782,523),(765,510)]),
    (1,"249","angular_mark",[(781,519),(814,518),(834,513),(834,559),(781,561)],[(817,557,846,573)]),
    (2,"250","divided_outline",(459,55,521,135)),
    (1,"269-left","oval",(685,667,720,716)),
    (1,"270","paired_outlines",(632,753,693,821),[(606,803,636,820)]),
    (1,"271","paired_divided_ovals",(700,709,751,773)),
    (1,"272","divided_oval",[(754,710),(775,710),(784,727),(785,749),(754,750)]),
    (1,"273","divided_oval",[(777,697),(806,697),(807,737),(786,737)]),
    (1,"274","oval",(603,865,647,932)),
    (1,"275","paired_divided_ovals",(645,869,700,925)),
]

def polygon(region):
    if isinstance(region,tuple):
        x1,y1,x2,y2=region
        return [(x1,y1),(x2-1,y1),(x2-1,y2-1),(x1,y2-1)]
    return region

def extract(binary,origin,region,holes):
    ox,oy=origin
    points=np.asarray(polygon(region),np.int32)+[ox,oy]
    x,y,w,h=cv2.boundingRect(points.astype(np.int32))
    selection=np.zeros((h,w),np.uint8)
    cv2.fillPoly(selection,[(points-[x,y]).astype(np.int32)],255)
    for hole in holes:
        q=np.asarray(polygon(hole),np.int32)+[ox-x,oy-y]
        cv2.fillPoly(selection,[q],0)
    mask=binary[y:y+h,x:x+w]& (selection>0)
    count,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),8)
    mask=(stats[:,4]>=3)[labels] & mask
    ys,xs=np.nonzero(mask)
    assert len(xs),region
    xa,xb,ya,yb=xs.min(),xs.max()+1,ys.min(),ys.max()+1
    return x+int(xa),y+int(ya),mask[ya:yb,xa:xb]

def runs(mask,x,y):
    paths=[]
    for j,row in enumerate(mask):
        edges=np.flatnonzero(np.diff(np.r_[False,row,False]))
        for a,b in zip(edges[::2],edges[1::2]):
            paths.append(f"M{x+a} {y+j}h{b-a}v1h{a-b}Z")
    return " ".join(paths)

def svg(path,viewbox,items):
    root=ET.Element("svg",xmlns=NS,viewBox=" ".join(map(str,viewbox)),width=str(viewbox[2]),height=str(viewbox[3]))
    for item in items:
        node=ET.SubElement(root,"path",id=item["element_id"],d=item["d"],fill="black")
        ET.SubElement(node,"title").text=item["source_label"]
    ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)

def rendered(path):
    return np.asarray(Image.open(io.BytesIO(cairosvg.svg2png(url=str(path)))).convert("RGBA"))[:,:,3]>127

def main():
    with sqlite3.connect(ROOT/"data/catalog.sqlite3") as db:
        db.row_factory=sqlite3.Row
        record=dict(db.execute("select s.*,f.width_px,f.height_px from sources s join source_frames f using(source_id) where s.source_id=?",(SOURCE_ID,)).fetchone())
    raw=ROOT/"helleristninger"/record["raw_path"]
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==record["sha256"]
    source=Image.open(raw).convert("RGB")
    w,h=source.size
    assert (w,h)==(record["width_px"],record["height_px"])==(2073,2414)
    binary=np.asarray(source.convert("L"))<165
    folder=OUT/record["sha256"]
    folder.mkdir(parents=True,exist_ok=True)
    total=np.zeros((h,w),bool)
    owner=np.zeros((h,w),np.int16)
    items=[]
    contact_regions=[]
    overlap_pixels=0
    for crop,label,kind,region,*holes in REGIONS:
        x,y,mask=extract(binary,ORIGINS[crop],region,holes[0] if holes else [])
        bh,bw=mask.shape
        identifier="leirfall-iii-c-"+label
        area=owner[y:y+bh,x:x+bw]
        previous=area[mask & (area>0)]
        overlap_pixels+=len(previous)
        for n in np.unique(previous):
            contact_regions.append({"first":items[int(n)-1]["element_id"],"second":identifier,"overlap_pixels":int((previous==n).sum()),"status":"unresolved_source_contact"})
        area[mask]=len(items)+1
        total[y:y+bh,x:x+bw]|=mask
        item={"element_id":identifier,"source_label":label,"motif_class":kind,"review_status":"candidate","bbox":[x,y,bw,bh],"source_pixels":int(mask.sum()),"d":runs(mask,x,y)}
        items.append(item)
        target=folder/(identifier+".svg")
        svg(target,[x,y,bw,bh],[item])
        assert np.array_equal(rendered(target),mask),identifier
    target=folder/"partial-composition.svg"
    svg(target,[0,0,w,h],items)
    assert np.array_equal(rendered(target),total)
    overlay=source.copy()
    overlay.paste(Image.new("RGB",(w,h),(18,65,240)),(0,0),Image.fromarray(np.where(total,190,0).astype(np.uint8)))
    overlay.save(folder/"overlay.png")
    Image.fromarray(np.where(total,0,255).astype(np.uint8)).save(folder/"preview.png")
    manifest={k:record[k] for k in ("source_id","sha256","source_url","site","country","rights_holder","licence","licence_url")}
    manifest.update({"width_px":w,"height_px":h,"coordinate_system":"native_source_pixels","review_status":"candidate","scope":"selected lower and middle panel regions, not complete panel","geometry_method":"visually selected motif regions, grayscale threshold 165, exact pixel-run SVG; source numbering retained as metadata only","source_label_note":"The printed plate appears to use 269 twice. Left and right identifiers distinguish them; unlabelled marks are not assigned invented numbers.","interpretation_note":"Contact regions and source marks remain provisional. Source label is not a date or archaeological grouping.","raster_iou":1.0,"overlap_pixels":overlap_pixels,"unresolved_contacts":contact_regions,"elements":items})
    (folder/"scene.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({"source_id":SOURCE_ID,"elements":len(items),"source_pixels":int(total.sum()),"overlap_pixels":overlap_pixels,"individual_svg_checks":len(items),"composition_mask_iou":1.0,"folder":str(folder)}),flush=True)

if __name__=="__main__":
    main()
