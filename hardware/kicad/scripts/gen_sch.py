import uuid, sys
NS = uuid.UUID('6f1c2b3a-9d4e-4c1b-8a7e-2f0c9b1d5e3a')
cnt = [0]
def U(tag=None):
    cnt[0] += 1
    return str(uuid.uuid5(NS, f"{tag}-{cnt[0]}"))
ROOT = str(uuid.uuid5(NS, "root"))
F = '(effects (font (size 1.27 1.27)))'
FH = '(effects (font (size 1.27 1.27)) hide)'

def pin(ptype, x, y, ang, length, name, num, hide_name=False):
    return (f'(pin {ptype} line (at {x} {y} {ang}) (length {length}) '
            f'(name "{name}" {F}) (number "{num}" {F}))')

def libsym(name, ref, value, body, pins, pin_names_hide=False, offset=1.016):
    pn = '(pin_names (offset %s)%s)' % (offset, ' hide' if pin_names_hide else '')
    s = [f'(symbol "cft:{name}" {pn} (in_bom yes) (on_board yes)',
         f'(property "Reference" "{ref}" (at 0 0 0) {F})',
         f'(property "Value" "{value}" (at 0 0 0) {F})',
         f'(property "Footprint" "" (at 0 0 0) {FH})',
         f'(property "Datasheet" "" (at 0 0 0) {FH})',
         f'(symbol "{name}_0_1" {body})',
         f'(symbol "{name}_1_1" {" ".join(pins)})', ')']
    return "\n".join(s)

def rect(x1,y1,x2,y2): return f'(rectangle (start {x1} {y1}) (end {x2} {y2}) (stroke (width 0.254) (type default)) (fill (type background)))'
def poly(pts, fill='none'):
    p = " ".join(f'(xy {x} {y})' for x,y in pts)
    return f'(polyline (pts {p}) (stroke (width 0.254) (type default)) (fill (type {fill})))'

SYM = {}   # name -> list of (num, x, y, ang)
LIB = []
def add(name, ref, value, body, pins, **kw):
    LIB.append(libsym(name, ref, value, body, [pin(*p) for p in pins], **kw))
    SYM[name] = {p[6]: (p[1], p[2], p[3]) for p in pins}

# --- CH592F ---
left = [("5","VDD33","power_in"),("4","VSW","passive"),("3","VDCID","passive"),("22","VDCIA","passive"),
        ("20","VINTA","passive"),("19","X32MI","input"),("18","X32MO","output"),("21","ANT","passive")]
right = [("28","PA12"),("27","PA13"),("26","PA14"),("25","PA15"),("24","PA5"),("23","PA4"),
         ("6","PA8/RXD1"),("7","PA9/TXD1"),("2","PA10"),("1","PA11"),
         ("9","PB14/TIO"),("8","PB15/TCK"),("16","PB23/RST"),("17","PB22/BOOT"),
         ("13","PB10/UD-"),("12","PB11/UD+"),("11","PB12"),("10","PB13"),("15","PB4"),("14","PB7")]
pins=[]
y=24.13
for num,nm,t in left:
    pins.append((t,-17.78,round(y,2),0,5.08,nm,num)); y-=5.08
y=24.13
for num,nm in right:
    pins.append(("bidirectional",17.78,round(y,2),180,5.08,nm,num)); y-=2.54
pins.append(("power_in",0,-33.02,90,5.08,"GND/EP","29"))
add("CH592F","U","CH592F",rect(-12.7,27.94,12.7,-27.94),pins)

# --- passives ---
add("R","R","R",rect(-1.016,2.54,1.016,-2.54),
    [("passive",0,3.81,270,1.27,"~","1"),("passive",0,-3.81,90,1.27,"~","2")],pin_names_hide=True)
add("L","L","L",rect(-1.016,2.54,1.016,-2.54)+poly([(-1.524,2.54),(-1.524,-2.54)]),
    [("passive",0,3.81,270,1.27,"~","1"),("passive",0,-3.81,90,1.27,"~","2")],pin_names_hide=True)
add("SJ2","JP","SolderJumper_2_Bridged",rect(-1.27,1.016,1.27,-1.016)+poly([(0,1.016),(0,-1.016)]),
    [("passive",0,3.81,270,2.794,"1","1"),("passive",0,-3.81,90,2.794,"2","2")],pin_names_hide=True)
add("C","C","C",poly([(-2.032,0.762),(2.032,0.762)])+poly([(-2.032,-0.762),(2.032,-0.762)]),
    [("passive",0,3.81,270,3.048,"~","1"),("passive",0,-3.81,90,3.048,"~","2")],pin_names_hide=True)
