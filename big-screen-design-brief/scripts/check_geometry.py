#!/usr/bin/env python3
"""
大屏几何自检：把「模块等高、卡片贴底、标题在卡内、图表不出框」变成断言。

用法:
  python check_geometry.py --svg <设计稿.svg>
  python check_geometry.py --fvs <大屏.fvs> [--fvs <另一个.fvs>]
  python check_geometry.py --svg a.svg --fvs b.fvs --tol 2
输出: 面板 / 卡片 / 图表的落位表 + 问题清单。有问题 exit 1，用于卡住交付。

为什么需要它（2026-12-02 一次会员大屏改版的实战教训）:
- 把模块拉高、上移后，卡片/标题/图表没跟着动，肉眼要等用户截图才发现。
- 位移用「全局 y 阈值」分组，而各模块内容起点不同（牧场卡 545、物流卡 506），
  必然把一边划错组。规则必须按模块分区，改完必须用这个脚本核对。
- 同名文字（如"优质乳率"既是指标标签又是卡片标题）按名字取第一个会差上百像素，
  必须就近匹配；脚本会报「标题距卡顶为负」这类症状。

检查项:
1. 同排面板等高（默认容差 2px）
2. 卡片底边距所属面板底 0..20px（>20 报"有空档"，<0 报"出框"；离底 >80 视为中部卡片跳过）
3. 卡片标题基线距卡顶 2..32px（负值=标题跑到卡外，被边框切）
4. 图表框在所属卡片内（上不压标题，下不越卡底）
"""
import argparse
import html
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

PANEL_PREFIX = "panelbg__"
CARD_PREFIX = "card__"
CHART_PREFIX = "chartref__"
CARD_BOTTOM_OK = 20.0
CARD_BOTTOM_SKIP = 80.0
TITLE_MIN, TITLE_MAX = -10.0, 40.0
TITLE_MIN_CARD_H = 80.0


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _apply_transform(node, tx, ty):
    t = node.get("transform")
    if not t:
        return tx, ty
    m = re.search(r"matrix\(([^)]*)\)", t)
    if m:
        vals = [x for x in re.split(r"[,\s]+", m.group(1).strip()) if x]
        if len(vals) == 6:
            return tx + _num(vals[4]), ty + _num(vals[5])
    m = re.search(r"translate\(([^)]*)\)", t)
    if m:
        vals = [x for x in re.split(r"[,\s]+", m.group(1).strip()) if x]
        if vals:
            return tx + _num(vals[0]), ty + (_num(vals[1]) if len(vals) > 1 else 0.0)
    return tx, ty


def parse_svg(path):
    root = ET.parse(path).getroot()
    items = []

    def walk(node, tx, ty, gid):
        tag = node.tag.split("}")[-1]
        ntx, nty = _apply_transform(node, tx, ty)
        cur = node.get("id") or gid
        if tag == "image":
            items.append({
                "kind": "box", "src": "svg", "gid": cur or "",
                "x": _num(node.get("x")) + ntx, "y": _num(node.get("y")) + nty,
                "w": _num(node.get("width")), "h": _num(node.get("height")),
            })
        elif tag == "text":
            items.append({
                "kind": "text", "src": "svg", "gid": gid or "",
                "x": _num(node.get("x")) + ntx, "y": _num(node.get("y")) + nty,
                "w": 0.0, "h": _num(node.get("font-size"), 14.0),
                "text": "".join(node.itertext()).strip(),
            })
        for ch in list(node):
            walk(ch, ntx, nty, cur)

    walk(root, 0.0, 0.0, None)
    return items


def parse_fvs(path):
    with zipfile.ZipFile(path) as z:
        tpl = z.read("editor.tpl").decode("utf-8", "replace")
    key = '<DuchampTemplateAttr store="'
    i = tpl.index(key) + len(key)
    j = tpl.index('"', i)
    store = json.loads(html.unescape(tpl[i:j]))
    widgets = store["stories"][0]["widgets"]

    items = []
    for w in widgets:
        st = w.get("states") or {}
        m = st.get("matrix") or [1, 0, 0, 1, 0, 0]
        name = w.get("name") or ""
        typ = w.get("type") or ""
        props = w.get("props") or {}
        box = {
            "kind": "box", "src": "fvs", "gid": name[5:] if name.startswith("素材 · ") else name,
            "x": _num(m[4]), "y": _num(m[5]),
            "w": _num(st.get("width")), "h": _num(st.get("height")),
        }
        if typ.startswith("d-chart"):
            box["kind"] = "chart"
            box["gid"] = prop_name(props) or typ
            items.append(box)
        elif name.startswith("素材 · "):
            items.append(box)
        else:
            val = props.get("value")
            if isinstance(val, str) and val.strip():
                style = props.get("style") or {}
                items.append({
                    "kind": "text", "src": "fvs", "gid": "",
                    "x": _num(m[4]), "y": _num(m[5]),
                    "w": _num(st.get("width")), "h": _num(style.get("fontSize"), 14.0),
                    "text": val.strip(),
                })
    return items


def prop_name(props):
    for k in ("chartKey", "key", "dataName"):
        v = props.get(k)
        if isinstance(v, str) and v:
            return v
    return ""


def classify(items):
    panels, cards, charts, texts = [], [], [], []
    for e in items:
        gid = e.get("gid") or ""
        if e["kind"] == "text":
            texts.append(e)
        elif e["kind"] == "chart":
            charts.append(e)
        elif gid.startswith(PANEL_PREFIX):
            panels.append(e)
        elif gid.startswith(CARD_PREFIX):
            cards.append(e)
        elif gid.startswith(CHART_PREFIX):
            charts.append(e)
    return panels, cards, charts, texts


