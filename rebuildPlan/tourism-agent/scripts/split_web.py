# -*- coding: utf-8 -*-
"""一次性脚本：把 webapp/static/index.html 拆成 web/index.html + assets/app.css + assets/app.js。"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "webapp" / "static" / "index.html"
WEB = ROOT / "web"
ASSETS = WEB / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

html = SRC.read_text(encoding="utf-8")

style_m = re.search(r"<style>(.*?)</style>", html, re.S)
script_m = re.findall(r"<script>(.*?)</script>", html, re.S)
assert style_m and script_m, "没找到内联 style / script"

css = style_m.group(1).strip("\n")
js = script_m[-1].strip("\n")

(ASSETS / "app.css").write_text("/* 由 webapp/static/index.html 拆出，视觉不变 */\n" + css + "\n",
                                encoding="utf-8")
(ASSETS / "app.js").write_text("// 由 webapp/static/index.html 拆出，逻辑不变\n" + js + "\n",
                               encoding="utf-8")

html = html.replace(style_m.group(0),
                    '<link rel="stylesheet" href="/assets/app.css">')
html = re.sub(r"<script>.*?</script>",
              '<script src="/assets/app.js"></script>', html, count=0, flags=re.S)

(WEB / "index.html").write_text(html, encoding="utf-8")

print("css", len(css), "js", len(js), "html", len(html))
print("剩余内联 script：", html.count("<script>"))