add("D","D","D",poly([(-1.27,-1.27),(1.27,-1.27),(0,1.27),(-1.27,-1.27)])+poly([(-1.27,1.27),(1.27,1.27)]),
    [("passive",0,3.81,270,2.54,"K","1"),("passive",0,-3.81,90,2.54,"A","2")],pin_names_hide=True)
add("Buzzer","BZ","Buzzer",rect(-2.54,2.54,2.54,-2.54),
    [("passive",0,5.08,270,2.54,"+","1"),("passive",0,-5.08,90,2.54,"-","2")])
add("SW","SW","SW_Push",poly([(-1.27,-1.27),(-1.27,1.27)])+poly([(0,1.27),(-1.27,-0.762)])+poly([(0,-1.27),(-1.27,-1.27)])+poly([(0,1.27),(0,2.54)]),
    [("passive",0,5.08,270,2.54,"1","1"),("passive",0,-3.81,90,2.54,"2","2")],pin_names_hide=True)
add("NMOS","Q","NMOS",rect(-2.54,2.54,2.54,-2.54),
    [("input",-7.62,0,0,5.08,"G","1"),("passive",2.54,7.62,270,5.08,"D","3"),("passive",2.54,-7.62,90,5.08,"S","2")])
add("Battery","BT","CR2032",poly([(-2.54,0.762),(2.54,0.762)])+poly([(-1.27,-0.762),(1.27,-0.762)]),
    [("power_out",0,3.81,270,3.048,"+","1"),("power_out",0,-3.81,90,3.048,"-","2")])
add("Crystal_GND24","Y","32MHz",rect(-1.27,2.032,1.27,-2.032),
    [("passive",-5.08,0,0,3.81,"1","1"),("passive",5.08,0,180,3.81,"3","3"),
     ("passive",0,-5.08,90,3.048,"2","2"),("passive",0,5.08,270,3.048,"4","4")],pin_names_hide=True)
add("Crystal2","Y","32.768kHz",rect(-1.27,2.032,1.27,-2.032),
    [("passive",-5.08,0,0,3.81,"1","1"),("passive",5.08,0,180,3.81,"2","2")],pin_names_hide=True)
add("Antenna","AE","Antenna",poly([(0,0),(0,3.81)])+poly([(-1.905,3.81),(0,1.27),(1.905,3.81),(-1.905,3.81)])+poly([(0,0.635),(2.54,0.635),(2.54,0)]),
    [("passive",0,-3.81,90,3.81,"A","1"),("passive",2.54,-3.81,90,3.81,"S","2")],pin_names_hide=True)
cp=[]
y=5.08
for i in range(5):
    cp.append(("passive",-7.62,round(y,2),0,5.08,str(2*i+1),str(2*i+1)))
    cp.append(("passive",7.62,round(y,2),180,5.08,str(2*i+2),str(2*i+2)))
    y-=2.54
add("Conn_2x5","TP","Prog",rect(-2.54,7.62,2.54,-7.62),cp,pin_names_hide=True)

# --- parts: ref, sym, value, footprint, lcsc, x, y, {pin: net or None for NC}, dnp ---
P = []
def part(ref, sym, value, fp, lcsc, x, y, nets, dnp=False, note="", top=None):
    P.append(dict(ref=ref,sym=sym,value=value,fp=fp,lcsc=lcsc,x=x,y=y,nets=nets,dnp=dnp,note=note,top=top))

C0402="coin-finder-tag:C_0402_1005Metric"; R0402="coin-finder-tag:R_0402_1005Metric"
part("U1","CH592F","CH592F","coin-finder-tag:QFN-28-1EP_4x4mm_P0.4mm_EP2.6x2.6mm","C39831287",116.84,83.82,{
 "5":"VDD","4":"VSW","3":"VDCID","22":"VDCID","20":"VINTA","19":"X32MI","18":"X32MO","21":"RF_ANT",
 "28":"BZ_PWM","27":None,"26":None,"25":None,"24":None,"23":None,"6":"UART_RX","7":"UART_TX","2":"X32KI","1":"X32KO",
 "9":"SWDIO","8":"SWCLK","16":"RST","17":"BOOT","13":"USB_DM","12":"USB_DP","11":None,"10":"LED","15":"BTN","14":None,
 "29":"GND"},top=27.94)
