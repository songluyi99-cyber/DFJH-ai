# -*- coding: utf-8 -*-
"""由 .md 源文件重新生成交互式导图 HTML：python build_mindmap.py"""
import io, os
d = os.path.dirname(os.path.abspath(__file__))
md = io.open(os.path.join(d, "鼎丰AI中台-开发运营总纲思维导图-v2.md"), encoding="utf-8").read()
tpl = io.open(os.path.join(d, "template.html"), encoding="utf-8").read()
html = tpl.replace("__MD_SOURCE__", md.replace("</script", "<\\/script"))
out = os.path.join(d, "鼎丰AI中台-开发运营总纲思维导图-v2.html")
io.open(out, "w", encoding="utf-8", newline="\n").write(html)
print("Built:", out)
