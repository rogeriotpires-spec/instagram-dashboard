"""Aponta pautas repetidas: compara cada opção (conteúdo) ou item (programa) com os 3 dias anteriores
e com os outros itens do mesmo dia. Uso:
  python3 tools/repeticao.py pautas/AAAA-MM-DD.json
  python3 tools/repeticao.py programa/AAAA-MM-DD.json
Sai com erro (1) se achar repetição sem o campo "desdobramento" preenchido.
No programa, tools/gerar_programa.py pode pedir os títulos a cortar (só itens novos)
em vez de abortar a pauta inteira."""
import json, os, re, sys, glob, unicodedata
from datetime import date, timedelta

STOP = set("""para pela pelo pelos pelas como mais menos sobre entre desde quando onde quem qual quais porque porquê
este esta isto esse essa isso aquele aquela seus suas dele dela deles delas nosso nossa voce você vocês eles elas
ainda depois antes agora hoje ontem amanha amanhã semana dias anos sendo será foram fosse tinha teve tem têm vai vão
pode podem deve devem fazer feito disse diz dizer contra todo toda todos todas cada outro outra outros outras muito muita
porque então assim também tambem apenas mesmo mesma nunca sempre nada tudo algo alguem alguém governo brasil
""".split())

def norm(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return {w for w in re.findall(r"[a-z0-9][a-z0-9.,]*[a-z0-9]|[a-z0-9]", t) if (len(w) >= 4 or w.isdigit()) and w not in STOP}

def sim(a, b):
    if not a or not b: return 0
    return len(a & b) / min(len(a), len(b))  # sobreposição relativa ao texto menor

def itens(path):
    d = json.load(open(path, encoding="utf-8")); out = []
    if "slots" in d:
        for s in d["slots"]:
            for i, o in enumerate(s.get("options", [])):
                out.append((f'{s.get("time","")} opção {"AB"[i] if i < 2 else i+1}', o.get("title", ""), (o.get("title", "") + " " + o.get("fact", "")), o.get("desdobramento"), False))
    elif "itens" in d:
        for k, x in enumerate(d["itens"]):
            txt = " ".join([x.get("titulo", ""), x.get("resumo", "")] + list(x.get("contexto") or []))
            avulso = bool(x.get("avulsa") or x.get("pedido"))
            out.append((f"item {k+1}", x.get("titulo", ""), txt, x.get("desdobramento") or avulso, avulso))
    return out

def _coletar(path):
    pasta = os.path.dirname(path); dia = os.path.basename(path)[:10]
    d0 = date.fromisoformat(dia); limiar = 0.42 if pasta.endswith("programa") else 0.38
    atuais = [(r, t, norm(txt), dd, avulso) for r, t, txt, dd, avulso in itens(path)]
    anteriores = []
    for k in range(1, 4):
        f = os.path.join(pasta, (d0 - timedelta(days=k)).isoformat() + ".json")
        if os.path.exists(f): anteriores += [(f"{os.path.basename(f)[:10]} {r}", t, norm(txt)) for r, t, txt, _, _ in itens(f)]
    excluidos = []
    # temas apagados com a lixeira não voltam: os "excluidos" do próprio dia e dos 3 anteriores contam como já usados
    for k in range(0, 4):
        f = os.path.join(pasta, (d0 - timedelta(days=k)).isoformat() + ".json")
        if os.path.exists(f):
            for x in json.load(open(f, encoding="utf-8")).get("excluidos", []):
                excluidos.append((f"excluído pelo usuário em {os.path.basename(f)[:10]}", x.get("titulo", ""), norm(x.get("titulo", ""))))
    if pasta.endswith("pautas"):
        for extra, chave, campo_t, campo_f in (("sob-demanda.json", "items", None, None), ("quentes.json", "alerts", "title", "fact")):
            f = os.path.join(pasta, extra)
            if not os.path.exists(f): continue
            for x in json.load(open(f, encoding="utf-8")).get(chave, []):
                quando = (x.get("done") or x.get("requested") or x.get("time") or "")[:10]
                if not quando or not (d0 - timedelta(days=3)).isoformat() <= quando < dia: continue
                if chave == "items":
                    for o in x.get("options", []): anteriores.append((f"sob demanda {quando}", o.get("title", ""), norm(o.get("title", "") + " " + o.get("fact", ""))))
                else: anteriores.append((f"pauta quente {quando}", x.get(campo_t, ""), norm(x.get(campo_t, "") + " " + x.get(campo_f, ""))))
    achados = []
    for i, (r, t, w, dd, avulso) in enumerate(atuais):
        for r2, t2, w2 in anteriores:
            s = sim(w, w2)
            if s >= limiar:
                ok = bool(dd and not r2.startswith("excluído"))
                achados.append((s, ok, f'{r} "{t}" repete {r2} "{t2}" ({s:.0%})', None if ok else t))
        for r2, t2, w2 in excluidos:  # compara título com título (o excluído só tem título)
            wt = norm(t); s = sim(wt, w2)
            if s >= 0.5 and len(wt & w2) >= 3:
                achados.append((s, False, f'{r} "{t}" repete tema {r2} "{t2}" ({s:.0%})', t))
        for r2, t2, w2, dd2, avulso2 in atuais[i+1:]:
            if r.split(" ")[0] == r2.split(" ")[0] and pasta.endswith("pautas"): continue  # opções A e B do mesmo horário já são temas diferentes por regra
            s = sim(w, w2)
            if s >= (0.24 if pasta.endswith("programa") else limiar):
                # Um avulso é adicional aos itens já aprovados.
                ok = avulso or avulso2 or bool(dd and dd2)
                msg = f'{r} "{t}" repete {r2} "{t2}" no mesmo dia ({s:.0%})'
                if not ok:
                    msg += ": funda os dois num item só"
                # Entre itens regulares, preserve o que tiver um desdobramento.
                drop = None
                if not ok:
                    if dd and not dd2:
                        drop = t2
                    elif dd2 and not dd:
                        drop = t
                    else:
                        drop = t2  # dois novos: fica o que veio primeiro
                achados.append((s, ok, msg, drop))
    return pasta, achados

def titulos_para_cortar(path):
    """Títulos de itens NOVOS do programa que devem sair para a pauta passar no verificador."""
    pasta, achados = _coletar(path)
    if not pasta.endswith("programa"):
        return []
    vistos, out = set(), []
    for s, ok, msg, drop in achados:
        if ok or not drop:
            continue
        k = drop.strip().lower()
        if k and k not in vistos:
            vistos.add(k)
            out.append(drop)
    return out

def main():
    path = sys.argv[1]
    pasta, achados = _coletar(path)
    ruins = [a for a in achados if not a[1]]
    for s, dd, msg, _drop in sorted(achados, key=lambda a: a[0], reverse=True):
        print(("OK (mantido) " if dd else "REPETIDO: ") + msg)
    if not achados: print("sem repetição")
    sys.exit(1 if ruins else 0)

if __name__ == "__main__":
    main()
