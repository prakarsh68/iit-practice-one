"""Build docs/Project_Explained.pdf - a plain-language explanation of the whole project.

Usage: python docs/build_explainer_pdf.py <screenshot_dir> [engine_schematic.png]
Screenshots expected in <screenshot_dir>: overview.png, sensors.png, rul.png, fleet.png, twin.png
"""
import json
import sys
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle, ListFlowable, ListItem)
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon

ROOT = Path(__file__).resolve().parents[1]
SHOTS = Path(sys.argv[1])
SCHEMATIC = Path(sys.argv[2]) if len(sys.argv) > 2 else None
OUT = ROOT / "docs" / "Project_Explained.pdf"

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
pdfmetrics.registerFont(TTFont("DV", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DV-B", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DVM", str(FONT_DIR / "DejaVuSansMono.ttf")))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV", boldItalic="DV-B")

INK = colors.HexColor("#191919")
INK2 = colors.HexColor("#555555")
ACCENT = colors.HexColor("#1b64be")
SOFT = colors.HexColor("#eef4fc")
RULE = colors.HexColor("#d9d9d9")
WARN = colors.HexColor("#fff6e0")

ss = {
    "title": ParagraphStyle("title", fontName="DV-B", fontSize=26, leading=32, textColor=INK, spaceAfter=10),
    "subtitle": ParagraphStyle("subtitle", fontName="DV", fontSize=13, leading=18, textColor=INK2, spaceAfter=6),
    "h1": ParagraphStyle("h1", keepWithNext=1, fontName="DV-B", fontSize=18, leading=23, textColor=ACCENT, spaceBefore=6, spaceAfter=8),
    "h2": ParagraphStyle("h2", keepWithNext=1, fontName="DV-B", fontSize=13, leading=17, textColor=INK, spaceBefore=10, spaceAfter=5),
    "h3": ParagraphStyle("h3", keepWithNext=1, fontName="DV-B", fontSize=11, leading=15, textColor=INK, spaceBefore=6, spaceAfter=3),
    "p": ParagraphStyle("p", fontName="DV", fontSize=10, leading=14.5, textColor=INK, spaceAfter=6),
    "small": ParagraphStyle("small", fontName="DV", fontSize=8.5, leading=11.5, textColor=INK2, spaceAfter=4),
    "cap": ParagraphStyle("cap", fontName="DV", fontSize=8.5, leading=11.5, textColor=INK2, alignment=TA_CENTER, spaceAfter=10),
    "cell": ParagraphStyle("cell", fontName="DV", fontSize=8.5, leading=11, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="DV-B", fontSize=8.5, leading=11, textColor=INK),
    "code": ParagraphStyle("code", fontName="DVM", fontSize=8, leading=10.5, textColor=INK, backColor=colors.HexColor("#f4f4f4"),
                           borderPadding=6, spaceBefore=4, spaceAfter=10),
    "box": ParagraphStyle("box", fontName="DV", fontSize=10, leading=14.5, textColor=INK),
}

story = []
W = A4[0] - 40 * mm   # usable width


def H1(t): story.append(Paragraph(t, ss["h1"]))
def H2(t): story.append(Paragraph(t, ss["h2"]))
def H3(t): story.append(Paragraph(t, ss["h3"]))
def P(t): story.append(Paragraph(t, ss["p"]))
def SMALL(t): story.append(Paragraph(t, ss["small"]))
def CODE(t): story.append(Paragraph(t.replace(" ", "&nbsp;").replace("\n", "<br/>"), ss["code"]))
def GAP(h=6): story.append(Spacer(1, h))


def BULLETS(items):
    story.append(ListFlowable([ListItem(Paragraph(i, ss["p"]), leftIndent=12, value="•") for i in items],
                              bulletType="bullet", start="•", leftIndent=14, bulletFontName="DV"))


def NUMBERED(items):
    story.append(ListFlowable([ListItem(Paragraph(i, ss["p"]), leftIndent=14) for i in items],
                              bulletType="1", leftIndent=16, bulletFontName="DV"))


