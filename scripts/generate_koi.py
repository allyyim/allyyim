"""Generate an animated koi pond SVG whose koi grows and gains colors with GitHub activity.

Size  -> driven by total commits over the past year.
Color -> driven by commit frequency (active days in the last 30 days + current streak).

Usage:
	GH_TOKEN=... python scripts/generate_koi.py --user allyyim --out assets/koi.svg
	python scripts/generate_koi.py --demo-commits 400 --demo-active-days 18 --demo-streak 5
"""

import argparse
import datetime as dt
import json
import math
import os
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
		weeks { contributionDays { date contributionCount } }
	  }
	}
  }
}
"""

# Colors are unlocked in this order as activity increases.
PALETTE = ["#ff6a2b", "#e8202a", "#f7b733", "#1b1b1f", "#3fa7ff", "#b05cff", "#2fd6b5", "#ff5fa2"]
BASE_COLOR = "#fbf6ee"

WIDTH, HEIGHT = 840, 300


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
	days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
	days.sort(key=lambda d: d["date"])
	today = dt.date.today()
	cutoff = today - dt.timedelta(days=30)
	recent = [d for d in days if dt.date.fromisoformat(d["date"]) > cutoff]
	active_days = sum(1 for d in recent if d["contributionCount"] > 0)

	streak = 0
	for i, d in enumerate(reversed(days)):
		if d["contributionCount"] > 0:
			streak += 1
		elif i == 0:
			continue  # today with no contributions yet doesn't break the streak
		else:
			break

	commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
	return commits, active_days, streak


def compute_traits(commits, active_days, streak):
	# Size: logarithmic growth, 0.55x (tiny fry) -> 1.5x (big koi) at ~2000 commits/year.
	growth = min(1.0, math.log10(commits + 1) / math.log10(2001))
	scale = 0.55 + 0.95 * growth

	# Color: frequency of committing (recent active days weighted with streak).
	frequency = min(1.0, 0.75 * (active_days / 30) + 0.25 * min(streak, 30) / 30)
	n_colors = round(frequency * len(PALETTE))

	# More active koi swim a bit faster.
	swim_dur = round(26 - 10 * frequency, 1)
	level = 1 + round(growth * 4 + frequency * 5)
	return scale, n_colors, swim_dur, level, growth, frequency


def koi_svg(scale, colors, seed, tail_dur):
	rng = random.Random(seed)
	body = ("M62,0 C62,-17 34,-23 4,-22 C-22,-21 -42,-12 -56,0 "
			"C-42,12 -22,21 4,22 C34,23 62,17 62,0 Z")
	spots = []
	if colors:
		n_spots = 3 + 2 * len(colors)
		for i in range(n_spots):
			x = rng.uniform(-50, 55)
			y = rng.uniform(-20, 20)
			rx = rng.uniform(7, 18)
			ry = rng.uniform(5, 12)
			rot = rng.uniform(-40, 40)
			color = colors[i % len(colors)]
			spots.append(
				f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" '
				f'transform="rotate({rot:.0f} {x:.1f} {y:.1f})" fill="{color}" opacity="0.92"/>'
			)
	fin_color = colors[0] if colors else "#f3e6d6"
	tail_color = colors[1 % len(colors)] if colors else "#efe0cc"

	return f"""
	<g transform="scale({scale:.3f})">
	  <g>
		<animateTransform attributeName="transform" type="scale" values="1 1;1.03 0.97;1 1"
		  dur="3.2s" repeatCount="indefinite"/>
		<!-- tail -->
		<g transform="translate(-54,0)">
		  <path d="M0,0 C-14,-6 -30,-26 -48,-30 C-40,-12 -40,12 -48,30 C-30,26 -14,6 0,0 Z"
			fill="{tail_color}" opacity="0.85">
			<animateTransform attributeName="transform" type="rotate" values="-18;18;-18"
			  dur="{tail_dur}s" repeatCount="indefinite"/>
		  </path>
		</g>
		<!-- pectoral fins -->
		<g transform="translate(26,-18)">
		  <ellipse cx="-6" cy="-8" rx="13" ry="6" fill="{fin_color}" opacity="0.7">
			<animateTransform attributeName="transform" type="rotate" values="-25;15;-25"
			  dur="{tail_dur * 1.4:.2f}s" repeatCount="indefinite"/>
		  </ellipse>
		</g>
		<g transform="translate(26,18)">
		  <ellipse cx="-6" cy="8" rx="13" ry="6" fill="{fin_color}" opacity="0.7">
			<animateTransform attributeName="transform" type="rotate" values="25;-15;25"
			  dur="{tail_dur * 1.4:.2f}s" repeatCount="indefinite"/>
		  </ellipse>
		</g>
		<!-- body -->
		<path d="{body}" fill="{BASE_COLOR}"/>
		<g clip-path="url(#koiBody)">{''.join(spots)}</g>
		<path d="{body}" fill="url(#sheen)"/>
		<path d="M-40,0 L50,0" stroke="#000" stroke-opacity="0.08" stroke-width="3"/>
		<!-- eyes & whiskers -->
		<circle cx="50" cy="-9" r="2.6" fill="#111"/>
		<circle cx="50" cy="9" r="2.6" fill="#111"/>
		<path d="M60,-5 q8,-2 12,-9 M60,5 q8,2 12,9" stroke="#e9d9c2" stroke-width="1.4" fill="none"/>
	  </g>
	</g>"""


def build_svg(commits, active_days, streak, user):
	scale, n_colors, swim_dur, level, growth, frequency = compute_traits(commits, active_days, streak)
	colors = PALETTE[:n_colors]
	tail_dur = round(1.4 - 0.6 * frequency, 2)
	body = ("M62,0 C62,-17 34,-23 4,-22 C-22,-21 -42,-12 -56,0 "
			"C-42,12 -22,21 4,22 C34,23 62,17 62,0 Z")

	rng = random.Random(user)
	ripples = []
	for i in range(6):
		cx, cy = rng.uniform(60, WIDTH - 60), rng.uniform(40, HEIGHT - 60)
		begin = rng.uniform(0, 6)
		ripples.append(
			f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="2" fill="none" stroke="#bfe6ff" stroke-width="1.5">'
			f'<animate attributeName="r" values="2;34" dur="6s" begin="{begin:.1f}s" repeatCount="indefinite"/>'
			f'<animate attributeName="opacity" values="0.6;0" dur="6s" begin="{begin:.1f}s" repeatCount="indefinite"/>'
			f"</circle>"
		)
	bubbles = []
	for i in range(10):
		x = rng.uniform(20, WIDTH - 20)
		dur = rng.uniform(6, 12)
		begin = rng.uniform(0, 10)
		bubbles.append(
			f'<circle cx="{x:.0f}" cy="{HEIGHT + 10}" r="{rng.uniform(1.5, 3.5):.1f}" fill="#d8f1ff" opacity="0.35">'
			f'<animate attributeName="cy" values="{HEIGHT + 10};-10" dur="{dur:.1f}s" begin="{begin:.1f}s" repeatCount="indefinite"/>'
			f"</circle>"
		)
	pads = []
	for cx, cy, r, rot in [(70, 60, 30, 20), (780, 230, 36, 200), (720, 50, 22, 110), (120, 250, 26, 300)]:
		pads.append(
			f'<g transform="translate({cx},{cy}) rotate({rot})">'
			f'<path d="M0,0 L{r},-6 A{r},{r} 0 1,1 {r},6 Z" fill="#3f8f4f" opacity="0.9"/>'
			f'<path d="M0,0 L{r * 0.7:.0f},0" stroke="#2c6b3a" stroke-width="1.2"/>'
			f'<animateTransform attributeName="transform" type="rotate" additive="sum" values="0;6;0;-6;0" '
			f'dur="14s" repeatCount="indefinite"/></g>'
		)

	swim_path = ("M420,150 C560,40 780,60 760,150 C740,240 560,260 420,150 "
				 "C280,40 100,60 80,150 C60,240 280,260 420,150 Z")
	caption = (f"Lv.{level} koi  ·  {commits} commits this year  ·  "
			   f"{active_days}/30 active days  ·  {streak}-day streak  ·  {len(colors)}/{len(PALETTE)} colors")
	updated = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

	return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT + 40}" width="{WIDTH}" height="{HEIGHT + 40}" role="img" aria-label="Koi pond: {caption}">
  <defs>
	<linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
	  <stop offset="0" stop-color="#0d3b66"/>
	  <stop offset="1" stop-color="#06203a"/>
	</linearGradient>
	<radialGradient id="light" cx="0.3" cy="0.2" r="0.8">
	  <stop offset="0" stop-color="#5fb3ff" stop-opacity="0.35"/>
	  <stop offset="1" stop-color="#5fb3ff" stop-opacity="0"/>
	</radialGradient>
	<linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1">
	  <stop offset="0" stop-color="#fff" stop-opacity="0.35"/>
	  <stop offset="0.5" stop-color="#fff" stop-opacity="0"/>
	  <stop offset="1" stop-color="#000" stop-opacity="0.15"/>
	</linearGradient>
	<clipPath id="koiBody"><path d="{body}"/></clipPath>
	<clipPath id="pond"><rect width="{WIDTH}" height="{HEIGHT}" rx="18"/></clipPath>
	<filter id="shadow" x="-50%" y="-50%" width="200%" height="200%">
	  <feGaussianBlur stdDeviation="5"/>
	</filter>
  </defs>
  <g clip-path="url(#pond)">
	<rect width="{WIDTH}" height="{HEIGHT}" fill="url(#water)"/>
	<rect width="{WIDTH}" height="{HEIGHT}" fill="url(#light)">
	  <animate attributeName="opacity" values="0.6;1;0.6" dur="8s" repeatCount="indefinite"/>
	</rect>
	{''.join(bubbles)}
	{''.join(ripples)}
	<!-- shadow -->
	<g opacity="0.35" filter="url(#shadow)">
	  <g>
		<animateMotion dur="{swim_dur}s" repeatCount="indefinite" rotate="auto" path="{swim_path}"/>
		<g transform="translate(8,12) scale({scale:.3f})"><path d="{body}" fill="#000"/></g>
	  </g>
	</g>
	<!-- koi -->
	<g>
	  <animateMotion dur="{swim_dur}s" repeatCount="indefinite" rotate="auto" path="{swim_path}"/>
	  {koi_svg(scale, colors, user, tail_dur)}
	</g>
	{''.join(pads)}
  </g>
  <text x="{WIDTH / 2}" y="{HEIGHT + 26}" text-anchor="middle" font-family="Segoe UI, Helvetica, Arial, sans-serif"
	font-size="13" fill="#8b949e">{caption}  ·  updated {updated}</text>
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
		commits, active_days, streak = args.demo_commits, args.demo_active_days, args.demo_streak
	else:
		token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
		if not token:
			sys.exit("GH_TOKEN/GITHUB_TOKEN is required (or use --demo-commits).")
		commits, active_days, streak = fetch_stats(args.user, token)

	svg = build_svg(commits, active_days, streak, args.user)
	os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
	with open(args.out, "w", encoding="utf-8", newline="\n") as f:
		f.write(svg)
	print(f"Wrote {args.out}: commits={commits} active_days={active_days} streak={streak}")


if __name__ == "__main__":
	main()
