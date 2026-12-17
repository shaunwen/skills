#!/usr/bin/env python3
"""Draw a Buzan-style radiant mind map as a standalone SVG.

Usage: buzan_mindmap.py <map.json> <out.svg>

map.json:
{
  "center": {"title": "BRAIN HEALTH", "icon": "🧠"},
  "branches": [
    {"word": "EXERCISE", "icon": "🏃", "color": "#d7263d",
     "children": [{"word": "mood", "icon": "😊", "children": [{"word": "2 hours"}]}]}
  ]
}

Branches run clockwise from the top right. "icon" is an emoji and is optional, as is "color".
Every "word" is one key word. An optional top-level "links" list draws arrows between branches:
  "links": [{"from": "stress/reversible", "to": "exercise", "label": "optional"}]
Each end is a slash-separated path of words from a main branch outward, matched without case.
The spec is stored in the SVG's <metadata> element, so a map can be regenerated from its own file.
"""
import json
import math
import sys
from html import escape

PALETTE = ["#d7263d", "#e8710a", "#1f8f3a", "#1e6fd9", "#7a3fb5", "#d4308e", "#0a8f99", "#8d5a2b"]
FONT = "'Kalam','Chalkboard SE','Marker Felt','Comic Sans MS',cursive"
INK = "#1d1d1f"
PAPER = "#ffffff"
CORE_FILL = "#fff6cf"

ROW = 34
BRANCH_GAP = 26
MIN_BRANCH_BLOCK = 88
CORE_RY = 66
SAMPLES = 48
MAX_WORDS_PER_LINE = 1
MAX_WORD_TILT_DEG = 20
MAX_MAIN_BRANCHES = 8
ONLY_TWIG_LIFT = 10

MAIN = {"font": 25, "weight": 700}
SUB = {"font": 19, "weight": 700, "stroke": 4.2, "curve": 58}
TWIG = {"font": 16, "weight": 400, "stroke": 2.4, "curve": 38}
LINK = {"stroke": 2.6, "dash": "7 6", "head": 12, "font": 14}

NARROW = set("iljtf.,:;'|!()- ")
WIDE = set("mwMW%@")


def text_width(text, size):
    width = 0.0
    for ch in text:
        if ord(ch) > 0x2000:
            width += 1.05
        elif ch in NARROW:
            width += 0.3
        elif ch in WIDE:
            width += 0.78
        elif ch.isupper() or ch.isdigit():
            width += 0.62
        else:
            width += 0.48
    return width * size


class Node:
    def __init__(self, raw, depth, color):
        word = str(raw["word"]).strip()
        self.word = word.upper() if depth == 1 else word
        self.icon = raw.get("icon", "")
        self.depth = depth
        self.color = raw.get("color", color)
        self.children = [Node(child, depth + 1, self.color) for child in raw.get("children", [])]
        self.y = 0.0
        self.anchor = (0.0, 0.0)
        self.word_path = []

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


class Bounds:
    def __init__(self):
        self.x0 = self.y0 = math.inf
        self.x1 = self.y1 = -math.inf

    def add(self, x, y, pad=0.0):
        self.x0 = min(self.x0, x - pad)
        self.x1 = max(self.x1, x + pad)
        self.y0 = min(self.y0, y - pad)
        self.y1 = max(self.y1, y + pad)


def assign_rows(node, cursor):
    if not node.children:
        node.y = cursor
        return cursor + ROW
    for child in node.children:
        cursor = assign_rows(child, cursor)
    node.y = (node.children[0].y + node.children[-1].y) / 2
    return cursor


def layout_side(branches):
    cursor = 0.0
    for branch in branches:
        start = cursor
        cursor = assign_rows(branch, cursor)
        used = cursor - start
        if used < MIN_BRANCH_BLOCK:
            shift = (MIN_BRANCH_BLOCK - used) / 2
            for node in branch.walk():
                node.y += shift
            cursor = start + MIN_BRANCH_BLOCK
        cursor += BRANCH_GAP
    ys = [node.y for branch in branches for node in branch.walk()]
    if not ys:
        return
    offset = (min(ys) + max(ys)) / 2
    for branch in branches:
        for node in branch.walk():
            node.y -= offset


def cubic_point(p0, p1, p2, p3, t):
    u = 1 - t
    return (
        u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
        u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
    )


def cubic_tangent(p0, p1, p2, p3, t):
    u = 1 - t
    dx = 3 * u * u * (p1[0] - p0[0]) + 6 * u * t * (p2[0] - p1[0]) + 3 * t * t * (p3[0] - p2[0])
    dy = 3 * u * u * (p1[1] - p0[1]) + 6 * u * t * (p2[1] - p1[1]) + 3 * t * t * (p3[1] - p2[1])
    length = math.hypot(dx, dy) or 1.0
    return dx / length, dy / length


