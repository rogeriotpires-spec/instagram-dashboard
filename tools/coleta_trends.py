"""Coleta os assuntos em alta no X (Brasil) e grava noticias/trends.json.
Fontes públicas, sem login: trends24.in e, se falhar, getdaytrends.com. Roda no GitHub Actions.
Não usa a API do X (paga). Cada trend: nome, volume (quando houver), posição, link de busca no X."""
import html, json, os, re, sys, unicodedata, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
BRT = timezone(timedelta(hours=-3))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "noticias", "trends.json")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36", "Accept-Language": "pt-BR,pt;q=0.9"}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8", "replace")

def limpa(s): return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()

def vol(txt):
    m = re.search(r"([\d.,]+)\s*([KkMm]?)", txt or "")
    if not m: return None
    n = float(m.group(1).replace(".", "").replace(",", ".")) if m.group(2) == "" else float(m.group(1).replace(",", "."))
    return int(n * (1000 if m.group(2).lower() == "k" else 1_000_000 if m.group(2).lower() == "m" else 1))

def latino(nome):
    """Só trends em alfabeto latino: o trends24 do Brasil mistura campanha tailandesa, coreana etc."""
    letras = [c for c in nome if c.isalpha()]
    if not letras: return False
    return all("LATIN" in unicodedata.name(c, "") for c in letras)

def parse_trends24(h, cartoes=3):
    """Lê as últimas horas do trends24 (atributos com ou sem aspas; o site tirou as aspas em 12/2026).
    Junta os primeiros cartões (horas mais recentes), fica com o maior volume e a melhor posição."""
    blocos = re.findall(r"<ol\s+class=[\"']?trend-card__list[\"']?[^>]*>(.*?)</ol>", h, re.S)
    if not blocos: raise RuntimeError("trends24: lista não encontrada")
    por_nome = {}
    for b, bloco in enumerate(blocos[:cartoes]):
        for pos, li in enumerate(re.findall(r"<li[^>]*>(.*?)</li>", bloco, re.S)):
            nome = re.search(r"class=[\"']?trend-link[\"']?[^>]*>(.*?)</a>", li, re.S)
            if not nome: continue
            nome = limpa(nome.group(1))
            if not nome or not latino(nome): continue
            cnt = re.search(r"data-count=[\"']?(\d+)", li) or re.search(r"class=[\"']?tweet-count[\"']?[^>]*>([^<]*)<", li, re.S)
            v = int(cnt.group(1)) if cnt and cnt.group(1).isdigit() else vol(cnt.group(1) if cnt else "")
            k = nome.lower()
            atual = por_nome.get(k)
            score = b * 100 + pos
            if atual is None:
                por_nome[k] = {"nome": nome, "volume": v or None, "_ord": score}
            else:
                atual["volume"] = max(atual["volume"] or 0, v or 0) or None
                atual["_ord"] = min(atual["_ord"], score)
    out = sorted(por_nome.values(), key=lambda t: t["_ord"])
    for t in out: t.pop("_ord", None)
    return out

def trends24():
    return parse_trends24(get("https://trends24.in/brazil/")), "trends24.in"

def getdaytrends():
    h = get("https://getdaytrends.com/brazil/")
    out = []
    for row in re.findall(r'<td class="main">(.*?)</td>', h, re.S)[:50]:
        nome = re.search(r"<a[^>]*>(.*?)</a>", row, re.S)
        if not nome: continue
        v = re.search(r"([\d.,]+\s*[KkMm]?)\s*(tweets|posts)", row)
        n = limpa(nome.group(1))
        if latino(n): out.append({"nome": n, "volume": vol(v.group(1)) if v else None})
    if not out: raise RuntimeError("getdaytrends: lista não encontrada")
    return out, "getdaytrends.com"

def politico(nome):
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import noticias_notas as notas
        n = notas.norm(re.sub(r"([a-zà-ú])([A-ZÀ-Ú])", r"\1 \2", nome)).replace("#", " ")
        return any(notas.contem_termo(n, k) for k in notas.SINAIS_TREND_EDITORIAL)
    except Exception:
        return False

def _self_test():
    amostra = (
        '<ol class=trend-card__list><li><span class=trend-name><a href="x" class=trend-link>Spotify</a>'
        '<span class=tweet-count data-count=688553>689K</span></span></li>'
        '<li><span class=trend-name><a href="x" class=trend-link>#GF\u0e16\u0e39\u0e01xFreen</a><span class=tweet-count data-count=284126>284K</span></span></li>'
        '<li><span class=trend-name><a href="x" class=trend-link>Moraes</a><span class=tweet-count data-count="">'
        '</span></span></li></ol>'
        '<ol class="trend-card__list"><li><a class="trend-link" href="y">Moraes</a><span class="tweet-count" data-count="91000">91K</span></li>'
        '<li><a class="trend-link" href="y">Padre Júlio Lancellotti</a></li></ol>'
    )
    xs = parse_trends24(amostra)
    nomes = [t["nome"] for t in xs]
    assert nomes == ["Spotify", "Moraes", "Padre Júlio Lancellotti"], nomes
    assert xs[0]["volume"] == 688553 and xs[1]["volume"] == 91000
    assert not latino("#GF\u0e16\u0e39\u0e01") and latino("Fala Galo") and latino("#ForaLula")
    assert politico("Moraes") and politico("#ForaLula") and not politico("Spotify")
    print("coleta_trends: ok")

if "--self-test" in sys.argv:
    _self_test(); sys.exit(0)

erros = []
for f in (trends24, getdaytrends):
    try:
        lista, fonte = f()
        if lista: break
    except Exception as e:
        erros.append(f"{f.__name__}: {str(e)[:150]}"); lista, fonte = [], None
if not lista:
    print("::warning::Não consegui ler os trends do X: " + " | ".join(erros)); sys.exit(0)
vistos, trends = set(), []
for i, t in enumerate(lista):
    k = t["nome"].lower()
    if k in vistos: continue
    vistos.add(k)
    t["posicao"] = len(trends) + 1
    t["url"] = "https://x.com/search?q=" + urllib.parse.quote(t["nome"])
    t["politico"] = politico(t["nome"])
    trends.append(t)
    if len(trends) >= 50: break
json.dump({"coletado": datetime.now(BRT).replace(microsecond=0).isoformat(), "fonte": fonte, "trends": trends},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"{len(trends)} trends de {fonte}: " + ", ".join(t["nome"] for t in trends[:10]))