# power section, left top
part("BT1","Battery","CR2032","coin-finder-tag:BatteryHolder_LianXin_CR2032-BS-6","C22363833",20.32,38.1,{"1":"VDD","2":"GND"},note="Lian Xin CR2032-BS-6")
part("C1","C","100uF","coin-finder-tag:C_1206_3216Metric","C15008",35.56,38.1,{"1":"VDD","2":"GND"},note="Bulk reservoir for CR2032 pulse current")
part("C2","C","1uF",C0402,"C52923",48.26,38.1,{"1":"VDD","2":"GND"})
part("C3","C","100nF",C0402,"C1525",60.96,38.1,{"1":"VDD","2":"GND"})
part("L1","L","10uH","coin-finder-tag:L_0805_2012Metric","C88182",20.32,66.04,{"1":"VSW","2":"VDCID"},note="TDK MLZ2012N100LT000, DC-DC inductor, next to VSW pin")
part("C4","C","4.7uF",C0402,"C23733",35.56,66.04,{"1":"VDCID","2":"GND"})
part("C6","C","100nF",C0402,"C1525",48.26,66.04,{"1":"VDCID","2":"GND"},note="VDCIA decoupling")
part("C5","C","0.47uF",C0402,"C47339",60.96,66.04,{"1":"VINTA","2":"GND"},note="VINTA: 0.47-2.2uF with DC-DC")
part("Y1","Crystal_GND24","32MHz 12pF ±10ppm","coin-finder-tag:Crystal_SMD_3225-4Pin_3.2x2.5mm","C9009",40.64,93.98,
     {"1":"X32MI","3":"X32MO","2":"GND","4":"GND"},note="YXC X322532MOB4SI; internal load caps, no external caps")
part("Y2","Crystal2","32.768kHz DNP","coin-finder-tag:Crystal_SMD_3215-2Pin_3.2x1.5mm","",88.9,114.3,{"1":"X32KI","2":"X32KO"},dnp=True,note="Optional LSE footprint; v1 uses internal LSI")
# RF
part("R2","R","0R",R0402,"C17168",30.48,134.62,{"1":"RF_ANT","2":"RF_FEED"},note="Pi-match series position")
part("C7","C","DNP",C0402,"",45.72,134.62,{"1":"RF_ANT","2":"GND"},dnp=True,note="Pi-match shunt position")
part("C8","C","DNP",C0402,"",58.42,134.62,{"1":"RF_FEED","2":"GND"},dnp=True,note="Pi-match shunt position")
part("AE1","Antenna","PCB IFA (TI AN043)","coin-finder-tag:Texas_SWRA117D_2.4GHz_Left","",71.12,134.62,{"1":"RF_FEED","2":"GND"},note="PCB copper antenna, no part")
# buzzer, right
part("R4","R","0R","coin-finder-tag:R_0603_1608Metric","C21189",190.5,38.1,{"1":"VDD","2":"BZ_P"},note="Buzzer current limit position, 10-33R optional")
part("BZ1","Buzzer","MLT-8530","coin-finder-tag:Buzzer_8.5x8.5mm_SMD_4Pad","C94599",190.5,58.42,{"1":"BZ_P","2":"BZ_N"})
part("D1","D","1N4148WS","coin-finder-tag:D_SOD-323","C2128",205.74,58.42,{"1":"BZ_P","2":"BZ_N"})
part("Q1","NMOS","AO3400A","coin-finder-tag:SOT-23","C20917",187.96,83.82,{"1":"BZ_PWM","3":"BZ_N","2":"GND"})
part("R3","R","10k",R0402,"C25744",162.56,96.52,{"1":"BZ_PWM","2":"GND"})
# role strap
# button & prog
part("R5","R","1k",R0402,"C11702",233.68,38.1,{"1":"LED","2":"LED_A"},note="LED current about 1 mA")
part("D2","D","Red LED","coin-finder-tag:LED_0603_1608Metric","C2286",233.68,71.12,{"2":"LED_A","1":"GND"},note="Pairing indicator, KT-0603R")
part("SW1","SW","TS-1187A-B-A-B","coin-finder-tag:SW_Push_1P1T_XKB_TS-1187A","C318884",190.5,134.62,{"1":"BTN","2":"GND"},note="User button on PB4. Tag: stop beeping. Transmitter: double-click = call")
part("TP1","Conn_2x5","Prog 2x5","coin-finder-tag:PinHeader_2x05_P2.54mm_Vertical","",236.22,134.62,
     {"1":"VDD","2":"GND","3":"SWDIO","4":"SWCLK","5":"RST","6":"BOOT","7":"UART_RX","8":"UART_TX","9":"USB_DM","10":"USB_DP"},
     note="Test pads only, no part",top=7.62)

