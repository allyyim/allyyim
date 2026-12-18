"""Generate an animated koi swimming over a GitHub-style contribution grid.

The koi grows one size tier per 25 contributions over the past year and gains more colors the
more frequently you commit (active days in the last 30 days + current streak).

Usage:
	GH_TOKEN=... python scripts/generate_koi.py --user allyyim --out assets/koi.svg
	python scripts/generate_koi.py --demo-commits 400 --demo-active-days 18 --demo-streak 5
"""

import argparse
import datetime as dt
import json
import math
import os
import colorsys
import random
import sys
import urllib.request

QUERY = """
query($login: String!) {
  user(login: $login) {
	contributionsCollection {
	  totalCommitContributions
	  restrictedContributionsCount
	  contributionCalendar {
		totalContributions
		weeks { contributionDays { date weekday contributionCount contributionLevel } }
	  }
	}
  }
}
"""

# Koi pattern colors, unlocked in this order as commit frequency increases.
PALETTE = ["#e8461e", "#1c1c1e", "#f2b632", "#ff7f27", "#b3121f", "#9fb7c9", "#4a7ba6"]
BASE_COLOR = "#f8f3ea"

# Pond palette: deep navy water to bright aqua teal.
LEVEL_COLORS = {
	"NONE": "#112240",
	"FIRST_QUARTILE": "#0f4c6b",
	"SECOND_QUARTILE": "#0e7c86",
	"THIRD_QUARTILE": "#1fb5ad",
	"FOURTH_QUARTILE": "#5ef2e0",
}
BG, BORDER, TEXT, MUTED = "#0a1628", "#1d3a5c", "#e6f1ff", "#8fb3d1"

CELL, GAP = 13, 3
STEP = CELL + GAP
HEADER_H = 180  # intro text block above the pond
BOX_TOP = HEADER_H + 34
POND_PAD = 8
GRID_X, GRID_Y = 52, BOX_TOP + POND_PAD + 40
FRAMES = 20
SIZE_TIERS = 10


# --------------------------------------------------------------------------- data

def fetch_stats(user, token):
	body = json.dumps({"query": QUERY, "variables": {"login": user}}).encode()
	req = urllib.request.Request(
		"https://api.github.com/graphql",
		data=body,
		headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
	)
	with urllib.request.urlopen(req, timeout=30) as resp:
		data = json.load(resp)
	if "errors" in data:
		raise RuntimeError(data["errors"])
	cc = data["data"]["user"]["contributionsCollection"]
	weeks = [w["contributionDays"] for w in cc["contributionCalendar"]["weeks"]]
	commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
	return weeks, commits, cc["contributionCalendar"]["totalContributions"]


def demo_weeks(active_days, seed="demo"):
	rng = random.Random(seed)
	today = dt.date.today()
	start = today - dt.timedelta(days=364 + (today.weekday() + 1) % 7)
	weeks, week = [], []
	d = start
	while d <= today:
		recent = (today - d).days < 30
		p = active_days / 30 if recent else 0.15
		count = rng.choice([1, 1, 2, 3, 5, 8]) if rng.random() < p else 0
		level = ("NONE" if count == 0 else "FIRST_QUARTILE" if count <= 1 else "SECOND_QUARTILE"
				 if count <= 2 else "THIRD_QUARTILE" if count <= 4 else "FOURTH_QUARTILE")
		week.append({"date": d.isoformat(), "weekday": (d.weekday() + 1) % 7,
					 "contributionCount": count, "contributionLevel": level})
		if len(week) == 7:
			weeks.append(week)
			week = []
		d += dt.timedelta(days=1)
	if week:
		weeks.append(week)
	return weeks


def activity(weeks):
	days = sorted((d for w in weeks for d in w), key=lambda d: d["date"])
	cutoff = dt.date.today() - dt.timedelta(days=30)
	active_days = sum(1 for d in days if dt.date.fromisoformat(d["date"]) > cutoff and d["contributionCount"] > 0)
	streak = 0
	for i, d in enumerate(reversed(days)):
		if d["contributionCount"] > 0:
			streak += 1
		elif i == 0:
			continue  # no contributions yet today doesn't break the streak
		else:
			break
	return active_days, streak


