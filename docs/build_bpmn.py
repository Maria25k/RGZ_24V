"""Генератор BPMN-диаграммы процесса to-be: пишет leave_process.bpmn и leave_process.png.

Единый набор данных (узлы, потоки, подписи) используется и для XML (BPMN 2.0 + DI),
и для рисования PNG, поэтому файлы всегда совпадают. Запуск: python docs/build_bpmn.py
"""

import math
import os
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ------------------------------------------------------------------ геометрия
W, H = 2200, 930
POOL_X0, POOL_X1 = 160, 2160
EMP = dict(id="Participant_Employee", name="Сотрудник", x=POOL_X0, y=30, w=POOL_X1 - POOL_X0, h=60)
ORG = dict(id="Participant_Org", name="Организация", x=POOL_X0, y=150, w=POOL_X1 - POOL_X0, h=750)
LANES = [  # сверху вниз
    dict(id="Lane_manager", name="Руководитель", y0=150, y1=370),
    dict(id="Lane_hr", name="Кадровая служба", y0=370, y1=530),
    dict(id="Lane_accounting", name="Бухгалтерия", y0=530, y1=670),
    dict(id="Lane_system", name="Система", y0=670, y1=900),
]

TASK_W, TASK_H = 110, 70
EV, GW = 36, 50

# kind: start_msg | end | catch_msg | throw_msg | catch_timer | boundary_timer |
#       user | service | send | xor | par | ebg | subprocess
NODES = {}


def node(id_, kind, cx, cy, name="", lane=None, **extra):
    if kind in ("user", "service", "send"):
        w, h = TASK_W, TASK_H
    elif kind in ("xor", "par", "ebg"):
        w, h = GW, GW
    else:
        w, h = EV, EV
    d = dict(id=id_, kind=kind, cx=cx, cy=cy, w=w, h=h, name=name, lane=lane)
    d.update(extra)
    NODES[id_] = d
    return d


# --- основной процесс (лейн «Система» — внизу, «Руководитель» — вверху)
node("S1", "start_msg", 255, 720, "Заявление\nполучено", "Lane_system")
node("T_reg", "service", 380, 720, "Присвоить номер заявлению", "Lane_system")
node("GWm", "xor", 380, 290, "", "Lane_manager")
node("T_mgr", "user", 500, 290, "Рассмотреть заявление", "Lane_manager")
node(
    "B1",
    "boundary_timer",
    500,
    325,
    "5 рабочих дней",
    "Lane_manager",
    attached="T_mgr",
    duration="P5D",
)
node("GW1", "xor", 700, 290, "Решение\nруководителя?", "Lane_manager")
node("TH1", "throw_msg", 700, 205, "Замечания\nнаправлены", "Lane_manager")
node("CT1", "catch_msg", 600, 205, "Заявление\nподано повторно", "Lane_manager")
node("T_exp1", "service", 500, 720, "Закрыть заявление по сроку", "Lane_system")
node("E_exp1", "end", 610, 720, "Закрыто\nпо сроку", "Lane_system")
node("T_rej1", "service", 700, 720, "Зафиксировать отказ", "Lane_system")
node("E_rej1", "end", 830, 720, "Отказано\n(руководитель)", "Lane_system")
node("T_hr", "user", 850, 450, "Проверить остаток дней отпуска", "Lane_hr")
node("GW2", "xor", 1000, 450, "Дней достаточно?", "Lane_hr")
node("T_rej2", "service", 1000, 720, "Зафиксировать отказ", "Lane_system")
node("E_rej2", "end", 1130, 720, "Отказано\n(кадровая служба)", "Lane_system")
node("P_split", "par", 1140, 450, "", "Lane_hr")
node("T_order", "user", 1290, 450, "Оформить приказ об отпуске", "Lane_hr")
node("T_pay", "user", 1290, 600, "Рассчитать отпускные", "Lane_accounting")
node("P_join", "par", 1450, 720, "", "Lane_system")
node("T_notify", "send", 1590, 720, "Уведомить сотрудника о приказе", "Lane_system")
node("EBG", "ebg", 1730, 720, "Что наступит\nраньше?", "Lane_system")
node("CM", "catch_msg", 1830, 720, "Сотрудник\nознакомлен", "Lane_system")
node("T_done", "service", 1950, 720, "Закрыть заявление как оформленное", "Lane_system")
node("E_ok", "end", 2080, 720, "Отпуск\nоформлен", "Lane_system")
node("CT2", "catch_timer", 1730, 810, "3 рабочих дня", "Lane_system", duration="P3D")
node("T_exp2", "service", 1870, 810, "Закрыть заявление по сроку", "Lane_system")
node("E_exp2", "end", 2010, 810, "Закрыто\nпо сроку", "Lane_system")

