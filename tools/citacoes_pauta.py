"""Citações verificadas de grandes conservadores para a pauta diária.

A IA só pode citar frases da lista tools/citacoes_conservadoras.json, pelo id,
com o texto exato. A conferência barra qualquer trecho entre aspas atribuído a
um desses autores que não esteja na lista com o texto exato.

Uso:
  python3 tools/citacoes_pauta.py --self-test
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LISTA_PATH = ROOT / "tools" / "citacoes_conservadoras.json"

# Nomes e apelidos pelos quais cada autor pode ser citado.
APELIDOS = {
    "Olavo de Carvalho": ["olavo de carvalho", "olavo"],
    "Roberto Campos": ["roberto campos", "roberto de oliveira campos"],
    "Nelson Rodrigues": ["nelson rodrigues", "nelson"],
    "Edmund Burke": ["edmund burke", "burke"],
    "Margaret Thatcher": ["margaret thatcher", "thatcher", "dama de ferro"],
    "Ronald Reagan": ["ronald reagan", "reagan"],
    "Roger Scruton": ["roger scruton", "scruton"],
    "Thomas Sowell": ["thomas sowell", "sowell"],
    "G. K. Chesterton": ["g. k. chesterton", "g.k. chesterton", "gk chesterton", "gilbert chesterton", "chesterton"],
}

ASPAS_RE = re.compile(
    r"\"([^\"\n]{3,600})\""
    r"|\u201c([^\u201c\u201d\n]{3,600})\u201d"
    r"|\u00ab([^\u00ab\u00bb\n]{3,600})\u00bb"
    r"|\u2018([^\u2018\u2019\n]{3,600})\u2019"
)
# Campos em que a citação pode aparecer (os que o site mostra ou que viram fala).
CAMPOS_TEXTO = (
    "title", "fact", "caption", "script", "hooks", "screen_text", "slides",
    "art_text", "prompt", "faces", "risk_note", "timeline", "poll", "angulo_conservador",
)


def _sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def normalizar(s):
    """Compara textos ignorando tipo de aspas, travessão, espaços e caixa."""
    s = str(s or "")
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u201e", '"')
    s = s.replace("\u2018", "'").replace("\u2019", "'").replace("\u00ab", '"').replace("\u00bb", '"')
    s = s.replace("\u2014", "-").replace("\u2013", "-")
    s = re.sub(r"\s+", " ", s).strip().lower()
    s = s.strip(" .,;:!?\"'")
    return s


def carregar_lista(path=None):
    p = Path(path or LISTA_PATH)
    dados = json.loads(p.read_text(encoding="utf-8"))
    lista = dados.get("citacoes") if isinstance(dados, dict) else dados
    return [c for c in (lista or []) if isinstance(c, dict) and c.get("id") and c.get("texto")]


def por_id(lista=None):
    lista = carregar_lista() if lista is None else lista
    return {c["id"]: c for c in lista}


def _autores_perto(contexto):
    ctx = _sem_acento(contexto.lower())
    achados = set()
    for autor, nomes in APELIDOS.items():
        for n in nomes:
            if re.search(r"(?<![a-z])" + re.escape(_sem_acento(n)) + r"(?![a-z])", ctx):
                achados.add(autor)
                break
    return achados


def _textos_da_option(opt):
    out = []

    def andar(v, chave=None):
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, list):
            for x in v:
                andar(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                if k in ("sources", "fonte", "fontes", "url"):
                    continue
                andar(x, k)

    if isinstance(opt, dict):
        for k in CAMPOS_TEXTO:
            if k in opt:
                andar(opt[k])
    return out


def citacoes_irregulares(opt, lista=None):
    """Trechos entre aspas atribuídos a um autor da lista que não batem com o texto exato."""
    lista = carregar_lista() if lista is None else lista
    problemas = []
    # Linhas geradas pelo próprio sistema com a citação exata, o autor e a obra da lista.
    # O título da obra também pode estar entre aspas e não deve ser confundido com uma fala.
    canonicas = []
    for c in lista:
        canonica = linha_do_angulo({"modo": "citacao", "citacao_id": c["id"]}, lista)
        canonicas.append(canonica)
        sem = canonica.replace("\u2014", "-").replace("\u2013", "-")
        if sem != canonica:
            canonicas.append(sem)
    canonicas.sort(key=len, reverse=True)
    for texto in _textos_da_option(opt):
        if "Citação: " in texto:
            for canonica in canonicas:
                if canonica in texto:
                    texto = texto.replace(canonica, " ")
        for m in ASPAS_RE.finditer(texto):
            trecho = next(g for g in m.groups() if g is not None)
            antes = texto[max(0, m.start() - 110):m.start()]
            depois = texto[m.end():m.end() + 110]
            # corta o contexto no fim da frase anterior / começo da seguinte, para não pegar outro autor
            antes = re.split(r"[.!?\n]", antes)[-1]
            depois = re.split(r"[.!?\n]", depois)[0]
            autores = _autores_perto(antes + " " + depois)
            if not autores:
                continue
            n = normalizar(trecho)
            if len(n) < 8:
                continue
            ok = False
            for c in lista:
                if c.get("autor") not in autores:
                    continue
                for cand in (c.get("texto"), c.get("original")):
                    cn = normalizar(cand)
                    if cn and (n == cn or (len(n) >= 25 and n in cn)):
                        ok = True
                        break
                if ok:
                    break
            if not ok:
                problemas.append(
                    "citação entre aspas atribuída a %s não está na lista verificada com o texto exato: \"%s\""
                    % ("/".join(sorted(autores)), trecho[:160])
                )
    return problemas


def _angulo(opt):
    a = opt.get("angulo_conservador") if isinstance(opt, dict) else None
    return a if isinstance(a, dict) else None


def linha_do_angulo(a, lista=None):
    """Texto que vai aparecer no site, dentro do ângulo da Timeline."""
    idx = por_id(lista)
    modo = str(a.get("modo") or "").strip().lower()
    cid = str(a.get("citacao_id") or a.get("id") or "").strip()
    comentario = str(a.get("comentario") or a.get("angulo") or "").strip()
    if modo == "citacao" and cid in idx:
        c = idx[cid]
        partes = [p for p in (c.get("obra"), str(c.get("ano")) if c.get("ano") not in (None, "", "s.d.") else "") if p]
        ref = ", ".join(partes)
        linha = "Citação: \"%s\" (%s%s%s)" % (
            c["texto"], c["autor"], ", " + ref if ref else "",
            "; tradução" if c.get("traducao") else "",
        )
    else:
        autor = str(a.get("autor") or "").strip()
        linha = "Ângulo inspirado em %s" % autor if autor else "Ângulo conservador"
    if comentario:
        linha += ": " + comentario if not linha.endswith(":") else " " + comentario
    return linha


def conferir_angulo(opt, lista=None):
    """Valida o campo angulo_conservador. Devolve lista de problemas (vazia = ok)."""
    lista = carregar_lista() if lista is None else lista
    idx = por_id(lista)
    a = _angulo(opt)
    if a is None:
        if isinstance(opt, dict) and opt.get("angulo_conservador"):
            return ["angulo_conservador precisa ser um objeto com modo, citacao_id ou autor"]
        return []
    modo = str(a.get("modo") or "").strip().lower()
    cid = str(a.get("citacao_id") or a.get("id") or "").strip()
    if modo not in ("citacao", "inspiracao"):
        return ["angulo_conservador com modo inválido (%r); use \"citacao\" ou \"inspiracao\"" % modo]
    if modo == "citacao":
        if cid not in idx:
            return ["angulo_conservador cita id fora da lista verificada: %r" % cid]
        c = idx[cid]
        autor = str(a.get("autor") or "").strip()
        if autor and normalizar(autor) != normalizar(c["autor"]):
            return ["angulo_conservador: autor %r não confere com o id %s (%s)" % (autor, cid, c["autor"])]
        return []
    autor = str(a.get("autor") or "").strip()
    if not autor or not _autores_perto(autor):
        return ["angulo_conservador de inspiração precisa de um autor da lista (veio %r)" % autor]
    if cid:
        return ["angulo_conservador de inspiração não deve trazer citacao_id"]
    coment = str(a.get("comentario") or "")
    if any(q in coment for q in ('"', "\u201c", "\u201d", "\u00ab")):
        return ["angulo_conservador de inspiração não pode ter aspas: sem citação, use interpretação sem aspas"]
    return []


def aplicar_angulo(opt, lista=None):
    """Confere o ângulo e o escreve no timeline.angle, que o site mostra. Levanta ValueError se irregular."""
    lista = carregar_lista() if lista is None else lista
    problemas = conferir_angulo(opt, lista) + citacoes_irregulares(opt, lista)
    if problemas:
        raise ValueError("option '%s': %s" % (opt.get("title") or "?", "; ".join(problemas)))
    a = _angulo(opt)
    if a is None:
        return opt
    idx = por_id(lista)
    modo = str(a.get("modo") or "").strip().lower()
    cid = str(a.get("citacao_id") or a.get("id") or "").strip()
    limpo = {"modo": modo}
    if modo == "citacao":
        c = idx[cid]
        limpo.update({
            "citacao_id": cid,
            "autor": c["autor"],
            "texto": c["texto"],
            "obra": c.get("obra"),
            "ano": c.get("ano"),
            "traducao": bool(c.get("traducao")),
            "fonte_url": c.get("fonte_url"),
        })
    else:
        autor = str(a.get("autor") or "").strip()
        for nome in APELIDOS:
            if normalizar(autor) in [normalizar(x) for x in APELIDOS[nome]] or normalizar(autor) == normalizar(nome):
                autor = nome
                break
        limpo["autor"] = autor
    coment = str(a.get("comentario") or a.get("angulo") or "").strip()
    if coment:
        limpo["comentario"] = coment
    opt["angulo_conservador"] = limpo
    linha = linha_do_angulo(limpo, lista)
    tl = opt.get("timeline")
    if not isinstance(tl, dict):
        tl = {"rende": False, "motivo": "Não sustenta artigo agora."}
        opt["timeline"] = tl
    chave = "angle" if tl.get("rende") else "motivo"
    atual = str(tl.get(chave) or tl.get("angle") or "").strip()
    if linha not in atual:
        tl[chave] = (atual + " " + linha).strip() if atual else linha
    return opt


def tem_angulo(doc):
    for s in (doc or {}).get("slots") or []:
        for o in s.get("options") or []:
            if isinstance(o, dict) and _angulo(o):
                return True
    return False


def lista_para_prompt(lista=None):
    lista = carregar_lista() if lista is None else lista
    linhas = []
    for c in lista:
        marca = " (tradução)" if c.get("traducao") else ""
        ano = "" if c.get("ano") in (None, "", "s.d.") else ", %s" % c.get("ano")
        linhas.append("- %s | %s | \"%s\"%s | %s%s" % (c["id"], c["autor"], c["texto"], marca, c.get("obra") or "", ano))
    return "\n".join(linhas)


def _self_test():
    lista = carregar_lista()
    assert 40 <= len(lista) <= 70, len(lista)
    ids = [c["id"] for c in lista]
    assert len(ids) == len(set(ids))
    for c in lista:
        assert c["autor"] in APELIDOS, c["autor"]
        assert c.get("fonte_url", "").startswith("http"), c["id"]
        assert not re.search("[\u2014\u2013]", c["texto"]), c["id"]
        if c.get("traducao"):
            assert c.get("original"), c["id"]
    idx = por_id(lista)
    nelson = idx["nelson-01"]["texto"]

    base = {"title": "Teste", "fact": "Fato.", "caption": "Legenda?"}
    # citação válida pelo id
    o = dict(base, angulo_conservador={"modo": "citacao", "citacao_id": "nelson-01", "comentario": "O consenso da imprensa não é prova."})
    aplicar_angulo(o, lista)
    assert o["angulo_conservador"]["texto"] == nelson
    assert nelson in o["timeline"]["motivo"], o["timeline"]
    # id inexistente
    o = dict(base, angulo_conservador={"modo": "citacao", "citacao_id": "thatcher-99"})
    try:
        aplicar_angulo(o, lista)
        raise SystemExit("deveria recusar id fora da lista")
    except ValueError as e:
        assert "fora da lista" in str(e)
    # citação inventada entre aspas atribuída a Thatcher
    o = dict(base, script="Como disse Thatcher, \"o problema do socialismo é que um dia acaba o dinheiro dos outros\".")
    try:
        aplicar_angulo(o, lista)
        raise SystemExit("deveria recusar citação fora da lista")
    except ValueError as e:
        assert "não está na lista" in str(e), e
    # frase apócrifa atribuída a Burke
    o = dict(base, caption="Burke já dizia: \"tudo o que é necessário para o triunfo do mal é que os homens bons não façam nada\".")
    assert citacoes_irregulares(o, lista)
    # texto exato da lista entre aspas, atribuído, passa
    o = dict(base, script="Nelson Rodrigues resumiu: \"%s\" E isso vale hoje?" % nelson)
    assert not citacoes_irregulares(o, lista), citacoes_irregulares(o, lista)
    # texto alterado não passa
    o = dict(base, script="Nelson Rodrigues resumiu: \"Toda unanimidade é burra e perigosa\".")
    assert citacoes_irregulares(o, lista)
    # aspas sem autor da lista perto não são problema
    o = dict(base, script="O ministro disse \"vamos resolver\" e saiu.")
    assert not citacoes_irregulares(o, lista)
    # inspiração com aspas é barrada
    o = dict(base, angulo_conservador={"modo": "inspiracao", "autor": "Olavo de Carvalho", "comentario": "Como ele dizia, \"o socialismo promete\"."})
    try:
        aplicar_angulo(o, lista)
        raise SystemExit("deveria recusar inspiração com aspas")
    except ValueError:
        pass
    # inspiração sem aspas passa e aparece no ângulo
    o = dict(base, timeline={"rende": True, "angle": "Artigo sobre o tema."},
             angulo_conservador={"modo": "inspiracao", "autor": "Thomas Sowell", "comentario": "Cobrar de quem decide o preço de errar."})
    aplicar_angulo(o, lista)
    assert "Ângulo inspirado em Thomas Sowell" in o["timeline"]["angle"], o["timeline"]
    # tradução: o original em inglês também é aceito
    o = dict(base, script="Reagan disse: \"government is not the solution to our problem; government is the problem\".")
    assert not citacoes_irregulares(o, lista), citacoes_irregulares(o, lista)
    print("citacoes_pauta: ok (%d citações)" % len(lista))


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        _self_test()
    else:
        print(lista_para_prompt())