def compute_traits(contributions, active_days, streak):
	# Koi grows one distinct size tier per 25 contributions (max tier 10 at 250+).
	tier = min(SIZE_TIERS, contributions // 25)
	growth = tier / SIZE_TIERS
	scale = 0.75 + 0.04 * tier
	# sqrt curve so regular (not daily) committers still get a colorful koi
	frequency = min(1.0, math.sqrt(0.75 * (active_days / 30) + 0.25 * min(streak, 30) / 30))
	n_colors = round(frequency * len(PALETTE))
	swim_dur = round(75 - 30 * frequency, 1)
	tail_dur = round(1.9 - 0.7 * frequency, 2)
	level = 1 + round(growth * 4 + frequency * 5)
	return scale, n_colors, swim_dur, tail_dur, level, tier


# --------------------------------------------------------------------------- koi geometry

L = 100.0  # body length (snout to caudal peduncle) in local units
WIDTH_PROFILE = [(0, 0), (0.03, 6.5), (0.1, 10.5), (0.22, 13), (0.38, 13.4),
				 (0.55, 11.8), (0.7, 8.8), (0.85, 5.2), (1.0, 2.8)]


def half_width(s):
	for (s0, w0), (s1, w1) in zip(WIDTH_PROFILE, WIDTH_PROFILE[1:]):
		if s <= s1:
			t = (s - s0) / (s1 - s0)
			t = (1 - math.cos(math.pi * t)) / 2
			return w0 + (w1 - w0) * t
	return WIDTH_PROFILE[-1][1]


def spine(s, phase):
	"""Point on the spine and its unit left-normal at parameter s (0 = snout, 1 = tail)."""
	def pos(u):
		amp = 0.8 + 8.5 * u * u
		return (L / 2 - u * L, amp * math.sin(phase - 2 * math.pi * 0.85 * u))
	p = pos(s)
	a, b = pos(max(0, s - 0.01)), pos(min(1, s + 0.01))
	tx, ty = b[0] - a[0], b[1] - a[1]
	n = math.hypot(tx, ty)
	tx, ty = tx / n, ty / n  # points toward the tail
	return p, (ty, -tx), (tx, ty)


def body_point(s, v, phase):
	s = min(max(s, 0.0), 1.0)
	v = min(max(v, -0.94), 0.94)
	(px, py), (nx, ny), _ = spine(s, phase)
	w = half_width(s) * v
	return px + nx * w, py + ny * w


def fmt(p):
	return f"{p[0]:.1f},{p[1]:.1f}"


def smooth_closed(pts):
	n = len(pts)
	d = [f"M{fmt(pts[0])}"]
	for i in range(n):
		p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
		c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
		c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
		d.append(f"C{fmt(c1)} {fmt(c2)} {fmt(p2)}")
	return " ".join(d) + "Z"


def body_outline(phase):
	samples = [i / 22 for i in range(23)]
	left = [body_point(s, 1, phase) for s in samples]
	right = [body_point(s, -1, phase) for s in reversed(samples)]
	# nudge the snout so it stays rounded instead of pointed
	snout = spine(0, phase)[0]
	return smooth_closed([(snout[0] + 1.5, snout[1])] + left[1:] + right[:-1])


def blob(sc, vc, rs, rv, seed, phase, n=12):
	rng = random.Random(seed)
	wobble = [(rng.uniform(0.1, 0.3), rng.uniform(0, 6.28)) for _ in range(2)]
	pts = []
	for k in range(n):
		a = 2 * math.pi * k / n
		r = 1 + wobble[0][0] * math.sin(2 * a + wobble[0][1]) + wobble[1][0] * math.sin(3 * a + wobble[1][1])
		pts.append(body_point(sc + rs * r * math.cos(a), vc + rv * r * math.sin(a), phase))
	return smooth_closed(pts)


def frame_xy(origin, direction, side, u, w):
	dx, dy = direction
	px, py = -dy * side, dx * side
	return origin[0] + dx * u + px * w, origin[1] + dy * u + py * w


def rotate(v, ang):
	c, s = math.cos(ang), math.sin(ang)
	return v[0] * c - v[1] * s, v[0] * s + v[1] * c


def fin(s_attach, side, length, width, spread, flap, phase, offset):
	(px, py), (nx, ny), tan = spine(s_attach, phase)
	hw = half_width(s_attach) * 0.8
	origin = (px + nx * hw * side, py + ny * hw * side)
	ang = math.radians(spread + flap * math.sin(phase + offset))
	direction = rotate(tan, -ang * side)
	outline, rays = [], []
	n = 14
	for k in range(n):
		a = 2 * math.pi * k / n
		u = length * (1 - math.cos(a)) / 2
		w = width / 2 * math.sin(a) * (0.35 + 0.65 * (u / length) ** 0.7)
		outline.append(frame_xy(origin, direction, -side, u, w))
	for k in range(2, n // 2 - 1):
		a = 2 * math.pi * k / n
		u = length * (1 - math.cos(a)) / 2 * 0.95
		for sign in (1, -1):
			w = sign * width / 2 * math.sin(a) * (0.35 + 0.65 * (u / length) ** 0.7) * 0.9
			rays.append(f"M{fmt(origin)}L{fmt(frame_xy(origin, direction, -side, u, w))}")
	return smooth_closed(outline), "".join(rays)


def tail_fin(phase):
	(px, py), _, tan = spine(1.0, phase)
	lag = 0.35 * math.sin(phase - 2 * math.pi * 1.05)
	direction = rotate(tan, lag)
	shape = [(0, -3), (6, -6.5), (16, -12), (27, -17), (36, -19), (33, -11), (24, -3),
			 (22, 0), (24, 3), (33, 11), (36, 19), (27, 17), (16, 12), (6, 6.5), (0, 3)]
	flutter = lambda u: 4.5 * (u / 36) ** 1.6 * math.sin(phase - 2 * math.pi * 1.3)
	pts = [frame_xy((px, py), direction, 1, u, w + flutter(u)) for u, w in shape]
	rays = "".join(
		f"M{fmt((px, py))}L{fmt(frame_xy((px, py), direction, 1, u * 0.95, w * 0.95 + flutter(u)))}"
		for u, w in [(27, -17), (36, -19), (30, -10), (22, -1), (22, 1), (30, 10), (36, 19), (27, 17)]
	)
	return smooth_closed(pts), rays


def eye(side, phase):
	c = body_point(0.085, 0.72 * side, phase)
	return smooth_closed([(c[0] + 1.9 * math.cos(a), c[1] + 1.9 * math.sin(a))
						  for a in (2 * math.pi * k / 8 for k in range(8))])


def barbels(phase):
	d = ""
	for side in (1, -1):
		a = body_point(0.025, 0.55 * side, phase)
		_, (nx, ny), tan = spine(0.02, phase)
		end = (a[0] - tan[0] * 5 + nx * side * 7, a[1] - tan[1] * 5 + ny * side * 7)
		ctrl = (a[0] - tan[0] * 3 + nx * side * 2, a[1] - tan[1] * 3 + ny * side * 2)
		d += f"M{fmt(a)}Q{fmt(ctrl)} {fmt(end)}"
	return d


def dorsal_line(phase):
	pts = [spine(s / 10, phase)[0] for s in range(3, 9)]
	return "M" + "L".join(fmt(p) for p in pts)


def animated_path(frames, dur, **attrs):
	attr = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
	values = ";".join(frames + [frames[0]])
	return (f'<path d="{frames[0]}" {attr}><animate attributeName="d" dur="{dur}s" '
			f'repeatCount="indefinite" values="{values}"/></path>')


def koi_layers(colors, tail_dur, seed):
	phases = [2 * math.pi * i / FRAMES for i in range(FRAMES)]
	rng = random.Random(seed)
	fin_tint = colors[0] if colors else "#e9d6bd"
	fin_fill = "#f4ede3"

	def anim(fn, **attrs):
		return animated_path([fn(p) for p in phases], tail_dur, **attrs)

	layers = []
	# fins sit under the body
	for side in (1, -1):
		layers.append(anim(lambda p: fin(0.24, side, 22, 15, 55, 22, p, 1.2 * side)[0],
						   fill=fin_fill, fill_opacity="0.42", stroke=fin_fill, stroke_opacity="0.5", stroke_width="0.6"))
		layers.append(anim(lambda p: fin(0.24, side, 22, 15, 55, 22, p, 1.2 * side)[1],
						   fill="none", stroke=fin_tint, stroke_opacity="0.55", stroke_width="0.5"))
		layers.append(anim(lambda p: fin(0.6, side, 11, 8, 40, 12, p, 2.0)[0],
						   fill=fin_fill, fill_opacity="0.42"))
	layers.append(anim(lambda p: tail_fin(p)[0], fill=fin_fill, fill_opacity="0.45",
					   stroke=fin_fill, stroke_opacity="0.55", stroke_width="0.6"))
	layers.append(anim(lambda p: tail_fin(p)[1], fill="none", stroke=fin_tint,
					   stroke_opacity="0.55", stroke_width="0.5"))

	# body base + pattern + shading
	layers.append('<use href="#koiBody" fill="' + BASE_COLOR + '"/>')
	if colors:
		n_spots = 2 + 2 * len(colors)
		for i in range(n_spots):
			color = colors[i % len(colors)]
			small = color == "#1c1c1e"
			sc = 0.08 + 0.8 * (i + rng.uniform(0.2, 0.8)) / n_spots
			vc = rng.uniform(-0.6, 0.6)
			rs = rng.uniform(0.04, 0.07) if small else rng.uniform(0.07, 0.15)
			rv = rng.uniform(0.25, 0.45) if small else rng.uniform(0.45, 0.9)
			spot_seed = rng.random()
			layers.append(anim(lambda p: blob(sc, vc, rs, rv, spot_seed, p), fill=color, fill_opacity="0.93"))
	layers.append('<use href="#koiBody" fill="url(#scales)"/>')
	layers.append('<use href="#koiBody" fill="url(#koiShade)"/>')
	layers.append(anim(dorsal_line, fill="none", stroke="#000", stroke_opacity="0.12", stroke_width="2.2",
					   stroke_linecap="round"))
	for side in (1, -1):
		layers.append(anim(lambda p: eye(side, p), fill="#0b0b0d"))
	layers.append(anim(barbels, fill="none", stroke="#eadbc4", stroke_width="1.1", stroke_linecap="round"))
	return "\n      ".join(layers)


# --------------------------------------------------------------------------- svg

def water_ripple(cx, cy, r0, rmax, begin, life, cycle, rings, crest, strength=0.6, trough=True):
	"""Concentric rings with a bright crest and dark trough that ease out and thin as they fade."""
	f = min(life / cycle, 0.999)
	ease = 'calcMode="spline" keySplines="0.1 0.65 0.3 1;0 0 1 1"'
	timing = f'keyTimes="0;{f:.4f};1" dur="{cycle}s" repeatCount="indefinite"'
	out = []
	for k in range(rings):
		b = begin + k * life * 0.2
		rm = rmax * (1 - 0.2 * k)
		op = strength * (1 - 0.3 * k)
		layers = [(crest, 0.0, op, 1.6)]
		if k == 0 and trough:
			layers.append(("#020814", -1.8, op * 0.6, 1.4))
		for color, dr, o, w in layers:
			out.append(
				f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="0" fill="none" stroke="{color}" opacity="0">'
				f'<animate attributeName="r" values="{max(r0 + dr, 0.5):.1f};{rm + dr:.1f};{rm + dr:.1f}" {ease} {timing} begin="{b:.2f}s"/>'
				f'<animate attributeName="opacity" values="{o:.2f};0;0" {timing} begin="{b:.2f}s"/>'
				f'<animate attributeName="stroke-width" values="{w};0.3;0.3" {timing} begin="{b:.2f}s"/></circle>')
	return "".join(out)


def lily_pad(cx, cy, r, px, notch_deg, flower, bob_begin):
	"""Pixel-art lily pad (circle with a notch) that bobs gently on the water."""
	notch = math.radians(notch_deg)
	cells, shadow = [], []
	for gy in range(-r, r + 1):
		for gx in range(-r, r + 1):
			d = math.hypot(gx, gy)
			if d > r + 0.35:
				continue
			ang = math.atan2(gy, gx)
			if d > 0.8 and abs((ang - notch + math.pi) % (2 * math.pi) - math.pi) < 0.38:
				continue
			edge = d > r - 0.75
			light = gx + gy < -r * 0.6 and not edge
			col = "#1e5a3c" if edge else "#5cb874" if light else "#3e9a5c"
			x, y = cx + gx * px, cy + gy * px
			cells.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{px}" height="{px}" fill="{col}"/>')
			shadow.append(f'<rect x="{x + 2:.1f}" y="{y + 3:.1f}" width="{px}" height="{px}"/>')
	if flower:
		fx, fy = cx - px, cy - px
		for dx, dy, col in [(0, -1, "#f7a8c8"), (-1, 0, "#f7a8c8"), (1, 0, "#f7a8c8"), (0, 1, "#f7a8c8"), (0, 0, "#ffd54f"),
							(-1, -1, "#fbd3e4"), (1, -1, "#fbd3e4")]:
			cells.append(f'<rect x="{fx + dx * px:.1f}" y="{fy + dy * px:.1f}" width="{px}" height="{px}" fill="{col}"/>')
	return (f'<g shape-rendering="crispEdges"><g fill="#020814" opacity="0.35">{"".join(shadow)}</g><g>{"".join(cells)}</g>'
			f'<animateTransform attributeName="transform" type="translate" values="0 0;0.8 -0.7;0 0" dur="7s" begin="{bob_begin}s" '
			f'repeatCount="indefinite" calcMode="spline" keySplines=".45 0 .55 1;.45 0 .55 1"/></g>')


def vary(hex_color, rng, active):
	"""Nudge a cell's hue/brightness so the pond looks organic rather than flat."""
	r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
	h, l, s = colorsys.rgb_to_hls(r, g, b)
	if active:
		h = (h + rng.uniform(-0.06, 0.05)) % 1
		l = min(0.85, max(0.05, l * rng.uniform(0.85, 1.12)))
		s = min(1, s * rng.uniform(0.85, 1.05))
	else:
		l *= rng.uniform(0.88, 1.12)
	return "#" + "".join(f"{round(v * 255):02x}" for v in colorsys.hls_to_rgb(h, l, s))


def build_svg(weeks, commits, total_contribs, user):
	active_days, streak = activity(weeks)
	scale, n_colors, swim_dur, tail_dur, level, tier = compute_traits(total_contribs, active_days, streak)
	colors = PALETTE[:n_colors]
	cols = len(weeks)
	grid_w = cols * STEP - GAP
	grid_h = 7 * STEP - GAP
	width = GRID_X + grid_w + 24
	box_bottom = GRID_Y + grid_h + 40 + POND_PAD
	height = box_bottom + 34

	# contribution cells + ripples on active days
	rng = random.Random(user)
	hue_rng = random.Random(user + "hue")
	cells, ripples, active_cells = [], [], []
	for c, week in enumerate(weeks):
		for day in week:
			x, y = GRID_X + c * STEP, GRID_Y + day["weekday"] * STEP
			color = vary(LEVEL_COLORS.get(day["contributionLevel"], LEVEL_COLORS["NONE"]), hue_rng,
						 day["contributionCount"] > 0)
			cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>')
			if day["contributionCount"] > 0:
				active_cells.append((day["date"], x, y, color))

	# only the most recent active days ripple, to keep the animation light enough to stay smooth
	for _, x, y, color in sorted(active_cells, reverse=True)[:18]:
		ripples.append(water_ripple(x + CELL / 2, y + CELL / 2, 2, 18, rng.uniform(0, 11), 4.5, 11, 2, color, 0.5, trough=False))

	# month labels like GitHub's (skip one that would collide with the next)
	labels, prev = [], None
	for c, week in enumerate(weeks):
		m = dt.date.fromisoformat(week[0]["date"]).month
		if m != prev:
			labels.append((c, dt.date(2000, m, 1).strftime("%b")))
			prev = m
	labels = [lab for i, lab in enumerate(labels) if i + 1 >= len(labels) or labels[i + 1][0] - lab[0] >= 3]
	month_text = "".join(f'<text x="{GRID_X + c * STEP}" y="{GRID_Y - 10}">{name}</text>' for c, name in labels)
	day_text = "".join(f'<text x="{GRID_X - 36}" y="{GRID_Y + r * STEP + 10}">{name}</text>'
					   for r, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")])

	legend_x = GRID_X + grid_w - 5 * STEP - 30
	legend_y = GRID_Y + grid_h + 16
	legend = (f'<text class="muted" x="{legend_x - 8}" y="{legend_y + 10}" text-anchor="end">Less</text>'
			  + "".join(f'<rect x="{legend_x + i * STEP}" y="{legend_y}" width="{CELL}" height="{CELL}" rx="2" fill="{col}"/>'
						for i, col in enumerate(LEVEL_COLORS.values()))
			  + f'<text class="muted" x="{legend_x + 5 * STEP + 4}" y="{legend_y + 10}">More</text>')

	# swim path: gently weaving lanes with U-turns. Every joint has a horizontal
	# tangent so the koi's heading never snaps (rotate="auto" follows the tangent).
	top, bot = BOX_TOP + 42, box_bottom - 42
	turn = (bot - top) * 0.66
	xl, xr = 30 + turn, width - 30 - turn
	seg, amp = (xr - xl) / 4, 7
	segs = []  # cubic segments: (p0, c1, c2, p1)

	def lane(x_from, direction, y_mid):
		for i in range(4):
			x0, x1 = x_from + direction * i * seg, x_from + direction * (i + 1) * seg
			y0, y1 = y_mid + amp * (-1) ** i, y_mid + amp * (-1) ** (i + 1)
			segs.append(((x0, y0), (x0 + direction * seg / 3, y0), (x1 - direction * seg / 3, y1), (x1, y1)))

	lane(xl, 1, top)
	segs.append((segs[-1][3], (xr + turn, segs[-1][3][1]), (xr + turn, bot + amp), (xr, bot + amp)))
	lane(xr, -1, bot)
	segs.append((segs[-1][3], (xl - turn, segs[-1][3][1]), (xl - turn, top + amp), (xl, top + amp)))
	swim_path = f"M{xl:.1f},{top + amp:.1f} " + " ".join(
		f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p1[0]:.1f},{p1[1]:.1f}" for _, c1, c2, p1 in segs)

	# wake: ripples spawn where the koi is at that moment (animateMotion is paced = constant speed)
	pts = []
	for p0, c1, c2, p1 in segs:
		for k in range(40):
			t = k / 40
			mt = 1 - t
			pts.append(tuple(mt ** 3 * p0[j] + 3 * mt * mt * t * c1[j] + 3 * mt * t * t * c2[j] + t ** 3 * p1[j] for j in (0, 1)))
	pts.append(pts[0])
	cum = [0.0]
	for a, b in zip(pts, pts[1:]):
		cum.append(cum[-1] + math.dist(a, b))
	surge_n, surge_a = 2 * round(swim_dur / 7), 0.2

	def progress(t):
		return t + surge_a / (2 * math.pi * surge_n) * math.sin(2 * math.pi * surge_n * t)

	n_wake = int(swim_dur / 1.3)
	wake, j = [], 0
	for i in range(n_wake):
		target = cum[-1] * progress(i / n_wake)
		while cum[j + 1] < target:
			j += 1
		x, y = pts[j]
		begin = swim_dur * i / n_wake
		wake.append(water_ripple(x, y, 5 * scale, 28 * scale, begin, 2.8, swim_dur, 2, "#bdf3ff", 0.32))

	# lily pads float on the grid, only over 3x3 patches of empty days so no contribution is hidden
	counts = {(c, d["weekday"]): d["contributionCount"] for c, week in enumerate(weeks) for d in week}
	empty = [(c, r) for c in range(1, cols - 1) for r in range(1, 6)
			 if all(counts.get((c + dc, r + dr), 1) == 0 for dc in (-1, 0, 1) for dr in (-1, 0, 1))]
	lily_pads, used = "", []
	for target_c, target_r, radius, notch, flower, bob in [(0.18, 2, 6, 35, True, 0), (0.52, 4, 5, 120, False, 2.5),
														   (0.82, 2, 4, 210, False, 4.5)]:
		options = [e for e in empty if all(abs(e[0] - u[0]) > 6 for u in used)]
		if not options:
			break
		c, r = min(options, key=lambda e: abs(e[0] - target_c * cols) + 2 * abs(e[1] - target_r))
		used.append((c, r))
		lily_pads += lily_pad(GRID_X + c * STEP + CELL / 2, GRID_Y + r * STEP + CELL / 2, radius, 2.5, notch, flower, bob)

	phases = [2 * math.pi * i / FRAMES for i in range(FRAMES)]
	body_frames = [body_outline(p) for p in phases]
	body_values = ";".join(body_frames + [body_frames[0]])

	caption = (f"Lv.{level} koi  ·  size {tier}/{SIZE_TIERS}  ·  {active_days}/30 active days  ·  "
			   f"{streak}-day streak  ·  {len(colors)}/{len(PALETTE)} colors")
	updated = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
	ticks = [i / 240 for i in range(241)]
	key_times = ";".join(f"{t:.4f}" for t in ticks)
	key_points = ";".join(f"{min(1.0, max(0.0, progress(t))):.4f}" for t in ticks)
	motion = (f'<animateMotion dur="{swim_dur}s" repeatCount="indefinite" rotate="auto" calcMode="linear" '
			  f'keyTimes="{key_times}" keyPoints="{key_points}" path="{swim_path}"/>')

	return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Hi, I'm Alison Yim — Software Engineer @ Microsoft · Cloud Infrastructure · Distributed Systems · Observability. Koi pond over my contribution graph: {caption}">
  <defs>
	<path id="koiBody" d="{body_frames[0]}">
	  <animate attributeName="d" dur="{tail_dur}s" repeatCount="indefinite" values="{body_values}"/>
	</path>
	<radialGradient id="koiShade" cx="0.5" cy="0.5" r="0.62">
	  <stop offset="0" stop-color="#fff" stop-opacity="0.18"/>
	  <stop offset="0.6" stop-color="#fff" stop-opacity="0"/>
	  <stop offset="1" stop-color="#000" stop-opacity="0.35"/>
	</radialGradient>
	<pattern id="scales" width="5" height="4" patternUnits="userSpaceOnUse">
	  <path d="M0,4 A2.5,2.5 0 0 1 5,4" fill="none" stroke="#000" stroke-opacity="0.07" stroke-width="0.5"/>
	</pattern>
	<radialGradient id="koiShadow"><stop offset="0" stop-color="#000" stop-opacity="0.38"/><stop offset="0.6" stop-color="#000" stop-opacity="0.18"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
	<clipPath id="pond"><rect x="13" y="{BOX_TOP + 1}" width="{width - 26}" height="{box_bottom - BOX_TOP - 1}" rx="6"/></clipPath>
	<linearGradient id="accent" x1="0" x2="1"><stop offset="0" stop-color="#3fa7ff"/><stop offset="1" stop-color="#2fd6b5"/></linearGradient>
	<radialGradient id="water" cx="0.5" cy="0.5" r="0.75">
	  <stop offset="0" stop-color="#12305a"/>
	  <stop offset="1" stop-color="{BG}"/>
	</radialGradient>
  </defs>
  <style>text {{ font-family: -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 12px; fill: {TEXT}; }} .muted {{ fill: {MUTED}; }} .serif {{ font-family: Georgia, 'Times New Roman', serif; font-weight: 700; fill: #f2efe8; }}</style>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="{BG}" stroke="{BORDER}" stroke-width="2"/>
  <text x="36" y="46" style="font-size:17px;font-weight:600;fill:#c9d6e3">Hi, I'm Alison Yim 👋</text>
  <text x="36" y="90" class="serif" style="font-size:34px">Software Engineer @ Microsoft</text>
  <text x="36" y="126" style="font-size:19px;font-weight:500;fill:{MUTED};letter-spacing:0.3px">Cloud Infrastructure · Distributed Systems · Observability</text>
  <text x="36" y="164" class="serif" style="font-size:22px;font-style:italic;fill:url(#accent)">Turning chaos into architecture</text>
  <g transform="translate(16,{BOX_TOP - 18})">
	<path d="M15 0 L23 -6 Q21 0 23 6 Z" fill="#ff7a2f"/>
	<path d="M3 -3 Q8 -9 11 -4 Z M3 3 Q8 9 11 4 Z" fill="#ffb27a" opacity="0.9"/>
	<ellipse cx="7" cy="0" rx="9" ry="4.6" fill="#fff4ea"/>
	<path d="M0 -2.5 Q4 -5 8 -3 Q7 0 3 1 Q0 1 0 -2.5 Z M9 1 Q12 -2 15 0 Q12 3 9 1 Z" fill="#ff5a1f"/>
	<circle cx="6" cy="2" r="1.2" fill="#1a1a1a"/>
	<circle cx="1.2" cy="-0.6" r="0.8" fill="#1a1a1a"/>
  </g>
  <text x="44" y="{BOX_TOP - 12}" style="font-size:16px">{total_contribs} contributions in the last year · {commits} commits</text>
  <rect x="12.5" y="{BOX_TOP + 0.5}" width="{width - 25}" height="{box_bottom - BOX_TOP}" rx="6" fill="url(#water)" stroke="{BORDER}"/>
  <g>{month_text}{day_text}</g>
  <g>{''.join(cells)}</g>
  <g class="muted">{legend}</g>
  <g clip-path="url(#pond)">
	<g>{''.join(ripples)}{''.join(wake)}</g>
	<g transform="translate(6,9)">
	  <g>{motion}<g transform="scale({scale:.3f})"><ellipse cx="-8" cy="0" rx="64" ry="17" fill="url(#koiShadow)"/></g></g>
	</g>
	<g>{motion}
	  <g transform="scale({scale:.3f})">
	  {koi_layers(colors, tail_dur, user)}
	  </g>
	</g>
	{lily_pads}
  </g>
  <text x="{width / 2}" y="{height - 12}" text-anchor="middle" class="muted">{caption}  ·  updated {updated}</text>
</svg>
"""


def main():
	p = argparse.ArgumentParser()
	p.add_argument("--user", default=os.environ.get("GITHUB_REPOSITORY_OWNER", "allyyim"))
	p.add_argument("--out", default="assets/koi.svg")
	p.add_argument("--demo-commits", type=int)
	p.add_argument("--demo-active-days", type=int, default=0)
	p.add_argument("--demo-streak", type=int, default=0)
	args = p.parse_args()

	if args.demo_commits is not None:
		weeks = demo_weeks(args.demo_active_days)
		commits = args.demo_commits
		total = sum(d["contributionCount"] for w in weeks for d in w)
	else:
		token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
		if not token:
			sys.exit("GH_TOKEN/GITHUB_TOKEN is required (or use --demo-commits).")
		weeks, commits, total = fetch_stats(args.user, token)

	svg = build_svg(weeks, commits, total, args.user)
	os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
	with open(args.out, "w", encoding="utf-8", newline="\n") as f:
		f.write(svg)
	print(f"Wrote {args.out} ({len(svg) // 1024} KB): commits={commits} contributions={total}")


if __name__ == "__main__":
	main()