def BOX(title, text, bg=SOFT):
    t = Table([[Paragraph(f"<b>{title}</b><br/>{text}", ss["box"])]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story.append(t)
    GAP(10)


def TABLE(rows, widths, header=True):
    data = [[Paragraph(str(c), ss["cellb"] if (header and i == 0) else ss["cell"]) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")))
    t.setStyle(TableStyle(style))
    story.append(t)
    GAP(10)


def IMG(path, caption, max_h=190 * mm, width=W, title=None):
    path = Path(path)
    if not path.exists():
        SMALL(f"[missing image: {path.name}]")
        return
    w, h = PILImage.open(path).size
    scale = min(width / w, max_h / h)
    head = [Paragraph(title, ss["h2"])] if title else []
    story.append(KeepTogether(head + [Image(str(path), w * scale, h * scale), Paragraph(caption, ss["cap"])]))


def flow_diagram(boxes, h=26 * mm):
    """Horizontal row of boxes joined by arrows."""
    n = len(boxes)
    gap = 7 * mm
    bw = (W - gap * (n - 1)) / n
    d = Drawing(W, h)
    for i, (title, sub) in enumerate(boxes):
        x = i * (bw + gap)
        d.add(Rect(x, 0, bw, h, fillColor=SOFT, strokeColor=ACCENT, strokeWidth=0.8, rx=4, ry=4))
        d.add(String(x + bw / 2, h - 9 * mm, title, fontName="DV-B", fontSize=8.5, textAnchor="middle", fillColor=INK))
        for j, line in enumerate(sub.split("\n")):
            d.add(String(x + bw / 2, h - 14 * mm - j * 3.6 * mm, line, fontName="DV", fontSize=7, textAnchor="middle", fillColor=INK2))
        if i < n - 1:
            ax = x + bw + 1
            d.add(Line(ax, h / 2, ax + gap - 3, h / 2, strokeColor=ACCENT, strokeWidth=1.2))
            d.add(Polygon([ax + gap - 2, h / 2, ax + gap - 5, h / 2 + 2, ax + gap - 5, h / 2 - 2], fillColor=ACCENT, strokeColor=ACCENT))
    story.append(d)
    GAP(12)


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("DV", 8)
    canvas.setFillColor(INK2)
    canvas.drawString(20 * mm, 12 * mm, "Turbofan Digital Twin: N-CMAPSS. Project explained in plain language")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


# ---------------------------------------------------------------------------
# Data used inside the document
# ---------------------------------------------------------------------------
data_dir = ROOT / "frontend" / "public" / "data"
index = json.loads((data_dir / "datasets.json").read_text())["datasets"]
s02 = json.loads((data_dir / "ds" / "DS02" / "summary.json").read_text())
mdl = json.loads((data_dir / "mdl.json").read_text())
m02 = s02["rul_models"]

# ===========================================================================
# COVER
# ===========================================================================
GAP(12 * mm)
story.append(Paragraph("Turbofan Digital Twin", ss["title"]))
story.append(Paragraph("Predicting when an aircraft engine will need maintenance: the whole project explained in plain language", ss["subtitle"]))
GAP(8)
story.append(Paragraph("Dataset: NASA N-CMAPSS (aircraft engine run-to-failure data)<br/>"
                       "Built with: Python (data analysis and machine learning), React (website), three.js (3D engine model)<br/>"
                       "Repository: prakarsh68/iit-practice-one, branch claude/eloquent-noether-h2icyb", ss["p"]))
GAP(14)
BOX("The project in one paragraph",
    "We took a large dataset from NASA that records sensor readings from simulated jet engines, flight after flight, "
    "until each engine wears out. We wrote a single <b>description file of the engine</b> (the MDL), which lists every part, "
    "every sensor and where each sensor sits. Using that file we <b>analysed the data</b>, trained <b>three computer models</b> "
    "that predict how many more flights each engine can safely do (its <b>Remaining Useful Life</b>, RUL), and built a "
    "<b>website</b> where you can explore the data, see the predictions and look at a <b>3D model of the engine</b> (the "
    "<b>digital twin</b>). The twin shows each sensor in its real position and turns the worn-out parts red.")
GAP(6)
H2("What is inside this document")
TABLE([
    ["Part", "What it covers"],
    ["1. The big idea", "What problem we are solving and why it matters"],
    ["2. Basic words", "Engine, sensor, flight cycle, RUL, digital twin, explained simply"],
    ["3. The dataset", "What NASA gave us, how the files are organised, what each column means"],
    ["4. How we got the data", "Downloading 15.7 GB directly from NASA"],
    ["5. The MDL", "The engine's description file: what it is and what is in it"],
    ["6. The engine and its sensors", "Every part of the engine and every sensor, in plain words"],
    ["7. Analysing the data", "Statistics, correlations, and the trick that reveals wear"],
    ["8. Predicting remaining life", "The three models (GBM, CNN, Ensemble) and how good they are"],
    ["9. All datasets", "Running the same engine description on every NASA file"],
    ["10. The website", "Every page and every React component, and what each is for"],
    ["11. Project files", "What each file in the project does and how they connect"],
    ["12. How to run it", "Step-by-step commands"],
    ["13. Limits and next steps", "What to keep in mind and what could come next"],
    ["14. Glossary", "All technical words in one place"],
], [0.32, 0.68])
story.append(PageBreak())

# ===========================================================================
# 1. BIG IDEA
# ===========================================================================
H1("1. The big idea")
P("A passenger jet engine is one of the most expensive and safety-critical machines in the world. Like a car, its parts "
  "slowly wear out each time it is used. Airlines want to know <b>in advance</b> when an engine will need repair so that they can:")
BULLETS([
    "<b>Avoid failures</b>: an engine problem in the air is dangerous.",
    "<b>Avoid wasted money</b>: replacing parts too early throws away useful life; too late is unsafe.",
    "<b>Plan ahead</b>: book the workshop, order spare parts and swap aircraft before the engine is due.",
])
P("Modern engines have many sensors that measure temperatures, pressures, speeds and fuel flow every second. "
  "The question we answer is:")
BOX("The question", "Given the sensor readings of an engine up to today, <b>how many more flights can it do before it fails?</b> "
    "This number is called the <b>Remaining Useful Life (RUL)</b>.")
P("This approach is called <b>predictive maintenance</b> or <b>prognostics</b>: you fix the engine shortly before it would "
  "fail, not on a fixed calendar and not after it breaks.")
H2("What we built today, step by step")
NUMBERED([
    "<b>Understood the dataset</b>: read NASA's paper and example notebook, and worked out what every file and column means.",
    "<b>Downloaded the full data</b> (15.7 GB) directly from NASA into our cloud workspace.",
    "<b>Wrote the MDL</b> (Machine Description Language) file: one structured text file that describes the engine, its parts, "
    "its sensors, where they sit in 3D, and how it can fail.",
    "<b>Analysed the data</b>: statistics for every signal, how signals relate to each other, and which sensors reveal wear.",
    "<b>Built three RUL prediction models</b> (GBM, CNN and an Ensemble of the two) and measured how accurate they are on engines they had never seen.",
    "<b>Ran everything on the NASA dataset files</b> using the same single MDL (9 of 10; NASA's DS08d file is damaged).",
    "<b>Built a website</b> with React: an overview, sensor explorer, RUL page, a 3D <b>engine twin</b> and a 3D <b>fleet twin</b>.",
    "<b>Tested everything</b> in a real browser, fixed the problems we found, and pushed the code to GitHub.",
])
flow_diagram([
    ("NASA data", "10 HDF5 files\n~29 GB, 1 reading/s"),
    ("MDL file", "engine parts, sensors,\npositions, failure modes"),
    ("Python pipeline", "analysis + baseline\n+ GBM + CNN models"),
    ("JSON results", "small files the\nwebsite can read"),
    ("React website", "charts, tables,\n3D digital twin"),
])
P("The picture above is the whole project in one line: raw data goes in on the left; the MDL tells the Python code what each "
  "signal means; Python produces small result files; the website turns those into pictures you can explore.")
story.append(PageBreak())

# ===========================================================================
# 2. BASIC WORDS
# ===========================================================================
H1("2. Basic words you need")
TABLE([
    ["Word", "Simple meaning"],
    ["Turbofan engine", "The type of jet engine on most passenger planes. A big fan at the front pushes most of the air around the engine "
                        "(this gives most of the thrust); a smaller 'core' in the middle compresses air, burns fuel in it and uses the hot gas to spin turbines."],
    ["Component", "One part of the engine, e.g. the fan, a compressor, the combustor or a turbine."],
    ["Sensor", "A small device that measures something, e.g. a thermometer for temperature or a pressure probe."],
    ["Virtual sensor", "A value the simulation computes but which a real engine could not easily measure (e.g. the temperature inside the flame). "
                       "We show these but never use them for predictions, to stay realistic."],
    ["Flight cycle", "One complete flight: take-off, climb, cruise, descent. Engine life is counted in flight cycles."],
    ["Run-to-failure", "Data recorded from a brand-new (or used) engine all the way until it wears out."],
    ["Degradation", "Wear. Parts slowly lose efficiency, so the engine has to work harder (hotter, more fuel) for the same thrust."],
    ["RUL", "Remaining Useful Life: how many more flight cycles the engine can do before it reaches its end of life."],
    ["End of life (EOL)", "The flight cycle at which the engine is considered failed."],
    ["Health index", "A score from 100 % (as new) to 0 % (end of life)."],
    ["Model (machine learning)", "A computer program that learns a pattern from examples and then makes predictions on new cases."],
    ["Training / test engines", "We teach models on 'training' (development) engines, then check them on 'test' engines they have never seen. "
                                "This is like studying past exam papers and then sitting a new exam."],
    ["Digital twin", "A virtual copy of a real machine that shows its current state using its data, here a 3D engine whose parts change colour as they wear."],
    ["MDL", "Machine Description Language: our structured file that describes the machine once, so every other part of the project can read it."],
], [0.25, 0.75])
story.append(PageBreak())

# ===========================================================================
# 3. DATASET
# ===========================================================================
H1("3. The dataset: what NASA gave us")
P("The dataset is called <b>N-CMAPSS</b>. It was created by NASA and ETH Zurich (paper by Arias Chao, Kulkarni, Goebel and Fink). "
  "NASA has a detailed engine simulator called <b>C-MAPSS</b> that behaves like a real large commercial jet engine "
  "(about 90,000 lbf of thrust, the class used on big twin-engine airliners).")
P("They took <b>real flight recordings</b> from a commercial aircraft (altitude, speed, throttle, outside temperature) and fed "
  "them into the simulator. While the simulated engines flew these real routes, they slowly made some engine parts wear out, "
  "flight after flight, until the engine reached end of life. The simulator wrote down every sensor value <b>once per second</b>.")
BOX("Why simulated data?", "Real airlines rarely let an engine run until it fails, and real failure data is secret. A high-quality simulator "
    "lets researchers create complete life histories with a known 'true answer' (the exact RUL), so prediction methods can be tested fairly.")
if SCHEMATIC and SCHEMATIC.exists():
    IMG(SCHEMATIC, "Figure: schematic of the C-MAPSS engine with its station numbers (from the N-CMAPSS paper). Air flows left to right: "
                   "fan, LPC, HPC, combustor (red), HPT, LPT.", max_h=70 * mm)
H2("3.1 The files")
P("The data comes as <b>10 files</b> in HDF5 format (<b>.h5</b>, a file type designed for very large tables of numbers). "
  "Each file is a separate 'experiment' (DS01 to DS08d) with its own small fleet of engines and its own type of wear. "
  "Together they are about 29 GB. The main file we started with, and the one NASA's paper describes, is <b>DS02</b>.")
H2("3.2 What is inside one file (DS02 example)")
TABLE([
    ["Fact", "DS02 value"],
    ["Engines", "9 engines (units 2, 5, 10, 11, 14, 15, 16, 18, 20)"],
    ["Training engines", "6 (units 2, 5, 10, 16, 18, 20), used to teach the models"],
    ["Test engines", "3 (units 11, 14, 15), used only to check the models"],
    ["Readings", f"{s02['rows']:,} rows, one per second of flight"],
    ["Flights", "648 complete flights in total"],
    ["Engine life", "59 to 89 flights depending on the engine"],
    ["Flight lengths", "Class 1 = short (1 to 3 h), class 2 = medium (3 to 5 h), class 3 = long (5 to 7 h)"],
], [0.3, 0.7])
H2("3.3 The six groups of columns")
P("Each row (one second of flight) has columns in six groups. Every group is stored twice: once for training engines "
  "(name ends in <b>_dev</b>) and once for test engines (ends in <b>_test</b>).")
TABLE([
    ["Group", "Columns", "In plain words"],
    ["W", "alt, Mach, TRA, T2", "<b>Flight conditions</b>: altitude, speed (as a fraction of the speed of sound), throttle lever position, air temperature at the engine inlet. These describe <i>what the pilot and the weather are doing</i>."],
    ["X_s", "T24, T30, T48, T50, P15, P2, P21, P24, Ps30, P40, P50, Nf, Nc, Wf", "<b>14 real sensors</b>: temperatures (T), pressures (P), fan and core rotation speeds (Nf, Nc) and fuel flow (Wf). These would exist on a real engine."],
    ["X_v", "T40, P30, P45, W21 ... SmHPC, phi", "<b>14 virtual sensors</b>: values only the simulator knows (e.g. flame temperature, air flows, stall margins)."],
    ["T", "fan_eff_mod ... LPT_flow_mod", "<b>10 hidden health values</b>: how much each part has worn (0 = like new, more negative = more worn). This is the 'answer key' of the wear; a real engine would not tell you this."],
    ["Y", "RUL", "<b>The answer</b>: remaining useful life in flights for that row."],
    ["A", "unit, cycle, Fc, hs", "<b>Labels</b>: which engine, which flight number, flight class (short/medium/long), and health state (1 = normal wear, 0 = fast 'abnormal' wear)."],
], [0.1, 0.28, 0.62])
H2("3.4 How the engines wear out")
P("Each engine starts with a slightly different health (no two engines are identical). For the first part of its life the wear is "
  "slow and steady (<b>normal degradation</b>). At some point, called <b>t<sub>s</sub></b>, wear speeds up (<b>abnormal degradation</b>) "
  "until the engine reaches end of life. In DS02 there are two ways to fail (<b>failure modes</b>):")
TABLE([
    ["Failure mode", "Which part wears", "Engines"],
    ["FM1", "High-pressure turbine (HPT) loses efficiency", "2, 5, 10"],
    ["FM2", "HPT loses efficiency, and the low-pressure turbine (LPT) loses efficiency and flow capacity", "11, 14, 15, 16, 18, 20"],
], [0.18, 0.62, 0.2])
SMALL("A detail we found: the paper's sensor table lists 13 physical sensors, but the file actually has 14 (P2, the fan inlet pressure, is "
      "missing from the paper's table). Our MDL includes all 14.")
story.append(PageBreak())

# ===========================================================================
# 4. GETTING THE DATA
# ===========================================================================
H1("4. How we got the data")
P("The .h5 files were too big to upload into the chat (the limit is 30 MB; one file is 2 to 4 GB). Instead of uploading, we "
  "<b>downloaded the official NASA archive (15.7 GB)</b> directly into our cloud workspace from NASA's public data repository. "
  "It contained exactly the same 10 files that were in the 'archive (10)' folder on the laptop, plus the paper and example notebook.")
BULLETS([
    "We unpacked one dataset file at a time (each 2.4 to 3.7 GB) to save disk space, processed it, then deleted it.",
    "We read the files with the Python library <b>h5py</b> and turned them into tables with <b>pandas</b>.",
    "We checked that every column in the file matched the MDL: all 47 signals matched exactly.",
])
BOX("Why the website does not need the big files",
    "The Python code reduces gigabytes of raw data into small summary files (JSON, about 5 MB per dataset) that are saved in the project. "
    "The website only reads these small files, so anyone can run the website without downloading the 29 GB of raw data.")

# ===========================================================================
# 5. MDL
# ===========================================================================
H1("5. The MDL (Machine Description Language)")
P("The MDL is a single text file, <b>mdl/turbofan_ncmapss.mdl.yaml</b>, written in YAML (a simple, human-readable format of "
  "'name: value' lines). Think of it as the engine's <b>identity card and blueprint combined</b>. It describes the machine "
  "<b>once</b>, and every other part of the project reads it instead of hard-coding facts.")
BOX("Why this matters", "Without an MDL, facts like 'T48 is the turbine exit temperature, measured in degrees Rankine, located at station 48' would be "
    "copied into the Python code, the charts and the 3D model separately, and could drift apart. With the MDL there is one source of truth. "
    "Want to add a sensor or move it in the 3D model? Change one line in the MDL.")
H2("5.1 What sections the MDL has")
TABLE([
    ["Section", "What it describes", "Who uses it"],
    ["machine", "Name, type (two-spool high-bypass turbofan), thrust class, the altitude and speed range it can fly in, sampling rate", "Overview page"],
    ["datasets", "The list of all 10 NASA files (DS01 ... DS08d)", "Batch script"],
    ["units_of_measure", "What R, psia, pps, rpm etc. mean", "People reading the file"],
    ["shafts", "The two rotating shafts: low-pressure (fan + LPC + LPT, speed Nf) and high-pressure (HPC + HPT, speed Nc)", "3D twin (spinning parts)"],
    ["stations", "The numbered measuring points along the engine (2, 21, 15, 24, 25, 30, 40, 45, 48, 50, 90) and their position", "3D twin"],
    ["components", "Each engine part: name, type, which shaft drives it, its size and position in metres, number of blades or stages, and which health values affect it", "3D twin, failure modes"],
    ["signals", "All 47 signals: symbol, description, units, role (flight condition, real sensor, virtual sensor, health value, label), "
                "where to find it in the .h5 file, and where the sensor sits in 3D (component, station, distance along the engine, distance from the centre, angle around it)",
     "Everything: Python and website"],
    ["failure_mode_catalog", "What wear of each component looks like (e.g. HPT wear: T48 up, T50 up, fuel flow up, core speed down)", "Failure mode detection"],
    ["flight_classes", "Short / medium / long-haul definitions", "Overview"],
    ["prognostics", "What we predict (RUL in flights), which inputs are allowed (flight conditions + real sensors) and forbidden (health values, virtual sensors), and how we score predictions", "Model rules"],
], [0.2, 0.55, 0.25])
H2("5.2 A small piece of the MDL")
CODE("""- symbol: T48
  role: measured
  quantity: temperature
  description: Total temperature at HPT outlet (EGT)
  units: R
  source: { group: X_s, var: T48 }
  placement: { component: hpt, station: "48", x: 2.92, r: 0.66, theta: 30,
               kind: EGT thermocouple harness }""")
P("In words: <i>'T48 is a real temperature sensor at the high-pressure-turbine exit. Its values are in the X_s group of the file, "
  "column T48. In 3D it sits 2.92 m behind the fan, 0.66 m from the centre line, 30 degrees round from the top, and it is a "
  "thermocouple harness.'</i> The Python code uses <b>source</b> to read the data; the 3D twin uses <b>placement</b> to draw the sensor.")
SMALL("Note on geometry: NASA does not publish the real dimensions of the simulated engine, so the sizes in the MDL are representative "
      "values for an engine of this class. The order of parts and the sensor positions follow the official C-MAPSS station numbering.")
H2("5.3 One MDL for all datasets")
P("All 10 NASA files simulate the <b>same engine</b>; they differ only in which engines are in the fleet, which routes they fly and which parts wear. "
  "So we use one MDL for all of them. The failure modes of each file are <b>worked out automatically</b> from the data: the code checks which "
  "hidden health values change over each engine's life, groups engines with the same pattern, and names the mode using the MDL's catalogue "
  "(e.g. 'HPT eff + LPT eff &amp; flow degradation').")
story.append(PageBreak())

# ===========================================================================
# 6. ENGINE AND SENSORS
# ===========================================================================
H1("6. The engine and its sensors")
P("Air enters at the front and travels to the back. Here is what happens at each part (all described in the MDL):")
TABLE([
    ["Part (MDL id)", "What it does, simply"],
    ["Inlet / nacelle (inlet, nacelle)", "The front opening and outer casing that guide air in smoothly."],
    ["Fan (fan)", "The big front fan with 22 blades. Most air it pushes goes around the core through the bypass duct and makes most of the thrust."],
    ["Bypass duct (bypass_duct)", "The ring-shaped channel between the core and the outer casing that carries the fan air."],
    ["Low-pressure compressor (lpc)", "Also called the booster. First squeezes the air going into the core."],
    ["High-pressure compressor (hpc)", "Squeezes the air a lot more (10 stages). Also bleeds off some air to cool the turbine."],
    ["Combustor (combustor)", "Fuel is sprayed in and burned; the gas becomes very hot."],
    ["High-pressure turbine (hpt)", "The hot gas spins it; it drives the HPC through the high-pressure shaft. This is the part that wears in every DS02 engine."],
    ["Low-pressure turbine (lpt)", "Extracts more energy; drives the fan and LPC through the low-pressure shaft."],
    ["Core nozzle (core_nozzle)", "The exhaust exit at the back."],
    ["LP shaft / HP shaft", "The two shafts. The LP shaft (speed Nf) links fan + LPC + LPT; the HP shaft (speed Nc) links HPC + HPT."],
], [0.32, 0.68])
H2("6.1 The 14 real sensors")
sig_rows = [["Symbol", "What it measures", "Unit", "Where (component, station)"]]
for s in mdl["signals"]:
    if s["role"] == "measured":
        pl = s.get("placement", {})
        sig_rows.append([s["symbol"], s["description"], s["units"], f"{pl.get('component', '')}{', station ' + pl['station'] if pl.get('station') else ''}"])
TABLE(sig_rows, [0.12, 0.48, 0.1, 0.3])
SMALL("Units: R = degrees Rankine (Fahrenheit-based absolute temperature; Kelvin = R x 5/9), psia = pounds per square inch absolute, "
      "rpm = revolutions per minute, pps = pounds of fuel per second.")
P("There are also <b>4 flight-condition signals</b> (altitude, Mach, throttle, inlet temperature T2), <b>14 virtual sensors</b>, "
  "<b>10 hidden health values</b> and <b>4 labels</b>, 47 signals in total (plus the RUL answer).")
story.append(PageBreak())

# ===========================================================================
# 7. ANALYSIS
# ===========================================================================
H1("7. Analysing the data")
H2("7.1 Basic statistics")
P("For every signal we calculated the <b>average, spread (standard deviation), minimum, median, maximum and the 1st/99th percentiles</b> "
  "over all readings. This tells us the normal operating range of each sensor. The 3D twin uses the 1 to 99 % range to colour sensors: "
  "dark blue means low in its normal range, amber means high.")
H2("7.2 Correlations")
P("A <b>correlation</b> is a number from -1 to +1 that says how strongly two signals move together. +1 means they always rise together, "
  "-1 means one rises when the other falls, 0 means no relationship. We calculated it for every pair of flight-condition and sensor signals "
  "and show it as a coloured grid (blue = negative, grey = none, red = positive). For example, pressures fall as altitude rises, so they are "
  "strongly negatively correlated with altitude.")
H2("7.3 The key trick: the 'healthy baseline' and residuals")
P("The biggest difficulty is that sensor values change much more because of <b>how the plane is flying</b> than because of wear. "
  "Exhaust temperature is higher at full throttle in a climb than at cruise, by far more than the change caused by wear. "
  "If you just plot the average temperature per flight, it jumps around depending on the route and you cannot see the wear.")
BOX("Everyday analogy", "Your heart rate is high when you run and low when you sit, so a single number tells you little. A doctor compares your heart "
    "rate with <b>what it should be for what you are doing</b>. If it is 20 beats higher than expected while walking, that is the signal.")
P("We did exactly this:")
NUMBERED([
    "<b>Learn what 'healthy' looks like.</b> Using only the first 10 flights of the training engines (when they are still nearly new), we trained one small "
    "model per sensor that predicts the sensor value from the flight conditions (altitude, speed, throttle, inlet temperature). These models are "
    "very accurate (R<super>2</super> of about 0.999; 1.0 would be perfect).",
    "<b>Compare reality with expectation.</b> For every second of every flight: <b>residual = (measured value - expected healthy value) / normal spread</b>. "
    "A residual of 0 means 'as healthy'; +5 means five standard units hotter than a healthy engine would be in the same conditions.",
    "<b>Average per flight and smooth.</b> We average the residuals over each flight and smooth them over the last few flights, using only past flights.",
])
P("Now the wear shows clearly: in the Sensors page, the raw exhaust-temperature chart is a noisy zig-zag, but the residual chart is flat at first and then "
  "climbs steadily after wear speeds up (t<sub>s</sub>), which is exactly what we want the models to see.")
H2("7.4 Which sensors reveal the wear")
P("We measured how strongly each sensor's residual follows the true hidden wear values. In DS02 the strongest signals are:")
sens = s02["sensitivity"]
top = sorted(sens.items(), key=lambda kv: -max(abs(v or 0) for v in kv[1].values()))[:6]
TABLE([["Sensor", "Correlation with HPT wear", "Correlation with LPT efficiency wear", "Meaning"]] +
      [[k, f"{v.get('HPT_eff_mod', 0):+.2f}", f"{v.get('LPT_eff_mod', 0):+.2f}",
        {"Nc": "Core speed drops as the HPT wears", "T24": "LPC exit temperature rises", "T48": "Turbine exit temperature (EGT) rises",
         "T50": "LPT exit temperature rises", "Wf": "More fuel is needed", "P50": "LPT exit pressure shifts", "P24": "LPC exit pressure changes",
         "T30": "HPC exit temperature changes", "P40": "Combustor pressure changes", "Ps30": "HPC exit pressure changes"}.get(k, "")]
       for k, v in top], [0.14, 0.24, 0.3, 0.32])
SMALL("Negative numbers here mean 'the sensor goes up as the part wears', because the hidden wear values become more negative with wear. "
      "This matches the textbook symptoms written in the MDL's failure-mode catalogue: hotter exhaust, more fuel, lower core speed.")
story.append(PageBreak())

# ===========================================================================
# 8. MODELS
# ===========================================================================
H1("8. Predicting the remaining life (RUL)")
P("We built three models. All three only use information a real engine would have: the 4 flight conditions and the 14 real sensors. "
  "They <b>never</b> see the hidden health values, the virtual sensors or the normal/abnormal label. They learn only from the training engines and are "
  "checked on test engines they have never seen.")
H2("8.1 Model 1: GBM (gradient boosting on residuals)")
P("<b>Gradient boosting</b> builds hundreds of small decision trees, each one a list of yes/no questions such as 'is the smoothed T50 residual above 3.2?'. "
  "Each new tree fixes the mistakes of the previous ones. Its inputs are the per-flight residuals described above, their smoothed versions, the "
  "flight number and total hours flown. It is fast and easy to interpret: it can tell us which inputs matter most (in DS02 these are the T50 and T48 exhaust temperatures).")
H2("8.2 Model 2: CNN (deep learning on raw sensor data)")
P("A <b>Convolutional Neural Network (CNN)</b> is a deep-learning model that looks for patterns in sequences, a bit like how image-recognition "
  "software finds edges and shapes. We give it the <b>raw</b> sensor data with no hand-made residuals:")
BULLETS([
    "The 1-per-second data is thinned to 1 reading every 10 seconds (it changes slowly, so little is lost).",
    "We cut each flight into <b>windows of 10 minutes</b> (60 readings x 18 channels: 4 flight conditions + 14 sensors).",
    "The CNN reads each window and outputs the RUL. About 100,000 windows were used for training on DS02.",
    "To choose how long to train, one training engine is held back as a 'practice exam'; we stop at the round (epoch) where it scores best.",
    "We train <b>3 copies</b> with different random starts and average them, which makes predictions more stable.",
    "The prediction for a whole flight is the median of its windows' predictions.",
])
P("The CNN learns by itself how sensors should relate to flight conditions, so it effectively discovers the 'healthy baseline' idea on its own.")
H2("8.3 Model 3: Ensemble")
P("The <b>Ensemble</b> is simply the average of the GBM and CNN predictions. The two models make different kinds of mistakes, so averaging often "
  "cancels some of them out. The website shows the Ensemble by default.")
H2("8.4 How sure is each prediction? (the 80 % band)")
P("Every prediction comes with a range, e.g. '20 flights (range 14 to 27)'. We set the width of the range by looking at how wrong the model was on "
  "engines it did not train on (a method called <b>conformal prediction</b>). The range is meant to contain the true answer about 80 % of the time; "
  "we check this on the test engines ('coverage').")
H2("8.5 How we score the models")
TABLE([
    ["Score", "Meaning", "Better is"],
    ["RMSE per cycle", "Typical size of the error in flights, with every flight counted equally. RMSE punishes big mistakes more than small ones.", "Lower"],
    ["RMSE per sample", "Same, but long flights count more (one count per second). This is the score used in NASA's paper.", "Lower"],
    ["MAE", "Average size of the error, in flights.", "Lower"],
    ["NASA score", "Punishes predicting too late (saying the engine has more life than it does) more than predicting too early, because late is dangerous.", "Lower"],
    ["Coverage", "How often the true RUL fell inside the 80 % range.", "Close to 80 % or a bit above"],
], [0.2, 0.62, 0.18])
H2("8.6 Results on DS02 (test engines 11, 14 and 15)")
lbl = {"gbm": "GBM (residuals)", "cnn": "CNN (raw data)", "ens": "Ensemble (GBM + CNN)"}
TABLE([["Model", "RMSE per cycle", "RMSE per sample", "MAE", "NASA score per sample"]] +
      [[lbl[k], f"{v['test']['rmse_cycle']:.2f}", f"{v['test']['rmse_sample']:.2f}", f"{v['test']['mae_cycle']:.2f}", f"{v['test']['nasa_score_sample_mean']:.3f}"]
       for k, v in m02.items()], [0.3, 0.17, 0.17, 0.14, 0.22])
P(f"In plain words: on engines it had never seen, the Ensemble's predictions are typically off by about <b>{m02['ens']['test']['rmse_cycle']:.1f} flights</b>, "
  f"out of lives of 59 to 76 flights. The CNN on raw data does best on the paper's per-sample score ({m02['cnn']['test']['rmse_sample']:.2f}). "
  "Errors are biggest early in life (when there is little sign of wear yet) and become small near the end of life, which is when "
  "accuracy matters most for maintenance decisions.")
story.append(PageBreak())

# ===========================================================================
# 9. ALL DATASETS
# ===========================================================================
H1("9. Running all datasets with the same MDL")
P("After DS02 we ran the identical pipeline on the other NASA files, one at a time: unpack, analyse, train all three models, save results, delete the raw "
  "file. Each dataset takes about 8 to 10 minutes. The table shows the results available when this document was generated (RMSE per cycle / per sample, in flights):")
rows = [["Dataset", "Engines", "Rows", "Failure modes (derived from data)", "GBM", "CNN", "Ensemble"]]
for d in index:
    f = lambda k: f"{d['rmse_cycle'][k]:.2f} / {d['rmse_sample'][k]:.2f}" if k in d["rmse_cycle"] else "-"
    rows.append([d["id"], d["units"], f"{d['rows'] / 1e6:.2f} M", "<br/>".join(d["failure_modes"]), f("gbm"), f("cnn"), f("ens")])
TABLE(rows, [0.1, 0.1, 0.11, 0.28, 0.135, 0.135, 0.14])
done = {d["id"] for d in index}
remaining = [x["id"] for x in mdl["datasets"]["files"] if x["id"] not in done]
if "DS08d" in remaining:
    remaining.remove("DS08d")
    BOX("Why DS08d is missing",
        "The DS08d file in NASA's official archive is damaged: it is 32 bytes shorter than its own header says, and its internal table of "
        "contents is broken, so no HDF5 reader can open it (the archive's checksum matches, so the damage is in NASA's original file, not "
        "in our download). Padding the missing bytes did not help. We therefore report 9 of the 10 datasets.", bg=WARN)
if remaining:
    SMALL("Still processing when this PDF was made: " + ", ".join(remaining) + ". Re-run this script to update the table.")
P("<b>What the table tells us.</b> No single model wins everywhere. The CNN on raw data is strong when one or two components wear "
  "(e.g. DS02), the GBM on residuals is strongest when every component wears at once (DS08a, DS08c) or on the LPT-only dataset (DS07), "
  "and the Ensemble is usually best or close to best, which is why the website shows it by default. Typical errors are 4 to 11 flights "
  "for engines that live 50 to 95 flights.")

# ===========================================================================
# 10. WEBSITE
# ===========================================================================
story.append(PageBreak())
H1("10. The website and its components")
H2("10.1 Technologies used")
TABLE([
    ["Technology", "What it is", "What we use it for"],
    ["React", "A popular JavaScript library for building websites out of reusable pieces called <b>components</b>.", "The whole website: every page and panel is a component."],
    ["Vite", "A fast tool that runs the website on your computer during development (npm run dev) and packages it for publishing (npm run build).", "Running and building the site."],
    ["three.js", "A library for drawing 3D graphics in the web browser (using the graphics card through WebGL).", "The 3D engine and fleet twins."],
    ["@react-three/fiber", "Lets us write three.js 3D scenes as React components.", "Engine parts, sensors and shafts as components."],
    ["@react-three/drei", "Ready-made helpers for 3D: mouse orbit controls, labels floating in 3D, an axis gizmo.", "Rotating/zooming the view, sensor name tags."],
    ["Recharts", "A React charting library.", "All line charts and bar charts with hover tooltips."],
    ["JSON files", "Plain text files with data, produced by the Python pipeline.", "The website's data source (no server or database needed)."],
], [0.2, 0.45, 0.35])
H2("10.2 The top bar")
P("At the top of every page: the <b>machine name</b> (read from the MDL), the <b>Dataset selector</b> (switch between DS01, DS02, ...; every page reloads with "
  "that dataset's engines and results) and the <b>five tabs</b>: Overview, Sensors &amp; statistics, RUL &amp; health, Fleet twin, Engine twin.")

IMG(SHOTS / "overview.png", "Overview page (DS02).", max_h=110 * mm, title="10.3 Page 1: Overview")
BULLETS([
    "<b>Four summary tiles</b>: number of readings, number of engines (training/test), number of signals in the MDL, and the best model's test error.",
    "<b>Machine card</b>: facts about the engine straight from the MDL (type, thrust, altitude and speed range, parts, shafts, file name).",
    "<b>Failure modes card</b>: the failure modes found in this dataset, which engines have them, which hidden health values change, and the expected symptoms from the MDL catalogue.",
    "<b>Fleet table</b>: one row per engine with training/test, readings, flight hours, life length (EOL), when fast wear started (t<sub>s</sub>), average flight length, flight class, failure mode and test error.",
    "<b>All datasets, one MDL</b>: compares every processed dataset and all three models; the best model for each dataset is in bold.",
])
IMG(SHOTS / "sensors.png", "Sensors & statistics page. Left: raw per-flight average of T48. Right: residual compared with the healthy baseline, which shows the wear clearly.", max_h=110 * mm, title="10.4 Page 2: Sensors & statistics")
BULLETS([
    "<b>Signal trend</b>: choose an engine and any signal. The left chart shows the per-flight average over the engine's life; the right chart shows the residual "
    "(per flight in light blue and smoothed in orange). The dashed line marks t<sub>s</sub>, when fast wear began.",
    "<b>Signal statistics table</b>: mean, spread, minimum, median and maximum of every signal, with its role and units from the MDL. Click a row to plot it.",
    "<b>Correlation matrix</b>: the coloured grid of how signals move together; hover a cell to see the exact value.",
    "<b>Healthy-baseline table</b>: how accurate each sensor's 'healthy' model is (R<super>2</super>), its normal spread, and how strongly its residual follows each type of wear.",
])
IMG(SHOTS / "rul.png", "RUL & health page: predicted vs true remaining life for test engine 11, and the true hidden wear values.", max_h=110 * mm, title="10.5 Page 3: RUL & health")
BULLETS([
    "<b>Controls</b>: choose the <b>model</b> (GBM, CNN or Ensemble), the <b>engine</b> and the <b>current flight</b> (slider).",
    "<b>Four tiles</b> for the chosen flight: predicted RUL with its 80 % range, true RUL and the error, health index (predicted and true), and a "
    "<b>status badge</b>: Healthy (more than 30 flights left), Plan maintenance (15 to 30), Maintenance due (5 to 15), Critical (5 or fewer). Each status has an icon as well as a colour.",
    "<b>RUL chart</b>: blue = prediction, shaded = 80 % range, dashed grey = true answer. The closer blue is to dashed, the better.",
    "<b>Ground-truth degradation chart</b>: the hidden wear values from the simulator, for comparison only (the models never see them).",
    "<b>Model comparison table</b>: all scores for all three models side by side; click a row to switch model.",
    "<b>RMSE per engine</b> bar chart, <b>CNN training curve</b> (training error and practice-exam error per round, with the chosen round marked), and "
    "<b>what drives the GBM</b> (which inputs matter most).",
])
IMG(SHOTS / "fleet.png", "Fleet twin: all 9 DS02 engines in one 3D scene at flight 45. Red shows where each engine is actually worn; the right panel ranks engines by urgency.", max_h=115 * mm, title="10.6 Page 4: Fleet twin")
BULLETS([
    "<b>One 3D scene with every engine of the dataset</b>, all built from the same MDL. Engines are grey when healthy; each part turns progressively "
    "<b>red</b> as its true wear grows (relative to the most worn engine in the dataset).",
    "<b>Tag above each engine</b>: engine number, training/test, failure mode, current flight, predicted RUL (true RUL in brackets) and a status symbol.",
    "<b>Time control</b> at the bottom: a Play button and slider. Two modes: <b>Same flight cycle</b> (all engines at flight N; engines past their life show 'Failed') "
    "or <b>Same fraction of life</b> (every engine at, say, 70 % of its own life, which makes the engines easy to compare).",
    "<b>Maintenance priority table</b>: engines sorted by predicted RUL, most urgent first, the way a maintenance planner would use it.",
    "<b>Selected engine card</b>: details plus an <b>Open in engine twin</b> button that jumps to the detailed 3D view of that engine.",
    "You can rotate (drag), zoom (scroll) and pan (right-drag) the 3D view.",
])
IMG(SHOTS / "twin.png", "Engine twin: one engine in 3D with every sensor at its MDL position and labelled. The worn turbines are tinted red; the right panel shows details of the clicked part.", max_h=115 * mm, title="10.7 Page 5: Engine twin")
BULLETS([
    "<b>The 3D engine</b>: inlet, fan with 22 blades, bypass duct, LPC, HPC, combustor, HPT, LPT, nozzle and both shafts, all drawn from the MDL geometry. "
    "Outer casings are see-through so you can look inside.",
    "<b>Sensors</b> as small spheres at their exact MDL positions, with name labels. Virtual sensors (wireframe diamonds) can be switched on. "
    "Each sensor's colour shows its current value (blue = low, amber = high in its normal range).",
    "<b>Stations</b> (the numbered measuring planes) can be switched on as rings.",
    "<b>Flight playback</b>: choose the engine and its first (healthy) or last (end of life) flight, press Play, and watch sensor colours change through "
    "the flight. The fan and turbines <b>spin in proportion to the real shaft speeds</b> Nf and Nc. The bar shows time, altitude, Mach and throttle.",
    "<b>Inspector panel</b>: click any part, shaft or sensor. For a sensor: its current value, component, station, exact position, normal range, how well the healthy model "
    "fits it, its link to wear, and a mini chart of the whole flight. For a component: stations, stages, sensors on it, its hidden wear values and related failure modes.",
    "<b>All sensors table</b>: every sensor's live value at the current moment of the flight; click to select.",
])
story.append(PageBreak())
H2("10.8 Every React component (source file) and its purpose")
TABLE([
    ["File (frontend/src/...)", "Type", "Purpose"],
    ["main.jsx", "Entry point", "Starts React and puts the App into the web page."],
    ["App.jsx", "Main component", "Loads the dataset list (datasets.json), the MDL (mdl.json) and the chosen dataset's summary; draws the top bar, dataset selector and tabs; "
                                   "shows the right page; passes the engine chosen in the Fleet twin to the Engine twin."],
    ["data.js", "Helpers", "useJSON (loads and caches JSON files), rows (turns column data into rows for charts), fmt (number formatting), componentSeverity "
                           "(turns hidden wear values into 0 to 1 'redness' per part), labels for roles and models."],
    ["styles.css", "Styling", "Dark theme colours, card layout, tables, tooltips, 3D overlay controls; adapts to small screens."],
    ["views/Overview.jsx", "Page", "Overview tab: tiles, machine card, failure modes, fleet table, all-datasets comparison."],
    ["views/Sensors.jsx", "Page", "Sensors & statistics tab: signal trend + residual charts, statistics table, correlation grid, baseline/sensitivity table."],
    ["views/Prognostics.jsx", "Page", "RUL & health tab: model/engine/flight controls, tiles, RUL and wear charts, model comparison, per-engine errors, CNN training curve, feature importance. "
                                      "Also provides the shared <b>Status</b> badge (Healthy / Plan maintenance / Maintenance due / Critical)."],
    ["views/Fleet.jsx", "Page", "Fleet twin tab: lays out every engine in a 3D grid, time slider and play, engine tags, priority table, selected-engine card."],
    ["views/Twin.jsx", "Page", "Engine twin tab: 3D canvas, lights, orbit controls, flight playback, toggles, Inspector panel, legend, all-sensors table."],
    ["components/EngineModel.jsx", "3D component", "Builds the 3D engine from the MDL: each component as a cone-shaped shell plus solid hub, fan blades, compressor/turbine stage discs, shafts, "
                                                  "station rings, sensor spheres and labels; colours parts by wear and sensors by value; handles hover and click. Used by both twins."],
    ["components/ChartBits.jsx", "Chart helpers", "Shared axis and grid styles, the hover tooltip used by all charts, and the blue-grey-red colour scale for correlations."],
    ["public/data/...", "Data", "mdl.json (the MDL), datasets.json (list of datasets and scores), and per dataset: summary.json, units/&lt;engine&gt;.json (per-flight values and predictions), "
                                "flights/&lt;engine&gt;_first|last.json (whole first and last flight, every 10 s, for playback)."],
], [0.27, 0.13, 0.6])
H2("10.9 How a page gets its data")
flow_diagram([
    ("You pick", "a dataset\nand a tab"),
    ("App.jsx", "loads mdl.json\n+ summary.json"),
    ("Page component", "loads units/ or\nflights/ files"),
    ("Charts / 3D", "Recharts and\nthree.js draw"),
])

# ===========================================================================
# 11. PROJECT FILES
# ===========================================================================
H1("11. Project files and how they connect")
TABLE([
    ["Path", "What it is"],
    ["mdl/turbofan_ncmapss.mdl.yaml", "The MDL: the engine description (single source of truth)."],
    ["backend/ncmapss/mdl.py", "Reads the MDL and checks it for mistakes (e.g. a sensor placed on a component that does not exist)."],
    ["backend/ncmapss/loader.py", "Reads an N-CMAPSS .h5 file into one table, training and test rows together, with names taken from the file."],
    ["backend/ncmapss/cnn.py", "The CNN model: cuts flights into 10-minute windows, trains (with practice-exam engine and 3 seeds), predicts every flight."],
    ["backend/pipeline.py", "The main program. Steps: check the MDL against the file -> per-flight tables and statistics -> derive failure modes -> healthy baseline -> residuals -> "
                            "GBM -> CNN -> Ensemble -> 80 % ranges -> scores -> write all JSON files for the website."],
    ["backend/run_all.sh", "Runs the pipeline on every dataset inside NASA's zip file, one at a time (unpack, run, delete)."],
    ["backend/requirements.txt", "Python libraries needed: h5py, numpy, pandas, scikit-learn, pyyaml, torch."],
    ["frontend/", "The React website (see section 10)."],
    ["docs/", "This document and the script that builds it."],
    ["README.md", "Short technical summary and run instructions."],
], [0.33, 0.67])

# ===========================================================================
# 12. HOW TO RUN
# ===========================================================================
H1("12. How to run it")
H2("12.1 Just the website (no big data needed)")
P("Needs <b>Node.js</b> (LTS version, from nodejs.org) and <b>Git</b>. In a terminal (PowerShell or the VS Code terminal):")
CODE("git clone -b claude/eloquent-noether-h2icyb https://github.com/prakarsh68/iit-practice-one.git\ncd iit-practice-one\\frontend\nnpm install\nnpm run dev")
P("Open the link it prints (usually http://localhost:5173). Stop it with Ctrl + C. To get updates later: stop the server, then run <b>git pull</b>. "
  "Always run npm commands inside the <b>frontend</b> folder.")
H2("12.2 Re-running the analysis (optional)")
P("Needs <b>Python 3</b> and the .h5 files.")
CODE("pip install -r backend/requirements.txt\ncd backend\npython pipeline.py --h5 path\\to\\N-CMAPSS_DS02-006.h5")
P("Add <b>--no-cnn</b> to skip the CNN (much faster). One dataset takes roughly 8 to 10 minutes with the CNN on a normal 4-core computer.")

# ===========================================================================
# 13. LIMITS
# ===========================================================================
H1("13. Things to keep in mind and next steps")
H2("Limits")
BULLETS([
    "The data is <b>simulated</b>. Real engines have more noise, sensor faults and maintenance events; models would need retraining on real data.",
    "The 3D <b>dimensions are representative</b>, not official, because NASA does not publish the simulated engine's geometry. The order of parts and sensor stations is correct.",
    "There are only a few engines per dataset (6 to 15), so results vary from engine to engine; the 80 % ranges help show this uncertainty.",
    "Predictions early in life are less accurate, because there is little sign of wear yet.",
    "The 80 % ranges of the CNN and Ensemble are <b>wider than needed</b> (they contain the true value 93 to 100 % of the time). "
    "They are calibrated on a single held-out engine with a single network, which is weaker than the final model. This errs on the safe side; "
    "calibrating on more held-out engines would tighten them.",
    "NASA's DS08d file is damaged and could not be used.",
])
H2("Possible next steps")
BULLETS([
    "Train one model on all datasets together, so it learns every failure mode at once.",
    "Add a sequence model that also remembers previous flights (e.g. an LSTM or Transformer over many flights).",
    "Explain predictions per engine ('this engine is due because T48 and fuel flow are rising').",
    "Feed live data into the twin (streaming), and add alerts and a maintenance schedule view.",
])

# ===========================================================================
# 14. GLOSSARY
# ===========================================================================
H1("14. Glossary")
TABLE([
    ["Term", "Meaning"],
    ["C-MAPSS", "NASA's Commercial Modular Aero-Propulsion System Simulation, the engine simulator that created the data."],
    ["N-CMAPSS", "The 'new' C-MAPSS dataset with real flight conditions (2021)."],
    ["HDF5 (.h5)", "A file format for very large numeric tables."],
    ["JSON", "A simple text format for data, easy for websites to read."],
    ["YAML", "A human-friendly text format of 'name: value' lines; used for the MDL."],
    ["Fan / LPC / HPC", "The parts that push and compress air: fan, low-pressure compressor, high-pressure compressor."],
    ["HPT / LPT", "High-pressure turbine and low-pressure turbine: they extract energy from the hot gas to drive the compressors and fan."],
    ["EGT", "Exhaust gas temperature (T48 here), the classic engine-health indicator used by airlines."],
    ["Nf / Nc", "Fan (low-pressure shaft) speed and core (high-pressure shaft) speed."],
    ["Station", "A numbered position along the engine where measurements are defined (e.g. station 30 = HPC exit)."],
    ["Mach", "Speed as a fraction of the speed of sound."],
    ["TRA", "Throttle resolver angle, i.e. the throttle lever position."],
    ["t<sub>s</sub>", "The flight at which wear changes from slow (normal) to fast (abnormal)."],
    ["Residual", "Measured value minus what a healthy engine would show in the same conditions."],
    ["Gradient boosting (GBM)", "A model made of many small decision trees, each correcting the previous ones."],
    ["CNN", "Convolutional neural network, a deep-learning model that finds patterns in sequences or images."],
    ["Epoch", "One full pass of the CNN over all training windows."],
    ["Ensemble", "Combining several models' predictions, here by averaging."],
    ["RMSE / MAE", "Ways of measuring the typical error size (RMSE punishes big errors more)."],
    ["Conformal prediction", "A method to set prediction ranges using errors measured on unseen data."],
    ["R<super>2</super>", "How much of a signal's variation a model explains (1.0 = perfect)."],
    ["Correlation", "A number from -1 to +1 describing how two signals move together."],
    ["Digital twin", "A live virtual copy of a physical machine driven by its data."],
    ["MDL", "Machine Description Language: our single file describing the machine for every part of the project."],
    ["React component", "A reusable building block of a React website (a page, a chart, the 3D engine...)."],
], [0.25, 0.75])

doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                        title="Turbofan Digital Twin: Project Explained", author="iit-practice-one")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print("written", OUT)