def main_branch_samples(side, reach, y):
    angle = math.atan2(y, side * reach)
    p0 = (38 * math.cos(angle), 26 * math.sin(angle))
    p3 = (side * reach, y)
    dx, dy = p3[0] - p0[0], p3[1] - p0[1]
    settle = 8 if dy <= 0 else -8
    p1 = (p0[0] + dx * 0.10, p0[1] + dy * 0.88 - 14)
    p2 = (p0[0] + dx * 0.45, p3[1] + settle)
    samples = []
    for i in range(SAMPLES + 1):
        t = i / SAMPLES
        point = cubic_point(p0, p1, p2, p3, t)
        tx, ty = cubic_tangent(p0, p1, p2, p3, t)
        up = (ty, -tx) if tx * side >= 0 else (-ty, tx)
        if up[1] > 0:
            up = (-up[0], -up[1])
        tilt = math.degrees(math.atan2(abs(ty), abs(tx)))
        samples.append({"p": point, "up": up, "w": 20 - 14 * t**0.8, "tilt": tilt})
    return samples


def first_visible_index(samples, core_rx):
    for index, sample in enumerate(samples):
        x, y = sample["p"]
        if (x / (core_rx + 10)) ** 2 + (y / (CORE_RY + 10)) ** 2 > 1:
            return index
    return len(samples) - 1


def polyline_length(points):
    return sum(math.dist(points[i], points[i + 1]) for i in range(len(points) - 1))


def upright_run_index(samples, start):
    index = len(samples) - 1
    while index > start and samples[index - 1]["tilt"] <= MAX_WORD_TILT_DEG:
        index -= 1
    return index


def fit_main_branch(side, y, base_reach, word, core_rx):
    need = text_width(word, MAIN["font"]) + 26
    reach = base_reach
    for _ in range(80):
        samples = main_branch_samples(side, reach, y)
        run = upright_run_index(samples, first_visible_index(samples, core_rx))
        if polyline_length([s["p"] for s in samples[run:]]) >= need:
            break
        reach += 12
    return samples, run


def quadratic_point(a, c, b, t):
    u = 1 - t
    return (u * u * a[0] + 2 * u * t * c[0] + t * t * b[0], u * u * a[1] + 2 * u * t * c[1] + t * t * b[1])


def fmt(value):
    return f"{value:.1f}".rstrip("0").rstrip(".")


def path_through(points):
    return "M" + "L".join(f"{fmt(x)} {fmt(y)}" for x, y in points)


def text_el(x, y, content, size, weight, fill, anchor="start"):
    return (
        f'<text x="{fmt(x)}" y="{fmt(y)}" style="font-size:{size}px;font-weight:{weight};'
        f'fill:{fill};text-anchor:{anchor}">{escape(content)}</text>'
    )


