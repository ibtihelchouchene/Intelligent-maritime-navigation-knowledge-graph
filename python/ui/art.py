"""Original illustrations: a sun-prowed ship and faceless crew-role portraits. No anime assets."""
import base64
from pathlib import Path
from urllib.parse import quote


def uri(svg: str) -> str:
    return 'url("data:image/svg+xml,' + quote(svg) + '")'


SHIP = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 80'>"
    "<path d='M8 52H112L98 68H24Z' fill='#D6A84F' stroke='#0B1F33' stroke-width='2'/>"
    "<path d='M60 6V52M88 14V52' stroke='#E8D9B5' stroke-width='3'/>"
    "<path d='M62 10Q84 22 62 44Z' fill='#E8D9B5'/><path d='M90 16Q108 26 90 44Z' fill='#E8D9B5'/>"
    "<path d='M58 14Q36 24 58 46Z' fill='#E8D9B5'/>"
    "<circle cx='50' cy='30' r='5' fill='#D6A84F'/><path d='M50 21v4M50 35v4M41 30h4M55 30h4M44 24l3 3M56 36l3 3M56 24l-3 3M44 36l3 3' stroke='#D6A84F' stroke-width='1.6'/>"
    "<path d='M60 6 74 10 60 14Z' fill='#21B6B7'/>"
    "<circle cx='108' cy='46' r='5' fill='#D6A84F'/><path d='M108 36v-4M116 46h3M101 40l-3-3M115 40l3-3' stroke='#D6A84F' stroke-width='2'/>"
    "<path d='M0 72Q10 66 20 72T40 72T60 72T80 72T100 72T120 72' fill='none' stroke='#21B6B7' stroke-width='3'/></svg>"
)

_RING = "<circle cx='50' cy='50' r='47' fill='#123C56' stroke='#D6A84F' stroke-width='3'/>"
_BODY = ("<clipPath id='c'><circle cx='50' cy='50' r='44'/></clipPath><g clip-path='url(#c)'>"
         "<path d='M16 96Q16 64 50 64Q84 64 84 96Z' fill='#E8D9B5'/><circle cx='50' cy='46' r='15' fill='#E8D9B5'/>{}</g>")
_ROLES = {
    "captain": "<path d='M22 40Q50 6 78 40Q50 31 22 40Z' fill='#D6A84F'/><path d='M30 37Q50 30 70 37' stroke='#D9534F' stroke-width='3' fill='none'/>",
    "navigator": ("<path d='M34 38Q50 28 66 38V43Q50 35 34 43Z' fill='#21B6B7'/>"
                  "<circle cx='72' cy='76' r='11' fill='#0B1F33' stroke='#D6A84F' stroke-width='3'/><path d='M72 67 76 76 72 85 68 76Z' fill='#21B6B7'/>"),
    "shipwright": ("<path d='M33 40Q50 12 67 40Z' fill='#D6A84F'/><rect x='29' y='38' width='42' height='5' rx='2' fill='#D6A84F'/>"
                   "<path d='M66 92 84 72' stroke='#D6A84F' stroke-width='6' stroke-linecap='round'/><circle cx='86' cy='70' r='6' fill='none' stroke='#D6A84F' stroke-width='4'/>"),
    "lookout": ("<path d='M30 52Q28 20 50 20Q72 20 70 52Q60 36 50 36Q40 36 30 52Z' fill='#6FA8DC'/>"
                "<path d='M58 74 88 54' stroke='#D6A84F' stroke-width='8' stroke-linecap='round'/>"),
    "strategist": ("<path d='M34 42Q50 20 66 42Q50 33 34 42Z' fill='#C792EA'/>"
                   "<circle cx='43' cy='47' r='6' fill='none' stroke='#0B1F33' stroke-width='2.5'/><circle cx='57' cy='47' r='6' fill='none' stroke='#0B1F33' stroke-width='2.5'/>"),
    "archivist": ("<circle cx='50' cy='27' r='8' fill='#7BD389'/><path d='M36 40Q50 26 64 40Q50 34 36 40Z' fill='#7BD389'/>"
                  "<rect x='58' y='70' width='28' height='20' rx='5' fill='#D6A84F'/><path d='M64 78h16M64 83h12' stroke='#0B1F33' stroke-width='2'/>"),
}
CREW = {name: ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>" + _RING + _BODY.format(extra) + "</svg>")
        for name, extra in _ROLES.items()}


BRAND = Path(__file__).resolve().parent.parent / "assets" / "brand"
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml"}


def custom(name: str):
    """CSS url() for your own file python/assets/brand/<name>.(png|jpg|webp|svg), or None to use the built-in art."""
    for f in sorted(BRAND.glob(name + ".*")):
        if f.suffix.lower() in MIME:
            return f'url("data:{MIME[f.suffix.lower()]};base64,{base64.b64encode(f.read_bytes()).decode()}")'
    return None