# --- событийный подпроцесс «Отзыв заявления» (лейн «Система»)
SUB = dict(id="ES", name="Отзыв заявления", x=240, y=782, w=360, h=114, lane="Lane_system")
node("ES_start", "start_msg", 300, 840, "", None, parent="ES")
node("ES_task", "service", 415, 840, "Зафиксировать отзыв", None, parent="ES", h=60)
node("ES_end", "end", 550, 840, "Отозвано\nсотрудником", None, parent="ES")
NODES["ES_task"]["h"] = 60


def pt(nid, side):
    n = NODES[nid]
    return {
        "l": (n["cx"] - n["w"] / 2, n["cy"]),
        "r": (n["cx"] + n["w"] / 2, n["cy"]),
        "t": (n["cx"], n["cy"] - n["h"] / 2),
        "b": (n["cx"], n["cy"] + n["h"] / 2),
    }[side]


def P(x, y):
    return (x, y)


# ------------------------------------------------------------------ потоки
# (id, src, tgt, waypoints, name, label(cx, cy, w, h) | None, condition | None, parent)
SEQ = [
    ("f1", "S1", "T_reg", [pt("S1", "r"), pt("T_reg", "l")], "", None, None, None),
    ("f2", "T_reg", "GWm", [pt("T_reg", "t"), pt("GWm", "b")], "", None, None, None),
    ("f3", "GWm", "T_mgr", [pt("GWm", "r"), pt("T_mgr", "l")], "", None, None, None),
    ("f4", "T_mgr", "GW1", [pt("T_mgr", "r"), pt("GW1", "l")], "", None, None, None),
    ("f5", "B1", "T_exp1", [pt("B1", "b"), pt("T_exp1", "t")], "", None, None, None),
    ("f6", "T_exp1", "E_exp1", [pt("T_exp1", "r"), pt("E_exp1", "l")], "", None, None, None),
    (
        "f7",
        "GW1",
        "T_hr",
        [pt("GW1", "r"), P(850, 290), pt("T_hr", "t")],
        "согласовано",
        (775, 305, 80, 14),
        "decision == 'approve'",
        None,
    ),
    (
        "f8",
        "GW1",
        "TH1",
        [pt("GW1", "t"), pt("TH1", "b")],
        "нужна доработка",
        (762, 247, 100, 14),
        "decision == 'rework'",
        None,
    ),
    ("f9", "TH1", "CT1", [pt("TH1", "l"), pt("CT1", "r")], "", None, None, None),
    ("f10", "CT1", "GWm", [pt("CT1", "l"), P(380, 205), pt("GWm", "t")], "", None, None, None),
    (
        "f11",
        "GW1",
        "T_rej1",
        [pt("GW1", "b"), pt("T_rej1", "t")],
        "отказано",
        (738, 352, 60, 14),
        "decision == 'reject'",
        None,
    ),
    ("f12", "T_rej1", "E_rej1", [pt("T_rej1", "r"), pt("E_rej1", "l")], "", None, None, None),
    ("f13", "T_hr", "GW2", [pt("T_hr", "r"), pt("GW2", "l")], "", None, None, None),
    (
        "f14",
        "GW2",
        "P_split",
        [pt("GW2", "r"), pt("P_split", "l")],
        "days_count ≤\navailable_days",
        (1072, 428, 90, 28),
        "days_count <= available_days",
        None,
    ),
    (
        "f15",
        "GW2",
        "T_rej2",
        [pt("GW2", "b"), pt("T_rej2", "t")],
        "days_count >\navailable_days",
        (1062, 520, 90, 28),
        "days_count > available_days",
        None,
    ),
    ("f16", "T_rej2", "E_rej2", [pt("T_rej2", "r"), pt("E_rej2", "l")], "", None, None, None),
    ("f17", "P_split", "T_order", [pt("P_split", "r"), pt("T_order", "l")], "", None, None, None),
    (
        "f18",
        "P_split",
        "T_pay",
        [pt("P_split", "b"), P(1140, 600), pt("T_pay", "l")],
        "",
        None,
        None,
        None,
    ),
    (
        "f19",
        "T_order",
        "P_join",
        [pt("T_order", "r"), P(1450, 450), pt("P_join", "t")],
        "",
        None,
        None,
        None,
    ),
    (
        "f20",
        "T_pay",
        "P_join",
        [pt("T_pay", "r"), P(1400, 600), P(1400, 720), pt("P_join", "l")],
        "",
        None,
        None,
        None,
    ),
    ("f21", "P_join", "T_notify", [pt("P_join", "r"), pt("T_notify", "l")], "", None, None, None),
    ("f22", "T_notify", "EBG", [pt("T_notify", "r"), pt("EBG", "l")], "", None, None, None),
    ("f23", "EBG", "CM", [pt("EBG", "r"), pt("CM", "l")], "", None, None, None),
    ("f24", "CM", "T_done", [pt("CM", "r"), pt("T_done", "l")], "", None, None, None),
    ("f25", "T_done", "E_ok", [pt("T_done", "r"), pt("E_ok", "l")], "", None, None, None),
    ("f26", "EBG", "CT2", [pt("EBG", "b"), pt("CT2", "t")], "", None, None, None),
    ("f27", "CT2", "T_exp2", [pt("CT2", "r"), pt("T_exp2", "l")], "", None, None, None),
    ("f28", "T_exp2", "E_exp2", [pt("T_exp2", "r"), pt("E_exp2", "l")], "", None, None, None),
    ("fs1", "ES_start", "ES_task", [pt("ES_start", "r"), pt("ES_task", "l")], "", None, None, "ES"),
    ("fs2", "ES_task", "ES_end", [pt("ES_task", "r"), pt("ES_end", "l")], "", None, None, "ES"),
]

