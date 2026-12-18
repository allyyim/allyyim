"""Render the README's "Currently" line as a tiny terminal that rotates hourly."""
import argparse
import datetime as dt
from xml.sax.saxutils import escape

ITEMS = [
	"building cloud control-plane REST APIs",
	"automating infrastructure deployments across regions",
	"securing services with identity & access automation",
	"migrating auth across distributed service dependencies",
	"debugging production incidents with telemetry & KQL",
	"replacing manual provisioning with event-driven systems",
	"building AI-powered developer tools with Azure OpenAI",
]

W, H = 880, 92
FONT, CHAR = 14, 8.4  # monospace advance, enforced with textLength


def build(hour):
	idx = hour % len(ITEMS)
	text = ITEMS[idx]
	x0, y = 40, 70
	tw = round(len(text) * CHAR, 1)
	type_dur = round(len(text) * 0.045, 2)
	dots = "".join(
		f'<circle cx="{W - 40 - (len(ITEMS) - 1 - i) * 12}" cy="18" r="3" fill="{"#5ef2e0" if i == idx else "#1d3a5c"}"/>'
		for i in range(len(ITEMS)))
	return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Currently: {escape(text)}">
<style>text{{font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace;font-size:{FONT}px}}</style>
<defs><clipPath id="type"><rect x="{x0}" y="{y - 16}" width="0" height="22"><animate attributeName="width" from="0" to="{tw}" begin="0.6s" dur="{type_dur}s" fill="freeze"/></rect></clipPath></defs>
<rect x="0.75" y="0.75" width="{W - 1.5}" height="{H - 1.5}" rx="10" fill="#0a1628" stroke="#1d3a5c" stroke-width="1.5"/>
<path d="M0.75 30 V10.75 a10 10 0 0 1 10 -10 H{W - 10.75} a10 10 0 0 1 10 10 V30 Z" fill="#0d1b30"/>
<line x1="0.75" y1="30" x2="{W - 0.75}" y2="30" stroke="#1d3a5c"/>
<circle cx="20" cy="15.5" r="5" fill="#ff5f57"/><circle cx="36" cy="15.5" r="5" fill="#febc2e"/><circle cx="52" cy="15.5" r="5" fill="#28c840"/>
<text x="{W / 2}" y="20" text-anchor="middle" style="font-size:12px;fill:#8fb3d1">alison@cloud: ~</text>
{dots.replace('cy="18"', 'cy="15.5"')}
<text x="22" y="{y - 22}" style="fill:#5ef2e0">$</text><text x="36" y="{y - 22}" style="fill:#8fb3d1">whoami --currently</text>
<text x="22" y="{y}" style="fill:#ff9e64">&gt;</text>
<text x="{x0}" y="{y}" textLength="{tw}" lengthAdjust="spacingAndGlyphs" clip-path="url(#type)" style="fill:#e6f1ff">{escape(text)}</text>
<rect x="{x0}" y="{y - 13}" width="8" height="16" fill="#5ef2e0">
  <animate attributeName="x" from="{x0}" to="{x0 + tw + 2}" begin="0.6s" dur="{type_dur}s" fill="freeze"/>
  <animate attributeName="opacity" values="1;1;0;0" keyTimes="0;0.5;0.5;1" dur="1.1s" repeatCount="indefinite"/>
</rect>
</svg>
"""


if __name__ == "__main__":
	ap = argparse.ArgumentParser()
	ap.add_argument("--out", default="assets/currently.svg")
	ap.add_argument("--hour", type=int, help="override the hour (for previews)")
	args = ap.parse_args()
	hour = args.hour if args.hour is not None else dt.datetime.now(dt.timezone.utc).hour
	with open(args.out, "w", encoding="utf-8", newline="\n") as f:
		f.write(build(hour))
	print(f"Wrote {args.out}: {ITEMS[hour % len(ITEMS)]}")