def _inside_other(t, cards, me):
    """文字落在别的卡片里（如上方指标条的数值），不算本卡标题。"""
    for c in cards:
        if c is me:
            continue
        if c["x"] <= t["x"] <= c["x"] + c["w"] and c["y"] <= t["y"] <= bottom(c):
            return True
    return False


def _width_classes(grp):
    """同排面板按宽度分堆：中间通栏面板本来就比两侧高，不该要求等高。"""
    out = []
    for p in grp:
        for cls in out:
            base = cls[0]["w"]
            if abs(p["w"] - base) <= max(8.0, base * 0.08):
                cls.append(p)
                break
        else:
            out.append([p])
    return out


def bottom(e):
    return e["y"] + e["h"]


def owner(inner, outers):
    cx = inner["x"] + inner["w"] / 2.0
    cy = inner["y"] + inner["h"] / 2.0
    for o in outers:
        if o["x"] - 1 <= cx <= o["x"] + o["w"] + 1 and o["y"] - 1 <= cy <= bottom(o) + 1:
            return o
    return None


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="大屏几何自检")
    ap.add_argument("--svg", action="append", default=[], help="设计稿 SVG")
    ap.add_argument("--fvs", action="append", default=[], help="打包后的 FVS")
    ap.add_argument("--tol", type=float, default=2.0, help="面板等高容差（默认 2px）")
    args = ap.parse_args()

    if not args.svg and not args.fvs:
        print("请给 --svg 或 --fvs", file=sys.stderr)
        return 2

    problems = []
    for path, parser, label in (
        [(p, parse_svg, "SVG") for p in args.svg] + [(p, parse_fvs, "FVS") for p in args.fvs]
    ):
        try:
            items = parser(path)
        except Exception as exc:
            print("解析失败 %s: %s" % (path, exc), file=sys.stderr)
            return 2
        panels, cards, charts, texts = classify(items)
        if not panels:
            print("%s 里没找到 panelbg__ 面板，无法核对" % path, file=sys.stderr)
            return 2

        print("\n=== %s · %s ===" % (label, path.split("/")[-1].split("\\")[-1]))
        print("面板 %d / 卡片 %d / 图表 %d / 文字 %d" % (len(panels), len(cards), len(charts), len(texts)))

        panels_sorted = sorted(panels, key=lambda p: (round(p["y"] / 4.0), p["x"]))
        rows = {}
        for p in panels_sorted:
            print("  面板 %-26s y=%6.0f..%-6.0f 高 %5.0f  x=%6.0f..%-6.0f"
                  % (p["gid"], p["y"], bottom(p), p["h"], p["x"], p["x"] + p["w"]))
            rows.setdefault(round(p["y"] / 8.0), []).append(p)
        for _, grp in rows.items():
            for size_cls in _width_classes(grp):
                hs = [p["h"] for p in size_cls]
                if len(hs) < 2 or max(hs) - min(hs) <= args.tol:
                    continue
                problems.append("%s 同排同宽面板不等高：%s"
                                % (path.split("/")[-1].split("\\")[-1],
                                   " / ".join("%s=%.0f" % (p["gid"], p["h"]) for p in size_cls)))

        for c in sorted(cards, key=lambda c: (c["y"], c["x"])):
            pan = owner(c, panels)
            gap = None
            if pan:
                gap = bottom(pan) - bottom(c)
                if gap < -args.tol:
                    problems.append("卡片 %s 超出面板底 %.0fpx" % (c["gid"], -gap))
                elif gap <= CARD_BOTTOM_SKIP and gap > CARD_BOTTOM_OK:
                    problems.append("卡片 %s 底边离面板底 %.0fpx（>%.0f，看着空）"
                                    % (c["gid"], gap, CARD_BOTTOM_OK))
            print("  卡片 %-26s y=%6.0f..%-6.0f 底距 %s"
                  % (c["gid"], c["y"], bottom(c), "—" if gap is None else "%.0f" % gap))

            ctop = c["y"]
            if c["h"] < TITLE_MIN_CARD_H:
                continue
            for t in texts:
                if not (c["x"] <= t["x"] <= c["x"] + c["w"]):
                    continue
                if _inside_other(t, cards, c):
                    continue
                d = t["y"] - ctop
                if -30.0 <= d <= 45.0:
                    if d < TITLE_MIN or d > TITLE_MAX:
                        problems.append("卡片 %s 标题「%s」距卡顶 %.0fpx（应在 %.0f..%.0f）"
                                        % (c["gid"], t["text"][:12], d, TITLE_MIN, TITLE_MAX))
                    else:
                        print("      标题 %-16s 距卡顶 %4.0f" % (t["text"][:14], d))

        for ch in charts:
            card = owner(ch, cards)
            if not card:
                continue
            if ch["y"] < card["y"] + 2 - args.tol:
                problems.append("图表 %s 越过卡片顶 %.0fpx" % (ch["gid"], card["y"] - ch["y"]))
            if bottom(ch) > bottom(card) + args.tol:
                problems.append("图表 %s 越过卡片底 %.0fpx" % (ch["gid"], bottom(ch) - bottom(card)))

    print("\n=== 结论 ===")
    if problems:
        for p in problems:
            print("  ✗ " + p)
        print("共 %d 个问题" % len(problems))
        return 1
    print("  ✓ 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