EMP_BOTTOM = EMP["y"] + EMP["h"]
# (id, src, tgt, waypoints, name, label(cx, cy, w, h), align)
MSG = [
    (
        "m1",
        "Participant_Employee",
        "S1",
        [P(255, EMP_BOTTOM), pt("S1", "t")],
        "Заявление подано",
        (190, 118, 120, 14),
    ),
    (
        "m6",
        "Participant_Employee",
        "ES_start",
        [P(300, EMP_BOTTOM), pt("ES_start", "t")],
        "Отзыв заявления",
        (372, 118, 120, 14),
    ),
    (
        "m3",
        "Participant_Employee",
        "CT1",
        [P(600, EMP_BOTTOM), pt("CT1", "t")],
        "Доработанное заявление",
        (500, 118, 150, 14),
    ),
    (
        "m2",
        "TH1",
        "Participant_Employee",
        [pt("TH1", "t"), P(700, EMP_BOTTOM)],
        "Замечания руководителя",
        (815, 118, 150, 14),
    ),
    (
        "m4",
        "T_notify",
        "Participant_Employee",
        [pt("T_notify", "t"), P(1590, EMP_BOTTOM)],
        "Приказ на ознакомление",
        (1700, 118, 150, 14),
    ),
    (
        "m5",
        "Participant_Employee",
        "CM",
        [P(1830, EMP_BOTTOM), pt("CM", "t")],
        "Подтверждение ознакомления",
        (1960, 118, 180, 14),
    ),
]


