# يولّد صفحة GitHub Pages وملف البيانات داخل مجلد site
import json, os
import spx_dashboard as s

os.makedirs("site", exist_ok=True)
data = s.analyze()  # إذا فشل الجلب تبقى آخر نسخة منشورة
page = s.PAGE.replace("fetch('/data')", "fetch('data.json?'+Date.now())")
with open("site/index.html", "w", encoding="utf-8") as f:
    f.write(page)
with open("site/data.json", "w", encoding="utf-8") as f:
    json.dump(data, f)