out = []
STUB = 5.08
def r(v): return round(v,2)
for p in P:
    pins = SYM[p['sym']]
    X,Y = p['x'],p['y']
    props = [("Reference",p['ref']),("Value",p['value']),("Footprint",p['fp']),("Datasheet",""),("LCSC",p['lcsc'])]
    if p['note']: props.append(("Note",p['note']))
    pl=[]
    for i,(k,v) in enumerate(props):
        hide = k not in ("Reference","Value")
        if p['top'] is not None and k=="Reference": at=(X-2.54, Y-p['top']-3.81)
        elif p['top'] is not None and k=="Value": at=(X-2.54, Y-p['top']-1.27)
        elif k=="Reference": at=(X+3.81, Y-1.27)
        elif k=="Value": at=(X+3.81, Y+1.27)
        else: at=(X,Y)
        eff = FH if hide else '(effects (font (size 1.27 1.27)) (justify left))'
        pl.append(f'(property "{k}" "{v}" (at {r(at[0])} {r(at[1])} 0) {eff})')
    pinuu = " ".join(f'(pin "{n}" (uuid {U()}))' for n in pins)
    dnp = "yes" if p['dnp'] else "no"
    out.append(f'(symbol (lib_id "cft:{p["sym"]}") (at {X} {Y} 0) (unit 1) (in_bom {"no" if p["dnp"] else "yes"}) (on_board yes) (dnp {dnp})\n'
               f'  (uuid {U()})\n  ' + "\n  ".join(pl) + f'\n  {pinuu}\n'
               f'  (instances (project "coin-finder-tag" (path "/{ROOT}" (reference "{p["ref"]}") (unit 1)))))')
    for n,(px,py,ang) in pins.items():
        net = p['nets'].get(n, "MISSING")
        assert net != "MISSING", (p['ref'], n)
        cx, cy = r(X+px), r(Y-py)
        if net is None:
            out.append(f'(no_connect (at {cx} {cy}) (uuid {U()}))'); continue
        dx,dy = {0:(-STUB,0),180:(STUB,0),270:(0,-STUB),90:(0,STUB)}[ang]
        ex,ey = r(cx+dx), r(cy+dy)
        out.append(f'(wire (pts (xy {cx} {cy}) (xy {ex} {ey})) (stroke (width 0) (type default)) (uuid {U()}))')
        la, just = {0:(180,"right"),180:(0,"left"),270:(90,"left"),90:(270,"right")}[ang]
        out.append(f'(label "{net}" (at {ex} {ey} {la}) (fields_autoplaced) (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid {U()}))')

notes = [
 (20.32,22.86,"POWER: CR2032 direct, internal DC-DC enabled by firmware (L1 10uH). C1 100uF buffers battery pulses. Decoupling next to pins."),
 (20.32,104.14,"RF: ANT -> pi match (R2 0R, C7/C8 DNP) -> 50 ohm GCPW -> PCB IFA (TI AN043)."),
 (170.18,22.86,"BUZZER: PA12 (PWM4) ~2.7 kHz, Q1 low-side, D1 flyback, R3 gate pull-down."),
 (88.9,152.4,"ROLE and GROUP are written to DataFlash over UART at programming time (no role jumper)."),
 (88.9,154.94,"PB7 is unused (internal pull-down)."),
 (170.18,104.14,"PROGRAMMING: if SWD is disabled from factory, short TP1 BOOT pad (PB22) to GND at power-up"),
 (170.18,106.68,"for ISP via UART or USB, then enable SWD. Never connect USB 5V to VDD."),
 (170.18,109.22,"TP1 UART pads (PA8/PA9) are also used to write the role/group record after flashing."),
 (223.52,88.9,"LED: PB13 high = on."),
 (223.52,91.44,"Short blinks only: call feedback, low battery, not provisioned."),
]
for x,y,t in notes:
    out.append(f'(text "{t}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left bottom)) (uuid {U()}))')

doc = f'''(kicad_sch (version 20230121) (generator eeschema)
  (uuid {ROOT})
  (paper "A4")
  (title_block (title "Coin Finder Tag") (date "2026-12-18") (rev "v1-draft") (comment 1 "CH592F BLE tag / transmitter, shared board") (comment 2 "CERN-OHL-P-2.0"))
  (lib_symbols
{chr(10).join(LIB)}
  )
{chr(10).join(out)}
  (sheet_instances (path "/" (page "1")))
)
'''
open(sys.argv[1],"w",encoding="utf-8").write(doc)
print("parts",len(P))
