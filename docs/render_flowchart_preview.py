from PIL import Image, ImageDraw, ImageFont

W, H = 1400, 2500
im = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(im)
font_path = r"C:\Windows\Fonts\arial.ttf"
bold_path = r"C:\Windows\Fonts\arialbd.ttf"
font = ImageFont.truetype(font_path, 24)
small = ImageFont.truetype(font_path, 20)
bold = ImageFont.truetype(bold_path, 32)
green, red, ink = "#159447", "#d73535", "#3f4650"

def center(text, box, f=font):
    lines = text.split("\n")
    y = (box[1] + box[3]) / 2 - (len(lines) * f.size * .55)
    for line in lines:
        b = d.textbbox((0, 0), line, font=f)
        d.text(((box[0] + box[2] - (b[2]-b[0]))/2, y), line, fill="#20242a", font=f)
        y += f.size + 6

def arrow(a, b, color=ink):
    d.line([a, b], fill=color, width=3)
    import math
    ang = math.atan2(b[1]-a[1], b[0]-a[0]); L=13
    pts=[b,(b[0]-L*math.cos(ang-.5),b[1]-L*math.sin(ang-.5)),(b[0]-L*math.cos(ang+.5),b[1]-L*math.sin(ang+.5))]
    d.polygon(pts, fill=color)

def rounded(box, text):
    d.rounded_rectangle(box, radius=28, outline=ink, width=3, fill="white"); center(text, box)

def rect(box, text):
    d.rectangle(box, outline=ink, width=3, fill="white"); center(text, box, small)

def diamond(cx, cy, w, h, text):
    pts=[(cx,cy-h//2),(cx+w//2,cy),(cx,cy+h//2),(cx-w//2,cy)]
    d.polygon(pts, outline=ink, fill="white"); d.line(pts+[pts[0]], fill=ink, width=3); center(text,(cx-w//2,cy-h//2,cx+w//2,cy+h//2),small)

def para(box, text):
    x1,y1,x2,y2=box; pts=[(x1+35,y1),(x2,y1),(x2-35,y2),(x1,y2)]
    d.polygon(pts, outline=ink, fill="white"); d.line(pts+[pts[0]], fill=ink, width=3); center(text,box,small)

d.text((700, 25), "Procedural Flowchart of the Smart Sleep Sentinel System", fill="black", font=bold, anchor="ma")
rounded((575,85,825,155), "START"); arrow((700,155),(700,195))
para((555,195,845,275), "Open Smart Sleep Sentinel"); arrow((700,275),(700,315))
rect((525,315,875,405), "Landing page\nSign in / Create account"); arrow((700,405),(700,445))
diamond(700,525,270,160,"Authenticated\naccount?")
arrow((565,525),(300,625),red); d.text((400,500),"No",fill=red,font=small)
rect((145,625,455,715),"Register / log in\nor recover password"); arrow((300,715),(300,760),ink); arrow((300,760),(700,605),ink)
arrow((835,525),(1110,625),green); d.text((895,500),"Yes",fill=green,font=small)
diamond(1110,700,270,160,"User role?")
arrow((975,700),(700,825),green); d.text((820,675),"Regular user",fill=green,font=small)
rect((520,825,880,925),"Onboarding\nBaseline + ESS/ISI + model questions"); arrow((700,925),(700,965))
diamond(700,1045,270,160,"Required setup\ncomplete?")
arrow((565,1045),(390,1150),red); d.text((465,1020),"No",fill=red,font=small)
rect((210,1150,570,1240),"Complete missing\nprofile or assessments"); arrow((390,1240),(390,1280)); arrow((390,1280),(700,1125))
arrow((835,1045),(1030,1150),green); d.text((875,1020),"Yes",fill=green,font=small)
rect((850,1150,1210,1240),"User dashboard\nand monitoring status"); arrow((1030,1240),(1030,1300)); arrow((1030,1300),(700,1300))
arrow((1245,700),(1260,825),green); d.text((1230,675),"Admin",fill=green,font=small)
rect((1135,825,1385,915),"Admin dashboard\nUsers + reports"); arrow((1260,915),(1260,985))
rect((1110,985,1410,1075),"Upload CSV/Excel\nor select saved diary"); arrow((1260,1075),(1030,1300))
rect((475,1300,925,1390),"Nightly check-in\nsleep, habits, symptoms, notes"); arrow((700,1390),(700,1430))
diamond(700,1510,300,170,"Valid entry and\nrequired inputs?")
arrow((550,1510),(340,1610),red); d.text((425,1485),"No",fill=red,font=small)
rect((150,1610,530,1700),"Show validation message\nsave corrected entry"); arrow((340,1700),(340,1740)); arrow((340,1740),(700,1595))
arrow((850,1510),(1030,1610),green); d.text((900,1485),"Yes",fill=green,font=small)
rect((850,1610,1210,1700),"Save daily log\ndatabase + workbook"); arrow((1030,1700),(700,1780))
diamond(700,1860,300,170,"14/30 valid logs\nand inputs ready?")
arrow((550,1860),(300,1960),red); d.text((420,1835),"No",fill=red,font=small)
rect((130,1960,470,2050),"Continue monitoring\nuntil milestone"); arrow((300,2050),(300,2090)); arrow((300,2090),(700,1945))
arrow((850,1860),(1030,1960),green); d.text((900,1835),"Yes",fill=green,font=small)
rect((850,1960,1210,2050),"Aggregate diary data\nand prepare 31 features"); arrow((1030,2050),(1030,2100))
rect((850,2100,1210,2190),"Validate encoded inputs\nand fitted preprocessing"); arrow((1030,2190),(1030,2240))
rect((800,2240,1260,2340),"Hybrid XGBoost + EBM\npredict class probabilities"); arrow((1030,2340),(1030,2380))
rect((800,2380,1260,2470),"Save prediction history\ndisplay results and reports")
d.text((700,2485), "Figure 1: System Flowchart of Smart Sleep Sentinel", fill="#555", font=small, anchor="ma")
im.save("Smart Sleep Sentinel/docs/system-flowchart.png")