class MindMap:
    def __init__(self, spec, uid="bzm"):
        self.spec = spec
        self.title = str(spec["center"]["title"]).strip()
        self.center_icon = spec["center"].get("icon", "")
        self.uid = uid
        self.branches = [
            Node(raw, 1, PALETTE[index % len(PALETTE)]) for index, raw in enumerate(spec["branches"])
        ]
        self.core_rx = max(104.0, text_width(self.title, 24) / 2 + 30)
        self.bounds = Bounds()
        self.defs = []
        self.under = []
        self.over = []

    def warnings(self):
        found = []
        if not 3 <= len(self.branches) <= MAX_MAIN_BRANCHES:
            found.append(f"{len(self.branches)} main branches; a Buzan map reads best with 3 to {MAX_MAIN_BRANCHES}")
        for branch in self.branches:
            for node in branch.walk():
                words = len(node.word.split())
                if words > MAX_WORDS_PER_LINE:
                    found.append(f'"{node.word}" has {words} words; use one key word per line')
        return found

    def sides(self):
        right_count = math.ceil(len(self.branches) / 2)
        right = self.branches[:right_count]
        left = list(reversed(self.branches[right_count:]))
        return right, left

    def draw_main(self, branch, side, half_height, index):
        base_reach = 255 - 55 * min(1.0, abs(branch.y) / half_height)
        samples, run = fit_main_branch(side, branch.y, base_reach, branch.word, self.core_rx)
        left_edge = [(s["p"][0] + s["up"][0] * s["w"] / 2, s["p"][1] + s["up"][1] * s["w"] / 2) for s in samples]
        right_edge = [(s["p"][0] - s["up"][0] * s["w"] / 2, s["p"][1] - s["up"][1] * s["w"] / 2) for s in samples]
        outline = path_through(left_edge + right_edge[::-1]) + "Z"
        self.under.append(f'<path d="{outline}" fill="{branch.color}"/>')

        word_run = samples[run:]
        lifted = [
            (s["p"][0] + s["up"][0] * (s["w"] / 2 + 5), s["p"][1] + s["up"][1] * (s["w"] / 2 + 5)) for s in word_run
        ]
        if side < 0:
            lifted.reverse()
        branch.word_path = lifted
        middle = word_run[len(word_run) // 2]
        rise = middle["w"] / 2 + MAIN["font"] + 12
        branch.anchor = (middle["p"][0] + middle["up"][0] * rise, middle["p"][1] + middle["up"][1] * rise)
        path_id = f"{self.uid}-w{index}"
        self.defs.append(f'<path id="{path_id}" d="{path_through(lifted)}" fill="none"/>')
        self.over.append(
            f'<text style="font-size:{MAIN["font"]}px;font-weight:{MAIN["weight"]};fill:{branch.color};'
            f'text-anchor:middle;letter-spacing:0.5px"><textPath href="#{path_id}" startOffset="50%">'
            f"{escape(branch.word)}</textPath></text>"
        )
        for x, y in lifted:
            self.bounds.add(x, y, MAIN["font"])

        if branch.icon:
            drop = middle["w"] / 2 + 24
            x = middle["p"][0] - middle["up"][0] * drop
            y = middle["p"][1] - middle["up"][1] * drop
            self.over.append(
                f'<text x="{fmt(x)}" y="{fmt(y)}" style="font-size:32px;fill:{INK};text-anchor:middle;'
                f'dominant-baseline:central">{escape(branch.icon)}</text>'
            )
            self.bounds.add(x, y, 18)

        self.draw_children(branch, samples[-1]["p"], side)

    def draw_children(self, node, origin, side):
        only_twig = len(node.children) == 1 and node.depth == 2
        for child in node.children:
            style = SUB if child.depth == 2 else TWIG
            ox, oy = origin
            row_y = child.y - ONLY_TWIG_LIFT if only_twig else child.y
            jx = ox + side * style["curve"]
            word_width = text_width(child.word, style["font"])
            icon_width = style["font"] * 1.3 if child.icon else 0
            ex = jx + side * (word_width + icon_width + 14)
            bend = style["curve"] * 0.5
            self.under.append(
                f'<path d="M{fmt(ox)} {fmt(oy)}C{fmt(ox + side * bend)} {fmt(oy)} {fmt(jx - side * bend)} '
                f'{fmt(row_y)} {fmt(jx)} {fmt(row_y)}H{fmt(ex)}" fill="none" stroke="{child.color}" '
                f'stroke-width="{style["stroke"]}" stroke-linecap="round" stroke-linejoin="round"/>'
            )
            anchor = "start" if side > 0 else "end"
            parts = [child.word, child.icon] if side > 0 else [child.icon, child.word]
            label = " ".join(part for part in parts if part)
            self.over.append(
                text_el(jx + side * 6, row_y - 7, label, style["font"], style["weight"], child.color, anchor)
            )
            child.anchor = (jx + side * (6 + (word_width + icon_width) / 2), row_y - style["font"] - 9)
            self.bounds.add(jx, row_y - style["font"] - 8)
            self.bounds.add(ex, row_y + 6)
            self.draw_children(child, (ex, row_y), side)

    def find(self, path):
        nodes = self.branches
        found = None
        for word in [part.strip().lower() for part in path.split("/")]:
            found = next((node for node in nodes if node.word.lower() == word), None)
            if found is None:
                raise ValueError(f'link end "{path}" not found: no branch "{word}"')
            nodes = found.children
        return found

    def draw_links(self):
        for link in self.spec.get("links", []):
            source, target = self.find(link["from"]), self.find(link["to"])
            a, b = source.anchor, target.anchor
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            away = math.hypot(*mid)
            out = (mid[0] / away, mid[1] / away) if away > 30 else (0.0, -1.0)
            bulge = 0.28 * math.dist(a, b) + 36
            control = (mid[0] + out[0] * bulge, mid[1] + out[1] * bulge)
            heading = math.atan2(b[1] - control[1], b[0] - control[0])
            head = LINK["head"]
            neck = (b[0] - math.cos(heading) * head * 0.8, b[1] - math.sin(heading) * head * 0.8)
            wings = [
                (b[0] - math.cos(heading + spread) * head, b[1] - math.sin(heading + spread) * head)
                for spread in (0.42, -0.42)
            ]
            self.under.append(
                f'<path class="bzm-link" d="M{fmt(a[0])} {fmt(a[1])}Q{fmt(control[0])} {fmt(control[1])} '
                f'{fmt(neck[0])} {fmt(neck[1])}" fill="none" stroke="{source.color}" stroke-width="{LINK["stroke"]}" '
                f'stroke-dasharray="{LINK["dash"]}" stroke-linecap="round"/>'
            )
            self.under.append(
                f'<path class="bzm-arrow" d="{path_through([b, wings[0], wings[1]])}Z" fill="{source.color}"/>'
            )
            for step in range(11):
                self.bounds.add(*quadratic_point(a, control, b, step / 10), pad=10)
            if link.get("label"):
                top = quadratic_point(a, control, b, 0.5)
                self.over.append(
                    text_el(top[0] + out[0] * 10, top[1] + out[1] * 10, link["label"], LINK["font"], 400, source.color, "middle")
                )
                self.bounds.add(top[0] + out[0] * 10, top[1] + out[1] * 10, LINK["font"] * 3)

    def draw_core(self):
        rx = self.core_rx
        ring = self.branches[0].color if self.branches else INK
        accent = self.branches[len(self.branches) // 2].color if self.branches else INK
        self.over.append(f'<ellipse cx="0" cy="0" rx="{fmt(rx)}" ry="{CORE_RY}" fill="{CORE_FILL}" stroke="{ring}" stroke-width="6"/>')
        self.over.append(
            f'<ellipse cx="0" cy="0" rx="{fmt(rx - 9)}" ry="{CORE_RY - 9}" fill="none" stroke="{accent}" '
            f'stroke-width="2.5" stroke-dasharray="2 7" stroke-linecap="round"/>'
        )
        title_y = 8
        if self.center_icon:
            self.over.append(
                f'<text x="0" y="-16" style="font-size:44px;fill:{INK};text-anchor:middle;dominant-baseline:central">'
                f"{escape(self.center_icon)}</text>"
            )
            title_y = 36
        self.over.append(text_el(0, title_y, self.title, 24, 700, INK, "middle"))
        self.bounds.add(-rx, -CORE_RY, 8)
        self.bounds.add(rx, CORE_RY, 8)

    def outline(self):
        lines = [self.title]
        for branch in self.branches:
            for node in branch.walk():
                lines.append("  " * node.depth + node.word)
        for link in self.spec.get("links", []):
            lines.append(f'link: {link["from"]} -> {link["to"]}')
        return "\n".join(lines)

    def render(self):
        right, left = self.sides()
        layout_side(right)
        layout_side(left)
        half_height = max([abs(b.y) for b in self.branches] + [1.0])
        for index, branch in enumerate(self.branches):
            self.draw_main(branch, 1 if branch in right else -1, half_height, index)
        self.draw_links()
        self.draw_core()

        margin = 28
        x0, y0 = self.bounds.x0 - margin, self.bounds.y0 - margin
        width, height = self.bounds.x1 - self.bounds.x0 + 2 * margin, self.bounds.y1 - self.bounds.y0 + 2 * margin
        return "\n".join(
            [
                f'<svg xmlns="http://www.w3.org/2000/svg" class="bzm" viewBox="{fmt(x0)} {fmt(y0)} {fmt(width)} {fmt(height)}" '
                f'width="{fmt(width)}" height="{fmt(height)}" role="img" aria-labelledby="{self.uid}-t {self.uid}-d">',
                f'<title id="{self.uid}-t">Mind map: {escape(self.title)}</title>',
                f'<desc id="{self.uid}-d">{escape(self.outline())}</desc>',
                f"<metadata>{escape(json.dumps(self.spec, ensure_ascii=False))}</metadata>",
                f"<style>.bzm text{{font-family:{FONT}}}</style>",
                f'<rect x="{fmt(x0)}" y="{fmt(y0)}" width="{fmt(width)}" height="{fmt(height)}" rx="14" fill="{PAPER}"/>',
                "<defs>" + "".join(self.defs) + "</defs>",
                *self.under,
                *self.over,
                "</svg>",
            ]
        )


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8") as handle:
        spec = json.load(handle)
    mind_map = MindMap(spec)
    for warning in mind_map.warnings():
        print(f"warning: {warning}", file=sys.stderr)
    try:
        svg = mind_map.render()
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    with open(argv[2], "w", encoding="utf-8") as handle:
        handle.write(svg + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