# ------------------------------------------------------------------ BPMN XML
CUSTOM_LABELS = {  # центры подписей, которые нельзя ставить под фигурой
    "GW1": (645, 325),
    "GW2": (1000, 405),
    "EBG": (1730, 676),
    "TH1": (768, 205),
    "CT1": (600, 242),
    "B1": (565, 352),
}


def label_bounds_for_node(n):
    """Подпись события/шлюза: под фигурой (для шлюзов решений — по центру над ней)."""
    lines = n["name"].split("\n")
    w = max(len(s) for s in lines) * 6.6 + 8
    h = 14 * len(lines)
    if n["id"] in CUSTOM_LABELS:
        cx, cy = CUSTOM_LABELS[n["id"]]
        return cx - w / 2, cy - h / 2, w, h
    return n["cx"] - w / 2, n["cy"] + n["h"] / 2 + 4, w, h


def build_xml():
    o = []
    a = o.append
    a('<?xml version="1.0" encoding="UTF-8"?>')
    a(
        '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
        'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" '
        'xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" '
        'xmlns:di="http://www.omg.org/spec/DD/20100524/DI" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'id="Definitions_leave" targetNamespace="http://example.org/bpmn/leave" '
        'exporter="build_bpmn.py" exporterVersion="1.0">'
    )
    a('  <bpmn:collaboration id="Collaboration_leave">')
    a(f'    <bpmn:participant id="{EMP["id"]}" name="{EMP["name"]}" />')
    a(f'    <bpmn:participant id="{ORG["id"]}" name="{ORG["name"]}" processRef="Process_org" />')
    for mid, src, tgt, _, name, _ in MSG:
        a(
            f'    <bpmn:messageFlow id="{mid}" name="{escape(name)}" sourceRef="{src}" '
            f'targetRef="{tgt}" />'
        )
    a("  </bpmn:collaboration>")
    a(
        '  <bpmn:process id="Process_org" name="Согласование и оформление отпуска" '
        'isExecutable="false">'
    )
    a('    <bpmn:laneSet id="LaneSet_org">')
    for lane in LANES:
        a(f'      <bpmn:lane id="{lane["id"]}" name="{lane["name"]}">')
        for n in NODES.values():
            if n["lane"] == lane["id"]:
                a(f"        <bpmn:flowNodeRef>{n['id']}</bpmn:flowNodeRef>")
        if SUB["lane"] == lane["id"]:
            a(f"        <bpmn:flowNodeRef>{SUB['id']}</bpmn:flowNodeRef>")
        a("      </bpmn:lane>")
    a("    </bpmn:laneSet>")

    def emit_node(n, indent):
        pad = " " * indent
        name = escape(n["name"].replace("\n", " "))
        nm = f' name="{name}"' if name else ""
        k, i = n["kind"], n["id"]
        if k == "start_msg":
            a(f'{pad}<bpmn:startEvent id="{i}"{nm}>')
            a(f'{pad}  <bpmn:messageEventDefinition id="{i}_def" />')
            a(f"{pad}</bpmn:startEvent>")
        elif k == "end":
            a(f'{pad}<bpmn:endEvent id="{i}"{nm} />')
        elif k == "catch_msg":
            a(f'{pad}<bpmn:intermediateCatchEvent id="{i}"{nm}>')
            a(f'{pad}  <bpmn:messageEventDefinition id="{i}_def" />')
            a(f"{pad}</bpmn:intermediateCatchEvent>")
        elif k == "throw_msg":
            a(f'{pad}<bpmn:intermediateThrowEvent id="{i}"{nm}>')
            a(f'{pad}  <bpmn:messageEventDefinition id="{i}_def" />')
            a(f"{pad}</bpmn:intermediateThrowEvent>")
        elif k == "catch_timer":
            a(f'{pad}<bpmn:intermediateCatchEvent id="{i}"{nm}>')
            a(f'{pad}  <bpmn:timerEventDefinition id="{i}_def">')
            a(
                f'{pad}    <bpmn:timeDuration xsi:type="bpmn:tFormalExpression">'
                f"{n['duration']}</bpmn:timeDuration>"
            )
            a(f"{pad}  </bpmn:timerEventDefinition>")
            a(f"{pad}</bpmn:intermediateCatchEvent>")
        elif k == "boundary_timer":
            a(
                f'{pad}<bpmn:boundaryEvent id="{i}"{nm} cancelActivity="true" '
                f'attachedToRef="{n["attached"]}">'
            )
            a(f'{pad}  <bpmn:timerEventDefinition id="{i}_def">')
            a(
                f'{pad}    <bpmn:timeDuration xsi:type="bpmn:tFormalExpression">'
                f"{n['duration']}</bpmn:timeDuration>"
            )
            a(f"{pad}  </bpmn:timerEventDefinition>")
            a(f"{pad}</bpmn:boundaryEvent>")
        elif k in ("user", "service", "send"):
            tag = {"user": "userTask", "service": "serviceTask", "send": "sendTask"}[k]
            a(f'{pad}<bpmn:{tag} id="{i}"{nm} />')
        elif k == "xor":
            a(f'{pad}<bpmn:exclusiveGateway id="{i}"{nm} />')
        elif k == "par":
            a(f'{pad}<bpmn:parallelGateway id="{i}"{nm} />')
        elif k == "ebg":
            a(f'{pad}<bpmn:eventBasedGateway id="{i}"{nm} />')

    def emit_flow(f, indent):
        fid, src, tgt, _, name, _, cond, _ = f
        pad = " " * indent
        nm = f' name="{escape(name.replace(chr(10), " "))}"' if name else ""
        if cond:
            a(f'{pad}<bpmn:sequenceFlow id="{fid}"{nm} sourceRef="{src}" targetRef="{tgt}">')
            a(
                f'{pad}  <bpmn:conditionExpression xsi:type="bpmn:tFormalExpression">'
                f"{escape(cond)}</bpmn:conditionExpression>"
            )
            a(f"{pad}</bpmn:sequenceFlow>")
        else:
            a(f'{pad}<bpmn:sequenceFlow id="{fid}"{nm} sourceRef="{src}" targetRef="{tgt}" />')

    for n in NODES.values():
        if not n.get("parent"):
            emit_node(n, 4)
    a(f'    <bpmn:subProcess id="{SUB["id"]}" name="{SUB["name"]}" triggeredByEvent="true">')
    for n in NODES.values():
        if n.get("parent") == "ES":
            emit_node(n, 6)
    for f in SEQ:
        if f[7] == "ES":
            emit_flow(f, 6)
    a("    </bpmn:subProcess>")
    for f in SEQ:
        if not f[7]:
            emit_flow(f, 4)
    a("  </bpmn:process>")

    # ---- DI
    a('  <bpmndi:BPMNDiagram id="Diagram_leave">')
    a('    <bpmndi:BPMNPlane id="Plane_leave" bpmnElement="Collaboration_leave">')
    for p in (EMP, ORG):
        a(f'      <bpmndi:BPMNShape id="{p["id"]}_di" bpmnElement="{p["id"]}" isHorizontal="true">')
        a(f'        <dc:Bounds x="{p["x"]}" y="{p["y"]}" width="{p["w"]}" height="{p["h"]}" />')
        a("      </bpmndi:BPMNShape>")
    for lane in LANES:
        a(
            f'      <bpmndi:BPMNShape id="{lane["id"]}_di" bpmnElement="{lane["id"]}" '
            'isHorizontal="true">'
        )
        a(
            f'        <dc:Bounds x="{POOL_X0 + 30}" y="{lane["y0"]}" '
            f'width="{POOL_X1 - POOL_X0 - 30}" height="{lane["y1"] - lane["y0"]}" />'
        )
        a("      </bpmndi:BPMNShape>")
    a(f'      <bpmndi:BPMNShape id="ES_di" bpmnElement="ES" isExpanded="true">')
    a(f'        <dc:Bounds x="{SUB["x"]}" y="{SUB["y"]}" width="{SUB["w"]}" height="{SUB["h"]}" />')
    a("      </bpmndi:BPMNShape>")
    for n in NODES.values():
        extra = ""
        if n["kind"] == "xor":
            extra = ' isMarkerVisible="true"'
        a(f'      <bpmndi:BPMNShape id="{n["id"]}_di" bpmnElement="{n["id"]}"{extra}>')
        a(
            f'        <dc:Bounds x="{n["cx"] - n["w"] / 2:g}" y="{n["cy"] - n["h"] / 2:g}" '
            f'width="{n["w"]}" height="{n["h"]}" />'
        )
        if n["name"] and n["kind"] not in ("user", "service", "send"):
            x, y, w, h = label_bounds_for_node(n)
            a(
                f'        <bpmndi:BPMNLabel><dc:Bounds x="{x:g}" y="{y:g}" width="{w:g}" '
                f'height="{h:g}" /></bpmndi:BPMNLabel>'
            )
        a("      </bpmndi:BPMNShape>")
    for f in SEQ:
        fid, _, _, wps, name, lab, _, _ = f
        a(f'      <bpmndi:BPMNEdge id="{fid}_di" bpmnElement="{fid}">')
        for x, y in wps:
            a(f'        <di:waypoint x="{x:g}" y="{y:g}" />')
        if name and lab:
            cx, cy, w, h = lab
            a(
                f'        <bpmndi:BPMNLabel><dc:Bounds x="{cx - w / 2:g}" y="{cy - h / 2:g}" '
                f'width="{w}" height="{h}" /></bpmndi:BPMNLabel>'
            )
        a("      </bpmndi:BPMNEdge>")
    for mid, _, _, wps, name, lab in MSG:
        a(f'      <bpmndi:BPMNEdge id="{mid}_di" bpmnElement="{mid}">')
        for x, y in wps:
            a(f'        <di:waypoint x="{x:g}" y="{y:g}" />')
        cx, cy, w, h = lab
        a(
            f'        <bpmndi:BPMNLabel><dc:Bounds x="{cx - w / 2:g}" y="{cy - h / 2:g}" '
            f'width="{w}" height="{h}" /></bpmndi:BPMNLabel>'
        )
        a("      </bpmndi:BPMNEdge>")
    a("    </bpmndi:BPMNPlane>")
    a("  </bpmndi:BPMNDiagram>")
    a("</bpmn:definitions>")
    return "\n".join(o) + "\n"


