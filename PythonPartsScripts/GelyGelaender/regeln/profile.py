"""Handlaufprofile – 1:1 aus Gely (HANDLAUF, handlaufGeteilt, handlaufUngeteilt,
handlaufHA85, abrunden).

Konturen in Querschnittskoordinaten [y quer, z über Oberkante Handlauf];
z ist nach unten negativ, z = 0 ist der First. Punkte sind Listen [y, z].
"""
from __future__ import annotations

import math

Kontur = list[list[float]]


def abrunden(pkte: list[list[float]]) -> Kontur:
    """Ecken eines Polygons [y, z, r] mit Radius r abrunden (r = 0: scharf), der
    Bogen in Schritten von höchstens 15°. Ist ein Schenkel zu kurz, wird der
    Radius so weit verkleinert, dass er passt."""
    n, aus = len(pkte), []
    for i in range(n):
        py, pz, r = pkte[i]
        a, b = pkte[(i + n - 1) % n], pkte[(i + 1) % n]
        ux, uz, vx, vz = a[0] - py, a[1] - pz, b[0] - py, b[1] - pz
        lu, lv = math.hypot(ux, uz), math.hypot(vx, vz)
        ux /= lu
        uz /= lu
        vx /= lv
        vz /= lv
        th = math.acos(max(-1.0, min(1.0, ux * vx + uz * vz)))     # Winkel zwischen den Schenkeln
        if not r or th > math.pi - 1e-6:
            aus.append([py, pz])
            continue
        d, rr = r / math.tan(th / 2), r
        dmax = min(lu, lv) / 2
        if d > dmax:
            d = dmax
            rr = d * math.tan(th / 2)
        bx, bz = ux + vx, uz + vz
        bl, m = math.hypot(bx, bz), rr / math.sin(th / 2)
        cy, cz = py + bx / bl * m, pz + bz / bl * m
        w1 = math.atan2(pz + uz * d - cz, py + ux * d - cy)
        dw = math.atan2(pz + vz * d - cz, py + vx * d - cy) - w1
        while dw > math.pi:
            dw -= 2 * math.pi
        while dw < -math.pi:
            dw += 2 * math.pi
        # Bei 90° ist |dw|/15° genau 6. Die Winkelfunktionen von Python und
        # JavaScript weichen in der letzten Stelle ab; ohne die kleine Toleranz
        # ergäbe 6,000000000000003 hier sieben Schritte statt sechs wie in Gely.
        s = max(2, math.ceil(abs(dw) / (math.pi / 12) - 1e-9))
        for j in range(s + 1):
            w = w1 + dw * j / s
            aus.append([cy + rr * math.cos(w), cz + rr * math.sin(w)])
    return aus


def handlauf_geteilt() -> dict:
    """Geteilter Handlauf nach Gel 10: Oberteil ⊏ 18/25/120/25/18×4, Unterteil
    ⊏ 15/50/80/50/15×4. Oben dachförmig (13 % je Seite), Biegungen innen 4,
    außen 8 – beides nicht bemaßt, sondern abgegriffen."""
    k, t, ri, ra = 0.13, 4, 4, 8
    tn = t * math.sqrt(1 + k * k)                 # Blechdicke lotrecht durch die Dachfläche

    def zo(y: float) -> float:                    # Oberseite Oberteil
        return -k * abs(y)

    def zi(y: float) -> float:                    # Unterseite Oberteil
        return zo(y) - tn

    a = 60
    ai, lp, zs = a - t, a - 18, zo(a) - 25
    ober = [[-a, zo(a), ra], [0, 0, ra], [a, zo(a), ra], [a, zs, ra], [lp, zs, 0], [lp, zs + t, 0], [ai, zs + t, ri],
            [ai, zi(ai), ri], [0, -tn, ri], [-ai, zi(ai), ri], [-ai, zs + t, ri], [-lp, zs + t, 0], [-lp, zs, 0],
            [-a, zs, ra]]
    b = 40
    bi, lu, zb = b - t, b - 15, zi(b) - 50
    unter = [[-b, zb, ra], [b, zb, ra], [b, zi(b), ra], [lu, zi(lu), 0], [lu, zi(lu) - tn, 0], [bi, zi(bi) - tn, ri],
             [bi, zb + t, ri], [-bi, zb + t, ri], [-bi, zi(bi) - tn, ri], [-lu, zi(lu) - tn, 0], [-lu, zi(lu), 0],
             [-b, zi(b), ra]]
    return {"hoehe": -zb,
            "teile": [{"name": "Handlauf Oberteil", "oben": 0, "kontur": abrunden(ober)},
                      {"name": "Handlauf Unterteil", "oben": 0, "kontur": abrunden(unter)}]}


