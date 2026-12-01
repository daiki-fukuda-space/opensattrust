"""Re-create assets/fonts/*.woff2 subsets from Google Fonts using the `text=` parameter.
Run after changing page text: python3 tools/subset_fonts.py   (needs network; not part of the daily build)."""
import re, urllib.request, urllib.parse, os
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
txt = open(os.path.join(HERE, 'src', 'index.html'), encoding='utf-8').read() + open(os.path.join(HERE, 'src/main.js'), encoding='utf-8').read()
chars = set(txt) | set(chr(c) for c in range(32, 127)) | set('−×≈≥≤→←↑↓·…“”‘’—–°±Σµ✓')
chars = ''.join(sorted(c for c in chars if c.isprintable()))
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
FAMS = [('Shippori Mincho B1', 'ShipporiMinchoB1', 500, 0), ('Zen Kaku Gothic New', 'ZenKakuGothicNew', 400, 0), ('Zen Kaku Gothic New', 'ZenKakuGothicNew', 500, 0),
        ('Zen Kaku Gothic New', 'ZenKakuGothicNew', 700, 0), ('Cormorant Garamond', 'CormorantGaramond', 500, 0), ('Cormorant Garamond', 'CormorantGaramond', 500, 1),
        ('Cormorant Garamond', 'CormorantGaramond', 600, 0), ('JetBrains Mono', 'JetBrainsMono', 400, 0), ('JetBrains Mono', 'JetBrainsMono', 500, 0), ('JetBrains Mono', 'JetBrainsMono', 600, 0)]
css_out = ['/* Self-hosted, subset to the characters this page uses. All fonts: SIL Open Font License 1.1 (see fonts/OFL.md). */']
for fam, slug, w, it in FAMS:
    q = f"family={urllib.parse.quote(fam)}:{'ital,' if it else ''}wght@{'1,' if it else ''}{w}&text={urllib.parse.quote(chars)}&display=swap"
    css = urllib.request.urlopen(urllib.request.Request('https://fonts.googleapis.com/css2?' + q, headers={'User-Agent': UA})).read().decode()
    src = re.findall(r"url\((https://[^)]+)\)", css)[0]
    fn = f"{slug}-{w}{'i' if it else ''}.woff2"
    open(os.path.join(HERE, 'assets/fonts', fn), 'wb').write(urllib.request.urlopen(urllib.request.Request(src, headers={'User-Agent': UA})).read())
    css_out.append(f"@font-face{{font-family:'{fam}';font-style:{'italic' if it else 'normal'};font-weight:{w};font-display:swap;src:url(fonts/{fn}) format('woff2')}}")
open(os.path.join(HERE, 'assets/fonts.css'), 'w').write('\n'.join(css_out) + '\n')
print('ok')
