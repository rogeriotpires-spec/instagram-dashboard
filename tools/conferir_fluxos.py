import copy, json, os, sys, traceback, subprocess
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tools"))
import modelos_ia as M
import ia_comum as C

nome = sys.argv[1]
chamadas = []
erros_api = []
post = M._post

def verificar(url, chave, payload, timeout):
    modelo = payload.get("model")
    info = {k: payload[k] for k in ("model", "temperature", "reasoning_effort", "max_tokens", "max_completion_tokens") if k in payload}
    info["response_format"] = (payload.get("response_format") or {}).get("type")
    info["nome"] = getattr(_local, "nome", None)
    chamadas.append(info)
    problemas = []
    if modelo not in (M.MODELO_GERACAO, M.MODELO_CONFERENCIA):
        problemas.append("modelo inesperado")
    if "max_tokens" in payload or "max_completion_tokens" not in payload:
        problemas.append("limite de tokens incompatível")
    if modelo == M.MODELO_CONFERENCIA and "temperature" in payload:
        problemas.append("temperature no Sol")
    if modelo == M.MODELO_GERACAO and "temperature" in payload and payload.get("reasoning_effort") != "none":
        problemas.append("temperature com raciocínio")
    if info["response_format"] not in ("json_object", "json_schema"):
        problemas.append("response_format inesperado")
    if problemas:
        erros_api.extend(problemas)
        raise RuntimeError("parâmetros incompatíveis: " + ", ".join(problemas))
    res = post(url, chave, payload, timeout)
    info["status"] = res[0]
    if res[0] != 200:
        erros_api.append("HTTP %s: %s" % (res[0], M._redigir(res[1].decode("utf8", "replace"))[:300]))
    return res

M._post = verificar
_completar = M.completar
import threading
_local = threading.local()
def _registrar_completar(mensagens, **kw):
    _local.nome = kw.get("schema_nome")
    return _completar(mensagens, **kw)
M.completar = _registrar_completar

def bloquear(*a, **k):
    raise RuntimeError("acesso ao GitHub bloqueado no ensaio")

C.gh_api = bloquear
C.fechar_issue = bloquear
os.environ.pop("GITHUB_OUTPUT", None)

agora = C.agora_sp()
ed_nome, edicao = C.edicao_recente()
noticias, _ = C.resumir_noticias(edicao)
n = noticias[0]
fonte = n["outlets"][0]

def mudou():
    r = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if "__pycache__" not in l]

def ler(p):
    return json.loads(Path(p).read_text(encoding="utf8"))

