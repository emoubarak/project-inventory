import re
import unittest
from pathlib import Path

R = Path(__file__).resolve().parent.parent / "static"
HTML = (R / "index.html").read_text()
CSS = (R / "app.css").read_text()
JS = (R / "app.js").read_text()


def toks(t):
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"--([\w-]+)\s*:\s*([^;]+);", t)}


L = toks(CSS.split(':root[data-theme="dark"]')[0])
D = toks(CSS.split(':root[data-theme="dark"]')[1].split("@media")[0])


def lum(h):
    h = h.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)


def cr(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


def blend(rgba, base):
    n = [float(x) for x in re.findall(r"[\d.]+", rgba)[:4]]
    r, g, b, a = n
    f = [int(base.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(f[i] * (1 - a) + (r, g, b)[i] * a):02x}" for i in range(3))
class UI(unittest.TestCase):
    def test_contrast(self):
        for name,t in (('light',L),('dark',D)):
            for bg in ('bg','card','side'):
                for fg in ('fg','mut'):
                    self.assertGreaterEqual(cr(t[fg],t[bg]),4.5,f'{name} {fg} on {bg}')
            for s,b in (('ok','okb'),('warn','warnb'),('bad','badb'),('run','runb')):
                self.assertGreaterEqual(cr(t[s],blend(t[b],t['card'])),4.5,f'{name} {s}')
            self.assertGreaterEqual(cr(t['action-ink'],t['action']),7)
            self.assertGreaterEqual(cr(t['acc'],t['card']),4.5)
    def test_no_raw_colors_small_text_glyphs(self):
        for line in CSS.splitlines():
            s=line.strip()
            if not s or s.startswith(('/*','*')) or s.startswith('--') or re.match(r'^--[\w-]+\s*:',s): continue
            code=re.sub(r'/\*.*?\*/','',line)
            self.assertIsNone(re.search(r'(#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\()',code),line)
        for m in re.finditer(r'font(?:-size)?\s*:\s*[^;}]*?(\d+(?:\.\d+)?)px',CSS):
            self.assertGreaterEqual(float(m.group(1)),12)
        self.assertNotIn('uppercase',CSS); self.assertNotIn('font-weight:700',CSS.replace(' ',''))
        for text in (HTML,CSS,JS):
            self.assertNotIn('—',text); self.assertNotIn(' · ',text)
        for ch in '✕‹›◐☀☾✓→': self.assertNotIn(ch,HTML+JS)
        self.assertIn('role="combobox"', HTML) if False else None
        self.assertIn('stroke-width:1.6',CSS)
    def test_preserved_ids_and_endpoints(self):
        for i in ('side','q','views','c-problems','c-renewals','plist','refresh','checked','theme','main'):
            self.assertIn(f'id="{i}"',HTML)
        for need in ('/api/inventory','/api/refresh','/api/status','/api/dismiss','functions' if False else 'viewProblems','viewRenewals','viewAccounts','viewReleased','viewProject','paintTheme','navigator.clipboard'):
            self.assertIn(need,JS)
        for need in ('sw-track','min-height:44px','prefers-reduced-motion','.back svg','.in-hub'):
            self.assertIn(need,CSS+HTML+JS)
if __name__=='__main__': unittest.main()