# ------------------------------------------------------------------ PNG
SC = 1.5
INK = (40, 40, 40)
BLUE = (30, 90, 160)


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, int(size * SC))


def s(v):
    return v * SC


def center_text(d, cx, cy, text, size=11, fill=INK, bold=False):
    f = font(size, bold)
    lines = text.split("\n")
    lh = size * 1.25 * SC
    y = s(cy) - lh * len(lines) / 2
    for line in lines:
        w = d.textlength(line, font=f)
        d.text((s(cx) - w / 2, y), line, font=f, fill=fill)
        y += lh


def wrap(d, text, f, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return "\n".join(lines)


def circle(d, cx, cy, r, width=1.5, fill="white", outline=INK):
    d.ellipse(
        [s(cx - r), s(cy - r), s(cx + r), s(cy + r)],
        fill=fill,
        outline=outline,
        width=max(1, int(width * SC)),
    )


def envelope(d, cx, cy, size=12, filled=False):
    x0, y0, x1, y1 = s(cx - size / 2), s(cy - size / 3), s(cx + size / 2), s(cy + size / 3)
    d.rectangle([x0, y0, x1, y1], fill=INK if filled else "white", outline=INK, width=int(SC))
    col = "white" if filled else INK
    d.line([x0, y0, s(cx), s(cy + 1), x1, y0], fill=col, width=int(SC))


def clock(d, cx, cy, r=8):
    circle(d, cx, cy, r, 1.2)
    d.line([s(cx), s(cy), s(cx), s(cy - r + 2)], fill=INK, width=int(SC))
    d.line([s(cx), s(cy), s(cx + r - 3), s(cy)], fill=INK, width=int(SC))


def dashed(d, pts, dash=7, gap=5, width=1.3):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        n = int(L // (dash + gap)) + 1
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        for i in range(n):
            a = i * (dash + gap)
            b = min(a + dash, L)
            d.line(
                [s(x0 + ux * a), s(y0 + uy * a), s(x0 + ux * b), s(y0 + uy * b)],
                fill=INK,
                width=max(1, int(width * SC)),
            )


def arrow_head(d, p0, p1, hollow=False, size=9):
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    a1 = (p1[0] - size * math.cos(ang - 0.4), p1[1] - size * math.sin(ang - 0.4))
    a2 = (p1[0] - size * math.cos(ang + 0.4), p1[1] - size * math.sin(ang + 0.4))
    poly = [(s(p1[0]), s(p1[1])), (s(a1[0]), s(a1[1])), (s(a2[0]), s(a2[1]))]
    d.polygon(poly, fill="white" if hollow else INK, outline=INK)


def draw_node(d, n):
    k, cx, cy = n["kind"], n["cx"], n["cy"]
    w, h = n["w"], n["h"]
    if k in ("user", "service", "send"):
        d.rounded_rectangle(
            [s(cx - w / 2), s(cy - h / 2), s(cx + w / 2), s(cy + h / 2)],
            radius=int(8 * SC),
            fill="white",
            outline=INK,
            width=int(1.8 * SC),
        )
        # значок типа задачи в левом верхнем углу
        ix, iy = cx - w / 2 + 14, cy - h / 2 + 13
        if k == "user":
            circle(d, ix, iy - 2, 4, 1.2)
            d.arc([s(ix - 7), s(iy + 3), s(ix + 7), s(iy + 15)], 180, 360, fill=INK, width=int(SC))
        elif k == "service":
            circle(d, ix, iy, 6, 1.2)
            circle(d, ix, iy, 2.5, 1.2)
        else:
            envelope(d, ix, iy, 14, filled=True)
        f = font(11)
        txt = wrap(d, n["name"], f, s(w - 10))
        center_text(d, cx, cy + 6, txt, 11)
        return
    if k in ("xor", "par", "ebg"):
        if k == "ebg":
            circle(d, cx, cy, 25, 1.8)
            circle(d, cx, cy, 21, 1.2)
            pts = [
                (cx + 11 * math.cos(math.radians(a - 90)), cy + 11 * math.sin(math.radians(a - 90)))
                for a in range(0, 360, 72)
            ]
            d.polygon([(s(x), s(y)) for x, y in pts], outline=INK)
        else:
            d.polygon(
                [
                    (s(cx), s(cy - h / 2)),
                    (s(cx + w / 2), s(cy)),
                    (s(cx), s(cy + h / 2)),
                    (s(cx - w / 2), s(cy)),
                ],
                fill="white",
                outline=INK,
                width=int(1.8 * SC),
            )
            if k == "xor":
                for sg in (1, -1):
                    d.line(
                        [s(cx - 9), s(cy - 9 * sg), s(cx + 9), s(cy + 9 * sg)],
                        fill=INK,
                        width=int(3 * SC),
                    )
            else:
                d.line([s(cx - 11), s(cy), s(cx + 11), s(cy)], fill=INK, width=int(3 * SC))
                d.line([s(cx), s(cy - 11), s(cx), s(cy + 11)], fill=INK, width=int(3 * SC))
        return
    # события
    r = EV / 2
    if k == "end":
        circle(d, cx, cy, r, 4)
    elif k == "start_msg":
        circle(d, cx, cy, r, 1.5)
        envelope(d, cx, cy, 14)
    elif k in ("catch_msg", "throw_msg"):
        circle(d, cx, cy, r, 1.5)
        circle(d, cx, cy, r - 3.5, 1.2)
        envelope(d, cx, cy, 13, filled=(k == "throw_msg"))
    elif k in ("catch_timer", "boundary_timer"):
        circle(d, cx, cy, r, 1.5)
        circle(d, cx, cy, r - 3.5, 1.2)
        clock(d, cx, cy, 8)


def draw_label(d, n):
    if not n["name"] or n["kind"] in ("user", "service", "send"):
        return
    x, y, w, h = label_bounds_for_node(n)
    center_text(d, x + w / 2, y + h / 2, n["name"], 11)


def draw_png(path):
    img = Image.new("RGB", (int(W * SC), int(H * SC)), "white")
    d = ImageDraw.Draw(img)
    # пулы
    d.rectangle(
        [s(EMP["x"]), s(EMP["y"]), s(EMP["x"] + EMP["w"]), s(EMP["y"] + EMP["h"])],
        fill=(245, 247, 250),
        outline=INK,
        width=int(1.8 * SC),
    )
    center_text(
        d,
        EMP["x"] + EMP["w"] / 2,
        EMP["y"] + EMP["h"] / 2,
        "Сотрудник (внешний участник, «чёрный ящик»)",
        13,
        bold=True,
    )
    d.rectangle(
        [s(ORG["x"]), s(ORG["y"]), s(ORG["x"] + ORG["w"]), s(ORG["y"] + ORG["h"])],
        fill="white",
        outline=INK,
        width=int(1.8 * SC),
    )

    def vtext(cx, cy, text, size, bold=False):
        f = font(size, bold)
        tw = int(d.textlength(text, font=f)) + 8
        th = int(size * 1.6 * SC)
        tmp = Image.new("RGBA", (tw, th), (255, 255, 255, 0))
        ImageDraw.Draw(tmp).text((4, 0), text, font=f, fill=INK)
        tmp = tmp.rotate(90, expand=True)
        img.paste(tmp, (int(s(cx) - tmp.width / 2), int(s(cy) - tmp.height / 2)), tmp)

    d.line(
        [s(ORG["x"] + 30), s(ORG["y"]), s(ORG["x"] + 30), s(ORG["y"] + ORG["h"])],
        fill=INK,
        width=int(1.8 * SC),
    )
    vtext(ORG["x"] + 15, ORG["y"] + ORG["h"] / 2, "Организация", 14, True)
    for lane in LANES:
        d.line(
            [s(ORG["x"] + 30), s(lane["y0"]), s(POOL_X1), s(lane["y0"])],
            fill=INK,
            width=int(1.3 * SC),
        )
        vtext(ORG["x"] + 45, (lane["y0"] + lane["y1"]) / 2, lane["name"], 12, True)
        d.line(
            [s(ORG["x"] + 60), s(lane["y0"]), s(ORG["x"] + 60), s(lane["y1"])],
            fill=INK,
            width=int(1.3 * SC),
        )
    # событийный подпроцесс
    x, y, w, h = SUB["x"], SUB["y"], SUB["w"], SUB["h"]
    d.rounded_rectangle(
        [s(x), s(y), s(x + w), s(y + h)],
        radius=int(8 * SC),
        fill="white",
        outline=INK,
        width=int(1.5 * SC),
    )
    center_text(d, x + 215, y + 12, "Отзыв заявления (событийный подпроцесс)", 10.5, bold=True)
    # потоки
    for f in SEQ:
        wps = f[3]
        d.line([(s(px), s(py)) for px, py in wps], fill=INK, width=int(1.6 * SC), joint="curve")
        arrow_head(d, wps[-2], wps[-1])
        if f[4] and f[5]:
            cx, cy, _, _ = f[5]
            center_text(d, cx, cy, f[4], 10, fill=BLUE)
    for mid, _, _, wps, name, lab in MSG:
        dashed(d, wps)
        circle(d, wps[0][0], wps[0][1], 3.5, 1.2)
        arrow_head(d, wps[-2], wps[-1], hollow=True)
        cx, cy, _, _ = lab
        center_text(d, cx, cy, name, 10, fill=BLUE)
    # узлы
    for n in NODES.values():
        draw_node(d, n)
        draw_label(d, n)
    img.save(path)


if __name__ == "__main__":
    with open(os.path.join(HERE, "leave_process.bpmn"), "w", encoding="utf-8") as fh:
        fh.write(build_xml())
    draw_png(os.path.join(HERE, "leave_process.png"))
    print("OK: leave_process.bpmn, leave_process.png")