def handlauf_ungeteilt(w: float, wu: float, s: float, r: float) -> dict:
    """Ungeteilter Handlauf nach Gel 5, geschlossenes Hohlprofil mit Schulter:
    Breite oben w, unten wu, Schulterhöhe s, Halshöhe r, Wand 4, Dach 9 %.
    Die Kontur ist {"aussen": …, "innen": …}."""
    k, t, ri, ra = 0.09, 4, 4, 8
    tn = t * math.sqrt(1 + k * k)

    def zo(y: float) -> float:
        return -k * abs(y)

    def zi(y: float) -> float:
        return zo(y) - tn

    a, b = w / 2, wu / 2
    zu = zo(a) - s
    zb = zu - r
    aussen = [[-a, zo(a), ra], [0, 0, ra], [a, zo(a), ra], [a, zu, ra], [b, zu, ri], [b, zb, ra],
              [-b, zb, ra], [-b, zu, ri], [-a, zu, ra]]
    innen = [[-a + t, zi(a - t), ri], [0, -tn, ri], [a - t, zi(a - t), ri], [a - t, zu + t, ri], [b - t, zu + t, ra],
             [b - t, zb + t, ri], [-b + t, zb + t, ri], [-b + t, zu + t, ra], [-a + t, zu + t, ri]]
    return {"hoehe": -zb, "breite": w,
            "teile": [{"name": "Handlauf", "oben": 0, "kontur": {"aussen": abrunden(aussen), "innen": abrunden(innen)}}]}


def handlauf_ha85() -> dict:
    """Handlaufprofil HA 85 der GFK-Geländer (Umriss der Endkappe nach A-GEL 41):
    Breite 86, Höhe 87, Oberseite Bogen R 70,5, innen R 64,8, Ecken R 5. Es
    umgreift das Hohlprofil 75×75 von oben; ueber ist, wie weit es darüber steht."""
    B, H, Ra, Ri, r = 43, 87, 70.5, 64.8, 5
    c = H - Ra                                    # Bogenmittelpunkt über Unterkante
    hl, rp = 37.5, 5                              # Hohlprofil 75: halbe Breite, Außenradius
    zi = c + math.sqrt(Ri * Ri - hl * hl)         # innerer Bogen an der Flanke

    def bogen(cy: float, cz: float, rad: float, w1: float, w2: float, n: int) -> list[list[float]]:
        return [[cy + rad * math.cos(w1 + (w2 - w1) * k / n), cz + rad * math.sin(w1 + (w2 - w1) * k / n)]
                for k in range(n + 1)]

    fz = c + math.sqrt((Ra - r) ** 2 - (B - r) ** 2)
    wT = math.atan2(fz - c, B - r)
    pkte = [
        *reversed(bogen(-B + r, r, r, math.pi, 1.5 * math.pi, 6)),
        *bogen(-B + r, fz, r, math.pi, math.pi - wT, 6),
        *bogen(0, c, Ra, math.pi - wT, wT, 24),
        *bogen(B - r, fz, r, wT, 0, 6),
        *bogen(B - r, r, r, 0, -0.5 * math.pi, 6),
        [hl, 0], [hl, zi],
        *bogen(0, c, Ri, math.atan2(zi - c, hl), math.atan2(zi - c, -hl), 24),
        [-hl, zi], [-hl, 0],
    ]
    top = c + math.sqrt((Ri - rp) ** 2 - (hl - rp) ** 2) + rp
    return {"ueber": H - top, "hoehe": H, "kontur": [[y, z - H] for y, z in pkte]}


HANDLAUF = {
    "geteilt": handlauf_geteilt(),                              # Gel 3, 4, 6 nach Gel 10
    "ungeteilt": handlauf_ungeteilt(120, 65, 28, 23),           # Gel 5, 120 mm
    "ungeteiltKlein": handlauf_ungeteilt(80, 45, 30, 12),       # Gel 5, 80 mm
}

HA85 = handlauf_ha85()