saida = {}
try:
    if nome == "programa":
        import gerar_programa as P
        sys.argv = ["gerar_programa.py", "--refazer"]
        p = P.gerar(agora=agora)
        d = ler(p)
        if d.get("generated") != agora.replace(microsecond=0).isoformat():
            raise RuntimeError("programa não foi gerado de novo")
        saida = {"arquivo": str(Path(p).relative_to(ROOT)), "titulo": d.get("titulo"), "itens": [i.get("titulo") for i in d.get("itens", [])]}
        if not saida["itens"] or not saida["titulo"]:
            raise RuntimeError("programa incompleto")
    elif nome == "artigo":
        import gerar_artigo as A
        pedido = {"id": "ensaio-troca-modelo-artigo", "modo": "novo",
                  "pauta": {"titulo": n["title"], "fato": n["summary"], "fact": n["summary"], "sources": n["outlets"]}}
        Path("/tmp/pedido-ensaio-artigo.json").write_text(json.dumps(pedido, ensure_ascii=False), encoding="utf8")
        p = A.gerar(pedido_path="/tmp/pedido-ensaio-artigo.json")
        d = ler(p)
        saida = {"titulo": d.get("titulo"), "palavras": len((d.get("texto") or "").split()), "inicio": (d.get("texto") or "")[:400]}
        if not saida["palavras"]:
            raise RuntimeError("artigo vazio")
    elif nome == "analises":
        import gerar_analises as A
        A.gerar()
        docs = [ler(ROOT / "analises" / ("p%d.json" % k)) for k in (1, 7, 30, 60, 90)]
        a = ler(ROOT / "analysis.json")
        saida = {"headline": a.get("headline"), "periodos": len(docs)}
    elif nome == "programa_avulso":
        import gerar_programa_avulso as A
        import gerar_programa as P
        dia = P.data_da_pauta(C.ler_json(ROOT / "programa" / "config.json") or {}, agora)
        issue = {"number": 9999901, "title": A.PREFIXO + " " + n["title"], "created_at": agora.isoformat(),
                 "body": "Data da pauta: %s\nPedido: %s\n%s\nEdição de origem: %s\nNotícia de origem: %s" %
                         (dia.isoformat(), fonte["url"], n["title"], ed_nome, n["id"])}
        C.issues_abertas = lambda prefixo: [issue]
        ok = A.gerar(fechar=False)
        d = C.ler_json(ROOT / "programa" / (dia.isoformat() + ".json")) or {}
        itens = [i for i in d.get("itens", []) if i.get("issue") == 9999901]
        if not ok or not itens:
            raise RuntimeError("item avulso não foi incluído")
        saida = {"titulo": itens[0].get("titulo")}
    elif nome == "sob_demanda":
        import gerar_sob_demanda as S
        issue = {"number": 9999902, "title": S.PREFIXO + " " + n["title"], "created_at": agora.isoformat(),
                 "body": "Edição: %s\nItem: %s\nTítulo: %s\nResumo: %s\nFontes:\n- %s %s\nFormato: reel" %
                         (ed_nome, n["id"], n["title"], n["summary"], fonte["name"], fonte["url"])}
        C.issues_abertas = lambda prefixo: [issue]
        ok = S.gerar(obrigatorio=True, fechar=False)
        d = ler(ROOT / "pautas" / "sob-demanda.json")
        itens = [i for i in d.get("items", []) if i.get("issue") == 9999902]
        if not ok or not itens:
            raise RuntimeError("pauta sob demanda não foi gerada")
        saida = {"legendas": [o.get("caption") for o in itens[0]["options"]]}
    elif nome == "quentes":
        import gerar_quentes as Q
        ok = Q.gerar(com_sob=False)
        if not chamadas:
            # Somente no ensaio, fornece candidatos reais com horário recente para exercitar o modelo.
            print("ensaio: poucos candidatos frescos ou limite diário; usando candidatos simulados com notícias reais")
            path = ROOT / "pautas" / "quentes.json"
            C.gravar_json(path, {"alerts": []})
            pub = (agora - timedelta(minutes=20)).isoformat()
            Q._candidatos = lambda atual, anterior, ag: [
                {**copy.deepcopy(x), "published": pub, "novo_na_edicao": True} for x in noticias[:4]
            ]
            ok = Q.gerar(com_sob=False, agora=agora)
            saida["candidatos_simulados"] = True
        d = ler(ROOT / "pautas" / "quentes.json")
        saida.update({"mudou": bool(ok), "alertas": [a.get("title") for a in (d.get("alerts") or [])][:3]})
    elif nome == "brasil_exterior":
        import brasil_exterior as B
        arquivo = ROOT / "noticias" / "brasil-no-exterior.json"
        if arquivo.exists():
            arquivo.unlink()
        sys.argv = ["brasil_exterior.py", str(arquivo)]
        B.main()
        feitos = {c.get("schema") for c in []}
        d = ler(arquivo)
        saida = {"itens": len(d.get("items") or []), "cards": len(d.get("cards") or [])}
        schemas = {c.get("nome") for c in chamadas}
        if "traduzir_imprensa" not in schemas or "resumos_imprensa" not in schemas:
            lead = "El gobierno de Brasil anunció este sábado nuevas medidas para reducir los impuestos sobre los alimentos básicos, según informó el Ministerio de Hacienda."
            it = {"titulo_original": "Brasil anuncia reducción de impuestos a los alimentos básicos",
                  "veiculo": "El País", "pais": "Espanha", "url": "https://elpais.com/internacional/ensaio.html",
                  "publicado_em": agora.isoformat()}
            saida["complemento_com_texto_simulado"] = True
            if "traduzir_imprensa" not in schemas:
                B.traduzir([it])
                if not it.get("titulo"):
                    raise RuntimeError("tradução sem resultado")
            if "resumos_imprensa" not in schemas:
                B.resumir([it], leitor=lambda url, limite: {"title": it["titulo_original"], "description": lead, "text": lead})
                if not it.get("resumo"):
                    raise RuntimeError("resumo sem resultado")
    elif nome == "qa":
        import qa_edicao as Q
        item = copy.deepcopy((edicao.get("items") or [])[0])
        outlets = item.get("outlets") or item.get("sources") or []
        link = outlets[0]["url"]
        coleta = {"portais": [{"nome": outlets[0].get("nome") or outlets[0].get("name") or "Jornal",
                              "manchetes": [{"titulo": item["title"], "link": link, "descricao": item.get("summary") or item["title"]}]}]}
        ed = {"items": [item]}
        Q._itens_com_frase_reprovada = lambda edicao, graves: [item]
        msgs = Q.reescrever_reprovados(ed, coleta, ["erro de ensaio"])
        saida = {"mensagens": msgs, "resumo": item.get("summary")}
    else:
        raise ValueError("fluxo desconhecido")
    status = "ok"
    erro = ""
except BaseException as e:
    status = "falhou"
    erro = "%s: %s" % (type(e).__name__, M._redigir(str(e)))
    traceback.print_exc()

if not chamadas and status == "ok":
    status = "falhou"
    erro = "nenhuma chamada à IA"
if erros_api:
    status = "falhou"
    erro = (erro + " | " if erro else "") + "; ".join(erros_api)

total, por = M.custo_usd()
res = {"fluxo": nome, "status": status, "erro": erro, "chamadas": chamadas, "usd": total, "uso": por, "saida": saida, "alterados": mudou()}
Path("/tmp/conferencia").mkdir(exist_ok=True)
Path("/tmp/conferencia/%s.json" % nome).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf8")
print("RESULTADO", json.dumps(res, ensure_ascii=False))
