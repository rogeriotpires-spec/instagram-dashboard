"""Testes simulados da revisão editorial final da pauta. Não chama a IA.

Uso: python3 tools/teste_revisao_pauta.py --self-test
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gerar_pauta as g
import citacoes_pauta as CIT
import revisao_pauta as REF

DIA = date(2027, 1, 2)
PLAN = [
    {"time": "10h", "type": "r", "kind": "Reel"},
    {"time": "14h", "type": "i", "kind": "Imagem"},
    {"time": "Noite", "type": "s", "kind": "Stories"},
]
URLS = ["https://exemplo.com/%d" % i for i in range(6)]


def op(i, tipo, title, fact):
    o = {
        "title": title, "tone": "contundente", "fact": fact,
        "sources": [{"name": "Exemplo", "url": URLS[i]}],
        "caption": "Texto informativo sobre o assunto.",
        "risk": "baixo", "risk_note": "Fato público.",
        "timeline": {"rende": True, "angle": "Análise do assunto."},
    }
    if tipo == "r":
        o.update(script="Roteiro informativo.", hooks=["Veja isto.", "E agora?"], screen_text=["Notícia"])
    elif tipo == "i":
        o.update(style="cartaz", art_text=["Notícia"], faces="", prompt="Cartaz sobre a notícia.")
    elif tipo == "s":
        o.update(poll={"question": "Você viu a notícia?", "options": ["Sim", "Não"]})
    return g._normalizar_option(o, tipo, set(URLS))


def documento():
    return {
        "date": DIA.isoformat(), "summary": "Resumo", "agenda": [], "excluidos": [],
        "slots": [
            {"time": "10h", "type": "r", "kind": "Reel", "options": [
                op(0, "r", "Fachin propõe mudanças no regimento do STF", "Fachin quer reunir ministros do STF para discutir o regimento."),
            ]},
            {"time": "14h", "type": "i", "kind": "Imagem", "options": [
                op(1, "i", "Lula veta proteção de verbas universitárias", "Lula vetou a proteção das verbas das universidades."),
            ]},
            {"time": "Noite", "type": "s", "kind": "Stories", "options": [
                op(2, "s", "EUA e Israel atacam instalações do Irã", "Estados Unidos e Israel realizaram ataques militares contra o Irã."),
                op(3, "s", "Tempestades atingem municípios do litoral", "Há aviso de tempestade para municípios litorâneos."),
            ]},
        ],
    }


class Falsa:
    def __init__(self, citacoes=None, tom_falha=False):
        self.chamadas = []
        self.citacoes = list(citacoes or [])
        self.tom_falha = tom_falha
        self.slots14 = 0
        self.pares = []

    def __call__(self, mensagens, **kw):
        nome = kw.get("schema_nome")
        self.chamadas.append((nome, mensagens))
        if nome == "pauta_slot":
            self.slots14 += 1
            if self.slots14 == 1:
                ruim = op(4, "i", "Governo anuncia novas tarifas", "O governo anunciou tarifas.")
                ruim["sources"] = []
                return {"slot": {"time": "14h", "options": [ruim]}}
            repetida = op(0, "i", "Fachin propõe mudanças no regimento do STF", "Fachin quer reunir ministros do STF para discutir o regimento.")
            nova = op(4, "i", "Senado discute imposto sobre apostas esportivas", "O Senado discute a cobrança de imposto sobre apostas.")
            return {"slot": {"time": "14h", "options": [repetida, nova]}}
        dados = json.loads(mensagens[1]["content"])
        if nome == "pauta_tom":
            out = []
            for x in dados["options"]:
                r = {"id": x["id"], "angulo": "Basta de abuso contra o cidadão."}
                for k in x["campos_para_reescrever"]:
                    v = x[k]
                    if isinstance(v, list):
                        r[k] = ["Forte: " + str(t) for t in v] if k != "art_text" else ["Cobrança firme"]
                    elif isinstance(v, dict):
                        r[k] = {"question": "Basta de abuso?", "options": ["Sim, basta", "Não"]}
                    else:
                        r[k] = "FORTE. " + v
                r["fact"] = "fato alterado"
                out.append(r)
            return {"options": out}
        if nome == "pauta_conferencia":
            return {"options": [
                {"id": x["id"], "tom_ok": (not self.tom_falha) and x["caption"].startswith("FORTE"), "fatos_ok": True}
                for x in dados["options"]
            ], "principais": ["0.0", "1.0"]}
        if nome == "pauta_citacao":
            if self.citacoes:
                return self.citacoes.pop(0)
            return {"modo": "nenhuma", "motivo": "nenhuma"}
        if nome == "pauta_citacao_conjunta":
            self.esforco = os.environ.get("OPENAI_REASONING_FORTE")
            self.modelo_conjunto = os.environ.get("OPENAI_MODEL")
            return {"pares": self.pares}
        if nome == "pauta_conferir_citacao":
            cid = dados["citacao"]["id"]
            return {"pertinente": cid != "chesterton-04", "fatos_ok": True, "motivo": "teste"}
        raise AssertionError("chamada inesperada: %s" % nome)


def rodar(doc, falsa, acao="executar"):
    with tempfile.TemporaryDirectory() as td:
        pasta = Path(td) / "pautas"
        pasta.mkdir()
        arquivo = pasta / "2027-01-02.json"
        g._gravar(doc, arquivo)
        insumos = {"slots": PLAN, "noticias": [], "x_trends": [], "pautas_recentes": [], "excluidos": [], "excluidos_hoje": []}
        with mock.patch.object(g.modelos_ia, "completar", falsa), \
             mock.patch.object(g, "_prompt_sistema", lambda *a, **k: "sistema"):
            rev = REF.Revisao(g, DIA, "2027-01-02T10:00:00-03:00", insumos, set(URLS), arquivo)
            getattr(rev, acao)(doc)
        return doc


def citacoes(doc):
    return [
        (o, o["angulo_conservador"])
        for s in doc["slots"] for o in s["options"]
        if (o.get("angulo_conservador") or {}).get("modo") == "citacao"
    ]


def self_test():
    idx = CIT.por_id()

    # fluxo completo: completa 14h, reforça os três horários e corrige a falta de citação
    base = documento()
    antes = {o["title"]: (o["fact"], o["sources"]) for s in base["slots"] for o in s["options"]}
    f = Falsa(citacoes=[
        {"modo": "inspiracao", "autor": "Edmund Burke", "comentario": "Limites ao poder."},
    ])
    # o primeiro tema recusa inspiração e depois recebe citação válida
    f.citacoes.append({"modo": "citacao", "citacao_id": "sowell-01", "comentario": "O STF decide sem pagar pelo estrago."})
    d = rodar(base, f)
    assert [len(s["options"]) for s in d["slots"]] == [1, 2, 2], [len(s["options"]) for s in d["slots"]]
    assert f.slots14 == 2
    assert d["slots"][1]["options"][0]["title"].startswith("Lula")
    assert d["slots"][1]["options"][1]["title"].startswith("Senado")
    for s in d["slots"]:
        for o in s["options"]:
            assert o["caption"].startswith("FORTE"), o
            if o["title"] in antes:
                assert (o["fact"], o["sources"]) == antes[o["title"]]
    cs = citacoes(d)
    assert len(cs) == 1, cs
    o, a = cs[0]
    c = idx["sowell-01"]
    assert a["citacao_id"] == "sowell-01"
    assert '"%s"' % c["texto"] in o["timeline"]["angle"]
    assert c["autor"] in o["timeline"]["angle"] and c["obra"] in o["timeline"]["angle"]
    pedidos = [m for n, m in f.chamadas if n == "pauta_citacao"]
    assert len(pedidos) == 2 and "OBRIGATORIAMENTE" in pedidos[0][0]["content"]
    assert json.loads(pedidos[0][1]["content"])["tema"]["title"].startswith("Fachin")

    # citação fraca existente sai; id fora da lista e texto adulterado são barrados
    d = documento()
    d["slots"][0]["options"][0]["angulo_conservador"] = {
        "modo": "citacao", "citacao_id": "chesterton-04", "comentario": "Comparação forçada.",
    }
    CIT.aplicar_angulo(d["slots"][0]["options"][0])
    d["slots"][2]["options"][0]["angulo_conservador"] = {
        "modo": "citacao", "citacao_id": "sowell-02", "comentario": "Ligação fraca com o Irã.",
    }
    CIT.aplicar_angulo(d["slots"][2]["options"][0])
    f = Falsa(citacoes=[
        {"modo": "citacao", "citacao_id": "inventada-99", "comentario": "Comentário."},
        {"modo": "citacao", "citacao_id": "sowell-01", "texto": "Frase inventada atribuída ao autor.", "comentario": "Comentário."},
        {"modo": "citacao", "citacao_id": "campos-02", "comentario": "O governo cobra cada vez mais do cidadão."},
    ])
    d = rodar(d, f, "garantir_citacao")
    ids = [a["citacao_id"] for _, a in citacoes(d)]
    assert ids == ["campos-02"], ids
    dump = json.dumps(d, ensure_ascii=False)
    assert idx["sowell-02"]["texto"] not in dump and idx["chesterton-04"]["texto"] not in dump
    assert "Frase inventada" not in dump

    # opção só para redes também mostra a citação na página
    d = documento()
    d["slots"][0]["options"][0]["timeline"] = {"rende": False, "motivo": "Só rede."}
    f = Falsa(citacoes=[{"modo": "citacao", "citacao_id": "sowell-01", "comentario": "Crítica firme ao STF."}])
    d = rodar(d, f, "garantir_citacao")
    assert citacoes(d)
    o, a = citacoes(d)[0]
    assert idx[a["citacao_id"]]["texto"] in o["timeline"]["angle"]

    # citação pertinente que já veio é mantida sem nova chamada
    d = documento()
    d["slots"][1]["options"][0]["angulo_conservador"] = {
        "modo": "citacao", "citacao_id": "campos-02", "comentario": "O governo tira recursos.",
    }
    CIT.aplicar_angulo(d["slots"][1]["options"][0])
    f = Falsa()
    d = rodar(d, f, "garantir_citacao")
    assert [a["citacao_id"] for _, a in citacoes(d)] == ["campos-02"]
    assert not [n for n, _ in f.chamadas if n == "pauta_citacao"]

    # se nenhuma servir, não força citação fraca e não derruba a pauta
    d = documento()
    d = rodar(d, Falsa(), "garantir_citacao")
    assert not citacoes(d) and any("nenhuma citação" in x for x in d.get("avisos") or [])

    # citação irregular dentro do texto continua barrada
    d = documento()
    ruim = copy.deepcopy(d["slots"][1]["options"][0])
    ruim["caption"] = 'Como disse Ronald Reagan, "o governo sempre pode roubar tudo de todos".'
    try:
        g._normalizar_option(ruim, "i", set(URLS))
    except ValueError as e:
        assert "citação" in str(e), e
    else:
        raise AssertionError("citação fora da lista deveria ser barrada")

    # 14h com duas opções não refaz; se as tentativas falharem, mantém a opção existente
    d = documento()
    d["slots"][1]["options"].append(op(4, "i", "Senado discute imposto sobre apostas", "O Senado discute imposto."))
    f = Falsa()
    rodar(d, f, "completar_14h")
    assert f.slots14 == 0

    class SempreRuim(Falsa):
        def __call__(self, mensagens, **kw):
            self.slots14 += 1
            return {"slot": {"time": "14h", "options": []}}

    d = documento()
    f = SempreRuim()
    d = rodar(d, f, "completar_14h")
    assert f.slots14 == 3 and len(d["slots"][1]["options"]) == 1

    # correção de fatos: troca a opção errada, recusa fonte inventada e completa imagem sem prompt
    with tempfile.TemporaryDirectory() as td:
        arquivo = Path(td) / "pautas" / "2027-01-02.json"
        arquivo.parent.mkdir()
        d = documento()
        d["slots"][0]["options"][0]["fact"] = "Fachin quer ampliar decisões monocráticas."
        noticias = [{"title": "Fachin propõe limitar decisões monocráticas", "summary": "Fachin quer discutir limites às decisões monocráticas.",
                     "outlets": [{"name": "Exemplo", "url": URLS[0]}]}]
        certa = copy.deepcopy(d["slots"][0]["options"][0])
        certa["fact"] = "Fachin quer discutir limites às decisões monocráticas."
        inventada = op(4, "i", "Outro assunto", "Outro fato.")
        inventada["sources"] = [{"name": "Fake", "url": "https://inventado.example/x"}]
        chamadas = []

        def falso(mensagens, **kw):
            chamadas.append(kw.get("schema_nome"))
            if len(chamadas) == 1:
                return {"trocas": [
                    {"id": "0.0", "motivo": "inverteu a notícia", "option": certa},
                    {"id": "1.0", "motivo": "teste", "option": inventada},
                ]}
            imagem = op(4, "i", "Senado discute imposto sobre apostas", "O Senado discute imposto sobre apostas.")
            imagem.pop("prompt")
            imagem.pop("art_text")
            return {"trocas": [{"id": "1.0", "motivo": "troca de tema", "option": imagem}]}

        insumos = {"slots": PLAN, "noticias": noticias, "pautas_recentes": [], "excluidos": []}
        with mock.patch.object(g.modelos_ia, "completar", falso):
            rev = REF.Revisao(g, DIA, "x", insumos, set(URLS), arquivo)
            rev.corrigir_temas(d)
        assert d["slots"][0]["options"][0]["fact"] == certa["fact"]
        assert len(chamadas) == 2
        im = d["slots"][1]["options"][0]
        assert im["title"] == "Senado discute imposto sobre apostas" and im["prompt"] and im["art_text"]

        # o modelo completo vale só durante a chamada de revisão e o ambiente volta ao normal
        antes = os.environ.get("OPENAI_MODEL")
        vistos = []
        with mock.patch.object(g.modelos_ia, "completar", lambda *a, **k: vistos.append(os.environ.get("OPENAI_MODEL")) or {}):
            rev.modelo_completo = True
            rev.ia("sistema", {}, "teste")
        assert vistos == [g.modelos_ia.MODELO_CONFERENCIA] and os.environ.get("OPENAI_MODEL") == antes

    # se as tentativas falharem, o modelo forte escolhe entre os temas principais com raciocínio médio
    d = documento()
    f = Falsa()
    f.pares = [
        {"id": "9.9", "citacao_id": "sowell-01", "comentario": "Tema inexistente."},
        {"id": "0.0", "citacao_id": "chesterton-04", "comentario": "Ligação forçada."},
        {"id": "1.0", "citacao_id": "campos-02", "comentario": "O governo tira das universidades o que toma do cidadão."},
    ]
    antes_esforco = os.environ.get("OPENAI_REASONING_FORTE")
    antes_modelo = os.environ.get("OPENAI_MODEL")
    d = rodar(d, f, "garantir_citacao")
    assert [a["citacao_id"] for _, a in citacoes(d)] == ["campos-02"], citacoes(d)
    assert d["slots"][1]["options"][0].get("angulo_conservador")
    assert f.esforco == "medium" and f.modelo_conjunto == g.modelos_ia.MODELO_CONFERENCIA
    assert os.environ.get("OPENAI_REASONING_FORTE") == antes_esforco
    assert os.environ.get("OPENAI_MODEL") == antes_modelo

    # o resumo é refeito com os temas finais
    d = documento()
    d["summary"] = "À noite, os seguidores escolhem o tema numa enquete."
    d["slots"][2]["options"] = [
        op(2, "s", "Irã lança mísseis contra Israel", "O Irã lançou mísseis."),
    ]
    f = Falsa(citacoes=[{"modo": "citacao", "citacao_id": "sowell-01", "comentario": "O STF decide sem pagar pelo estrago."}])
    d = rodar(d, f)
    assert "enquete" not in d["summary"], d["summary"]
    for sl in d["slots"]:
        for o in sl["options"]:
            assert o["title"] in d["summary"], (o["title"], d["summary"])

    # o prompt exige tom contundente e citação
    sistema = g._prompt_sistema(48000)
    assert "EM TODOS OS HORÁRIOS (10h, 14h e Noite)" in sistema
    assert "PELO MENOS UMA citação entre aspas" in sistema

    # o wrapper aplica a revisão final ao resultado da geração
    with tempfile.TemporaryDirectory() as td:
        arquivo = Path(td) / "2027-01-02.json"

        def inicial(dia=None, agora=None):
            g._gravar(documento(), arquivo)
            g._CONTEXTO_GERACAO.update(dia=DIA, gerado="x", insumos={"slots": PLAN}, permitidas=set(URLS))
            return arquivo

        with mock.patch.object(g, "_gerar_inicial", inicial), \
             mock.patch.object(REF.Revisao, "executar", autospec=True) as executar:
            assert g.gerar(dia=DIA) == arquivo
            assert executar.call_count == 1

    # formato técnico da imagem não é número inventado; número novo na legenda continua barrado
    for legenda, aceita in (("Basta de descaso com as universidades!", True), ("Basta! São 47 universidades abandonadas.", False)):
        d = documento()
        o = d["slots"][1]["options"][0]
        d["slots"][1]["options"] = [o]
        chave = "1.0"

        def imagem(mensagens, **kw):
            x = json.loads(mensagens[1]["content"])["options"][0]
            resp = {"id": x["id"], "angulo": "Basta de descaso."}
            for k in x["campos_para_reescrever"]:
                resp[k] = o[k]
            resp["caption"] = legenda
            resp["prompt"] = "Crie uma ilustração vertical 4:5 (1080x1350)."
            return {"options": [resp]}

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(g.modelos_ia, "completar", imagem):
                rev = REF.Revisao(g, DIA, "x", {"noticias": []}, set(URLS), Path(td) / "p.json")
                falhas = rev.reescrever_tom(d, [chave])
        assert (chave not in falhas) == aceita, falhas

    # erro factual no próprio fact pode ser corrigido somente quando a conferência apontou erro de fato
    for permitido in (False, True):
        d = documento()
        o = d["slots"][0]["options"][0]

        def corrige(mensagens, **kw):
            x = json.loads(mensagens[1]["content"])["options"][0]
            assert bool(x.get("pode_corrigir_title_e_fact")) == permitido
            resp = {"id": x["id"], "angulo": "Basta de poder sem limites.", "fact": "Fachin quer reunir ministros para discutir limites."}
            for k in x["campos_para_reescrever"]:
                resp[k] = o[k]
            resp["caption"] = "Basta de poder sem limites! Até quando o STF vai decidir sozinho?"
            return {"options": [resp]}

        with tempfile.TemporaryDirectory() as td:
            arquivo = Path(td) / "2027-01-02.json"
            with mock.patch.object(g.modelos_ia, "completar", corrige):
                rev = REF.Revisao(g, DIA, "x", {"noticias": []}, set(URLS), arquivo)
                rev.fatos_pendentes = {"0.0"} if permitido else set()
                falhas = rev.reescrever_tom(d, ["0.0"], {"0.0": "fact com detalhe sem fonte"})
        assert not falhas, falhas
        final = d["slots"][0]["options"][0]
        assert (final["fact"] != o["fact"]) == permitido, final
        assert final["sources"] == o["sources"]

    print("teste_revisao_pauta: ok")


if __name__ == "__main__":
    self_test()
