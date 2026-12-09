html = '''<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><style>
*{margin:0;padding:0;box-sizing:border-box}
body{width:1671px;height:941px;position:relative;background:url(gen-before-after.png) 0 0/1671px 941px no-repeat;font-family:'Liberation Sans',Arial,sans-serif}
.top{position:absolute;left:12px;top:14px;width:1646px;height:162px;display:flex;align-items:center;justify-content:space-between;padding:0 48px}
.k{font-size:20px;font-weight:700;letter-spacing:2px;color:#AD4A0B}
h1{font-family:'FreeSerif',Georgia,serif;font-size:58px;font-weight:700;color:#221913;line-height:1.1;margin-top:4px}
.sub{font-size:24px;color:#5A4A3D;line-height:1.4;text-align:left;max-width:640px}
.sub b{color:#221913}
.bar{position:absolute;top:193px;height:62px;display:flex;align-items:center;padding:0 30px;color:#fff;font-size:28px;font-weight:700;gap:14px}
.bar .t{font-size:20px;letter-spacing:2px;opacity:.85;border:1.5px solid rgba(255,255,255,.7);border-radius:20px;padding:3px 14px}
.l{direction:ltr;unicode-bidi:isolate}
</style></head><body>
<div class="top"><div><p class="k">חקירת תקלה</p><h1>לפני ואחרי <span class="l">Rafiki</span></h1></div>
<p class="sub" dir="rtl" style="text-align:left"><b>פעם</b> התורן קפץ בין לוחות ניטור ולוגים.<br><b>היום</b> שואלים את <span class="l">Rafiki</span> ומקבלים איפה התקלה, עם ראיות.</p></div>
<div class="bar" style="left:842px;width:816px"><span class="t">פעם</span><span>התורן אבוד בין לוחות הניטור</span></div>
<div class="bar" style="left:14px;width:816px"><span class="t">היום</span><span>שאלה אחת ב-<span class="l">Mattermost</span>, תשובה עם מיקום</span></div>
</body></html>'''
open("overlay.html","w").write(html)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":1671,"height":941}, device_scale_factor=2)
    pg.goto("file:///home/claude/rafiki-visuals/overlay.html"); pg.wait_for_timeout(300)
    pg.screenshot(path="rafiki-before-after-v2.png"); b.close()
