LAYOUT = ["N1 N2 E1 E2", "N3 N4 E3 E4", "W1 W2 S1 S2", "W3 W4 S3 S4"]
GRID = {t: (r, c) for r, row in enumerate(LAYOUT) for c, t in enumerate(row.split())}
CONTINENTS = {name: (tuple(t for t in GRID if t[0] == name[0]), bonus)
              for name, bonus in (("North", 3), ("East", 2), ("West", 2), ("South", 2))}
EDGES = [tuple(e.split("-")) for e in ("N1-N3 N3-N4 N4-N2 E1-E3 E3-E4 E4-E2 W3-W1 W1-W2 W2-W4 S2-S1 S1-S3 S3-S4 "
                                       "N2-E1 N3-W1 N4-S1 W4-S3").split()]
TERRITORIES = sorted(GRID)
ADJ = {t: sorted({b for a, b in EDGES if a == t} | {a for a, b in EDGES if b == t}) for t in TERRITORIES}
_AT = {rc: t for t, rc in GRID.items()}
SLOT = 9


def distance(a, b):
    seen, frontier, d = {a}, {a}, 0
    while frontier:
        if b in frontier:
            return d
        frontier = {n for t in frontier for n in ADJ[t]} - seen
        seen |= frontier
        d += 1
    return None


def render(cell):
    rows, width = len(LAYOUT), SLOT * len(LAYOUT[0].split())
    lines = []
    for r in range(rows):
        line, gap = [" "] * width, [" "] * width
        for t, (rr, c) in GRID.items():
            if rr != r:
                continue
            x, text = c * SLOT, cell(t)
            line[x:x + len(text)] = text
            if _AT.get((r, c + 1)) in ADJ[t]:
                line[x + len(text) + 1:(c + 1) * SLOT - 1] = "-" * (SLOT - len(text) - 2)
            if _AT.get((r + 1, c)) in ADJ[t]:
                gap[x] = "|"
            if _AT.get((r + 1, c + 1)) in ADJ[t]:
                gap[x + 6] = "\\"
            if _AT.get((r + 1, c - 1)) in ADJ[t]:
                gap[x - 3] = "/"
        lines.append("".join(line).rstrip())
        if r < rows - 1:
            lines.append("".join(gap).rstrip())
    return "\n".join(lines)
