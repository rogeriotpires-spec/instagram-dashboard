"""Revisão editorial final da pauta: tom contundente, citação pertinente e duas opções às 14h."""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import unicodedata

import citacoes_pauta as CIT

LINHA = """LINHA EDITORIAL OBRIGATÓRIA E PRIORITÁRIA, EM TODOS OS HORÁRIOS (10h, 14h e Noite) E EM TODAS AS OPTIONS:
- Tom contundente, direto e sem concessões, na linha conservadora de oposição ao governo Lula, ao PT e aos ministros do STF indicados por eles ou alinhados a eles, especialmente Alexandre de Moraes, Flávio Dino, Gilmar Mendes, Dias Toffoli e Cristiano Zanin.
- É proibido texto morno, neutro, burocrático ou apenas informativo. A legenda, os ganchos, o roteiro, o texto da arte, os slides, a enquete e o ângulo precisam mostrar uma posição clara. Não basta escrever "contundente" no campo tone.
- Comece a opinião com uma afirmação firme. Aponte o custo para o cidadão, a contradição, o abuso de poder ou a responsabilidade, conforme o fato. Feche com uma pergunta que tome posição. Nada de "entendemos os dois lados", "resta saber", "é importante acompanhar", elogio ou crédito ao governo, ao PT ou a esses ministros.
- Priorize notícias políticas (Lula, PT, STF, impostos, gastos públicos, corrupção, segurança pública, liberdade de expressão) nos três horários, inclusive nos Stories da noite. Evite montar o dia com notícias de serviço, clima ou celebridades quando houver política disponível.
- Se o tema não for político, trate-o com firmeza pelos valores conservadores (liberdade individual, propriedade, segurança, família, responsabilidade do poder público), somente quando o próprio fato permitir. Não invente culpa do governo. Em mortes, doenças e tragédias, não deboce das vítimas; seja firme ao cobrar segurança e responsabilidade, se o fato sustentar isso.
- RIGOR FACTUAL: use somente os fatos das fontes coletadas. Não invente fato, número, data, fala, crime ou relação de causa. Nunca afirme crime sem condenação. A contundência está no ângulo e na linguagem. Title e fact continuam fiéis ao fato.
- Não use travessão.
"""

CRITERIO_CITACAO = """- O critério é o PRINCÍPIO que a citação expressa. A ligação é real quando esse princípio se aplica ao caso noticiado.
  A citação NÃO precisa falar do mesmo assunto, da mesma pessoa ou do mesmo país da notícia.
  Exemplo aprovado: Thomas Sowell diz que é perigoso deixar decisões nas mãos de quem não paga por estar errado,
  e a notícia trata de decisões de ministros do STF. Compare várias citações da lista e fique com a mais específica
  para o princípio central da notícia; evite frases genéricas quando outra citação descrever melhor o caso.
- Reprove somente ligação FORÇADA: quando o princípio não se aplica ao caso, quando é preciso inventar fatos ou fazer
  uma cadeia de suposições, ou quando a citação distorce o sentido. Exemplo reprovado: usar uma frase sobre o fracasso
  do socialismo numa notícia sobre ataque militar dos EUA e de Israel ao Irã, sem que a notícia trate de socialismo."""

REGRA_CITACAO = """
REGRA FINAL, QUE PREVALECE EM CASO DE CONFLITO: a pauta de cada dia precisa ter PELO MENOS UMA citação entre aspas.
Escolha o tema PRINCIPAL mais relevante (política, STF, Congresso, economia ou segurança pública) e leia a lista inteira.
Para esse tema principal, use obrigatoriamente angulo_conservador com modo "citacao" e o id da citação MAIS PERTINENTE
ao princípio central do caso. Compare vários temas principais antes de decidir, e ponha a citação no tema em que o
princípio se aplica com mais clareza. No comentário contundente, diga em uma frase como o princípio se aplica ao fato.
""" + CRITERIO_CITACAO + """
O ângulo conservador fica em 1 ou 2 assuntos. Cada horário, especialmente o das 14h, deve ter duas options completas.
"""

TOM_FORTE = """
EXIGÊNCIA DE TOM, EM TODAS AS OPTIONS DE TODOS OS HORÁRIOS:
A indignação precisa aparecer na legenda inteira, não só na primeira palavra. Depois de trazer o fato, condene o problema
ou defenda com veemência a posição conservadora. A pergunta final já deve tomar partido, por exemplo "Até quando o
brasileiro vai pagar por esse abuso?". Não termine com perguntas neutras como "Você apoia isso?" ou "Você condena isso?".
Escreva como colunista de opinião indignado, falando diretamente ao público conservador.
Exemplos de legendas reais publicadas no Instagram de Rogerio Pires (use apenas o estilo; não copie os fatos):
- Lula prometeu acabar com a fome. Não disse com a fome de quem. Olhando para essa turma, parece que a promessa foi cumprida. O problema é que esqueceram de convidar o povo para a mesa.
- Que coincidência maravilhosa! O auxílio-moradia dos nossos pobres e coitados senadores pode subir quase 90% justamente no dia da eleição para a presidência do Senado. O poder é deles. As regalias são deles. A negociação é entre eles. A conta, como sempre, é nossa.
- A liberdade seletiva é a forma mais descarada de hipocrisia ideológica. Para essa turma, a liberdade não é um princípio. É uma conveniência política. Quando a ditadura é de estimação, a opressão vira resistência e o silêncio diante da tirania vira militância.
- Seu chope de sexta vai ficar mais caro. E a culpa tem nome. 89% dos bares de SP já avisaram que vão subir os preços, e outros 25% pensam em fechar as portas. O PT chamou de conquista. Quem paga a conta é você.
- Gilmar Mendes acusou o golpe!! Galvãoooo!!! Antes de dar lição de moral no país, Gilmar Mendes devia se olhar no espelho.

ABERTURA OBRIGATÓRIA, DESDE A PRIMEIRA VERSÃO:
Toda legenda, arte, gancho, roteiro, capa, primeiro slide, enquete e comentário de citação começa com uma frase forte
e um juízo de valor claro. Exemplos de abertura: "É inaceitável que...", "Absurdo: ...", "O governo Lula..." seguido
de uma crítica contundente, "É uma vergonha...", "Basta de...". Varie as aberturas entre as opções.
Em iniciativa da direita, comece com apoio firme. O juízo é opinião; não invente fato, número, fala, culpa ou relação
de causa. Se a notícia não envolver o governo Lula, não o culpe.

MODELO OBRIGATÓRIO DA LEGENDA, em duas ou três frases curtas (até 40 palavras):
1) Primeira frase: uma condenação ou defesa enfática, já com o fato principal. Use julgamento explícito, como traição,
   escândalo, abuso, fracasso, vergonha, privilégio, descaso, basta, inaceitável, barbárie, ditadura, conforme o caso.
2) Se precisar, uma frase curta com outro juízo de valor.
3) Última frase: pergunta mobilizadora, muitas vezes começando com "Até quando", que já mostra a posição do público.
A primeira frase da arte, dos ganchos, do roteiro, da capa, dos slides e a pergunta da enquete também tomam posição.
Angulo: uma ou duas frases igualmente indignadas. Uma das respostas da enquete deve defender com firmeza a posição conservadora.

COMO SER CONTUNDENTE SEM INVENTAR FATOS:
- Julgue o fato e defenda princípios. A indignação pode atingir o crime, a barbárie, a concentração de poder, a burocracia
  ou um regime, sem atribuir culpa específica a quem a fonte não aponta.
- Quando falta informação, defenda um princípio com revolta, em vez de pedir educadamente esclarecimentos.
  Morte sem autoria conhecida: "Basta de sangue e de famílias destruídas! Uma morte suspeita é uma tragédia revoltante.
  Até quando a vida do cidadão vai valer tão pouco? Queremos uma investigação implacável e justiça para a família."
  Não chame de homicídio se a fonte não disser isso.
  Regra econômica ou bancária: "O dinheiro do poupador não é brincadeira de burocrata nem de banco! Quem trabalha e
  economiza tem que vir antes do sistema financeiro. Até quando as decisões sobre o suor do trabalhador vão ficar
  nas mãos de quem nunca sentiu o peso de juntá-lo?" Não afirme prejuízo que a fonte não confirma.
  Crime confirmado: condene o crime com toda a força e exija punição implacável.
  Ditadura estrangeira: condene o regime, sem equilibrar a crítica com elogios a ele.
- Se a tentativa anterior foi recusada por um fato, corrija SOMENTE a afirmação apontada e preserve a força do texto.
  Nunca resolva um problema factual transformando o texto em pedido educado.
- Opiniões duras sobre fatos conhecidos são permitidas. Não invente fato, número, fala ou culpa.
- Não escreva no texto publicado as cautelas da revisão; elas vão somente em risk_note.
- Não use linguagem de comunicado: "tem o dever", "merece uma explicação", "exige escrutínio", "é importante",
  "cabe ao Congresso", "deve explicar", "deve mostrar transparência".
"""

ERROS_EXTRA = (ValueError, TypeError, AttributeError, KeyError, IndexError)

# Frases que tratam especificamente de socialismo: exigem que o próprio assunto fale disso.
ESPECIFICAS_SOCIALISMO = {
    "olavo-01", "olavo-02", "olavo-03", "olavo-04", "campos-01", "campos-07",
    "scruton-05", "scruton-06", "sowell-02",
}
PALAVRAS_SOCIALISMO = (
    r"\bsocialis\w*|\bcomunis\w*|\bmarx\w*|\besquerd\w*|\bpt\b|\bpetis\w*|"
    r"\blula\b|\bestatiza\w*|\bdistribu\w* de renda"
)
POLITICA = (
    r"\blula\b|\bpt\b|\bpetis\w*|\bgoverno\b|\bstf\b|\bsupremo\b|\bfachin\b|\bmoraes\b|"
    r"\bdino\b|\bgilmar\b|\btoffoli\b|\bzanin\b|\bministro\w*|\bimposto\w*|\btribut\w*|"
    r"\bveto\b|\bveta\b|\bvetou\b|\bcongresso\b|\bsenado\b|\bcamara\b|\bcorrup\w*|"
    r"\borcamento\b|\bsocialis\w*|\bcomunis\w*|\bcensura\b|\bmec\b|\bprefeitura\b|"
    r"\beleic\w*|\bdeputad\w*|\bjudiciar\w*|\bjuiz\w*"
)
CAMPOS = {
    "r": ("caption", "hooks", "script", "screen_text"),
    "i": ("caption", "art_text", "prompt"),
    "c": ("caption", "slides", "art_text", "prompt"),
    "s": ("caption", "poll", "slides"),
}


def _n(s):
    return "".join(
        c for c in unicodedata.normalize("NFD", str(s or "").lower())
        if unicodedata.category(c) != "Mn"
    )


def _tema(o):
    return "%s. %s" % (o.get("title") or "", o.get("fact") or "")


def incompatibilidade(cid, o, idx):
    """Barra id desconhecido e citação cujo assunto específico não aparece no tema."""
    c = idx.get(cid)
    if not c:
        return "citação fora da lista verificada: %r" % (cid,)
    tema = _n(_tema(o))
    if cid in ESPECIFICAS_SOCIALISMO and not re.search(PALAVRAS_SOCIALISMO, tema):
        return "a citação %s trata de socialismo ou da esquerda, e o tema não trata disso" % cid
    if cid == "campos-04" and not re.search(r"\bpt\b|\bpetis\w*|\blula\b", tema):
        return "a citação campos-04 trata do PT, e o tema não trata do PT"
    return ""


EXTRA_FATOS = """
- Cada option trata de UM só assunto. Não junte duas notícias diferentes na mesma option. Todas as options do dia
  devem ter assuntos diferentes, inclusive A e B do mesmo horário.
- Nunca inverta o sentido da notícia. Se a fonte diz que Fachin quer discutir limites às decisões monocráticas,
  não escreva que ele quer ampliar essas decisões. A crítica pode ser cobrar que o limite seja aprovado e valha para todos.
- Não atribua culpa, negligência ou causa a ninguém sem apoio na fonte. Em doença, morte ou alerta do tempo,
  não afirme que o governo, o Estado ou a saúde pública causaram o caso se a fonte não disser isso.
  Prefira trocar notícias de celebridades, saúde pessoal, clima e serviço por notícias políticas, judiciais,
  econômicas ou de segurança pública ainda não usadas.
- Em notícia internacional, mantenha a leitura conservadora: critique regimes autoritários e o terrorismo,
  e não trate como problema a defesa da liberdade. Não invente ligação com Lula ou com o governo brasileiro.
"""
LINHA = LINHA.rstrip("\n") + "\n" + EXTRA_FATOS


def _formato_vazio(v):
    if isinstance(v, str):
        return ""
    if isinstance(v, list):
        return [_formato_vazio(x) for x in v]
    if isinstance(v, dict):
        return {k: _formato_vazio(x) for k, x in v.items()}
    return v


def _formato_arte(x):
    if not isinstance(x, str):
        return _formato_vazio(x)
    return "\n".join(l if ("Siga @" in l or l.strip() == "Imagem ilustrativa") else "" for l in x.split("\n"))


REGRA_DESDOBRAMENTO = """
RETOMADA DE TEMAS: um tema político forte dos últimos dias pode e deve voltar quando a notícia coletada trouxer fato novo,
em vez de recorrer a temas secundários (serviço, técnico, cotidiano, celebridade, clima). Prefira temas políticos fortes.
A retomada prioriza temas políticos, judiciais e de segurança pública; um detalhe novo em notícia de serviço não torna
essa notícia mais importante que um tema político.
Fato novo é uma decisão, declaração, reação, consequência, número ou detalhe relevante que não apareceu na pauta anterior.
Compare a notícia coletada com os fatos das pautas anteriores. A option deve começar o relato pelo fato novo e levar
"desdobramento": "o fato novo, em uma frase". Não vale apenas mudar o título, o ângulo ou a manchete, repetir o mesmo fato
ou inventar novidade. No mesmo dia, não repita assuntos. Temas excluídos pelo usuário continuam proibidos.
"""


class Revisao:
    def __init__(self, g, dia, gerado, insumos, permitidas, arquivo):
        self.g = g
        self.dia = dia
        self.gerado = gerado
        self.insumos = insumos
        self.permitidas = permitidas
        self.arquivo = arquivo
        self.lista = CIT.carregar_lista()
        self.idx = CIT.por_id(self.lista)

    def ia(self, sistema, dados, nome, max_tokens=5000, temperature=0.3):
        # A conferência final usa o modelo completo, mais fiel às fontes, e depois restaura o ambiente.
        anteriores = {k: os.environ.get(k) for k in ("OPENAI_MODEL", "GITHUB_MODELS_MODEL")}
        if getattr(self, "modelo_completo", False):
            forte = self.g.modelos_ia.MODELO_CONFERENCIA
            os.environ["OPENAI_MODEL"] = forte
            os.environ["GITHUB_MODELS_MODEL"] = "openai/" + forte
        try:
            return self._ia(sistema, dados, nome, max_tokens, temperature)
        finally:
            for k, v in anteriores.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def _ia(self, sistema, dados, nome, max_tokens=5000, temperature=0.3):
        r = self.g.modelos_ia.completar(
            [
                {"role": "system", "content": sistema + "\nResponda SOMENTE com um objeto JSON válido."},
                {"role": "user", "content": json.dumps(dados, ensure_ascii=False)},
            ],
            schema_nome=nome, max_tokens=max_tokens, temperature=temperature, timeout=180,
        )
        if not isinstance(r, dict):
            raise ValueError("a IA não devolveu um objeto JSON")
        return r

    def erros(self):
        return (self.g.modelos_ia.ModelError,) + ERROS_EXTRA

    def fonte(self, o):
        urls = {s.get("url") for s in o.get("sources") or [] if isinstance(s, dict)}
        out = []
        for n in self.insumos.get("noticias") or []:
            if any(isinstance(x, dict) and x.get("url") in urls for x in n.get("outlets") or []):
                out.append({"title": n.get("title"), "summary": n.get("summary")})
        return out

    def base(self, o):
        """Cópia da option sem o ângulo conservador já escrito."""
        o = copy.deepcopy(o)
        a = o.pop("angulo_conservador", None)
        if isinstance(a, dict):
            linha = self.g.sem_travessao(CIT.linha_do_angulo(a, self.lista))
            tl = o.get("timeline") or {}
            for k in ("angle", "motivo"):
                if isinstance(tl.get(k), str):
                    tl[k] = tl[k].replace(linha, "").strip()
        return o

    def colocar_angulo(self, o, angulo):
        novo = self.base(o)
        if angulo:
            novo["angulo_conservador"] = copy.deepcopy(angulo)
            CIT.aplicar_angulo(novo, self.lista)
            if novo["angulo_conservador"].get("modo") == "citacao":
                # a página mostra timeline.angle; garante que a citação apareça
                tl = novo["timeline"]
                linha = CIT.linha_do_angulo(novo["angulo_conservador"], self.lista)
                if not tl.get("rende"):
                    tl["angle"] = linha
        problemas = CIT.conferir_angulo(novo, self.lista) + CIT.citacoes_irregulares(novo, self.lista)
        if problemas:
            raise ValueError("; ".join(problemas))
        novo = self.g.sem_travessao(novo)
        return novo

    def citacao_visivel(self, o):
        a = o.get("angulo_conservador")
        if not isinstance(a, dict) or a.get("modo") != "citacao":
            return False
        c = self.idx.get(a.get("citacao_id"))
        if not c:
            return False
        texto = self.g.sem_travessao(c["texto"])
        tl = o.get("timeline") or {}
        visivel = str(tl.get("angle") or "")
        return (
            '"%s"' % texto in visivel
            and c["autor"] in visivel
            and self.g.sem_travessao(str(c.get("obra") or "")) in visivel
            and not CIT.conferir_angulo(o, self.lista)
            and not CIT.citacoes_irregulares(o, self.lista)
        )

    # ---------- duas opções às 14h ----------
    def repeticoes(self, doc):
        self.g._gravar(doc, self.arquivo)
        codigo, texto = self.g._rodar_repeticao(self.arquivo)
        linhas = []
        for l in (texto or "").splitlines():
            if "REPETIDO" in l:
                # retira a posição, que muda quando entra uma opção, mantendo o conteúdo
                linhas.append(re.sub(r"op[çc][ãa]o \S+ ", "", l.strip()))
        if codigo != 0 and not linhas:
            return None
        return linhas

    def parecidos(self, a, b):
        import repeticao
        wa = repeticao.norm(_tema(a))
        wb = repeticao.norm(_tema(b))
        if a.get("title") == b.get("title"):
            return True
        ua = {s.get("url") for s in a.get("sources") or [] if isinstance(s, dict)}
        ub = {s.get("url") for s in b.get("sources") or [] if isinstance(s, dict)}
        return bool(ua & ub) or repeticao.sim(wa, wb) >= 0.38

    def completar_14h(self, doc, tentativas=3):
        g = self.g
        for esp in self.insumos.get("slots") or []:
            if str(esp.get("time")) != "14h":
                continue
            slot = next((s for s in doc.get("slots") or [] if str(s.get("time")) == "14h"), None)
            if not slot or len(slot.get("options") or []) != 1:
                continue
            existente = slot["options"][0]
            antes = self.repeticoes(doc)
            motivos = [
                "O horário 14h ficou com apenas uma option válida. Refaça o horário para ter DUAS. "
                "Mantenha a option que já existe e crie outra, de tema diferente dela. "
                "Preencha todos os campos obrigatórios do tipo %s." % esp.get("type")
            ] + g._motivos_do_slot(doc.get("avisos") or [], esp)
            for n in range(1, tentativas + 1):
                print("14h com 1 opção; refazendo o horário, tentativa %d" % n, file=sys.stderr)
                evitar = g._evitar_do_doc(doc, self.insumos)
                pedido = g._prompt_slot(self.dia, self.gerado, self.insumos, esp, motivos, evitar).replace(
                    "Um horário da pauta ficou sem nenhuma opção válida e não pode sumir. ", ""
                )
                pedido = (
                    "O horário 14h tem somente UMA option válida. É obrigatório completar com uma SEGUNDA option "
                    "de tema diferente. A option existente será mantida: "
                    + json.dumps({"title": existente.get("title"), "fact": existente.get("fact")}, ensure_ascii=False)
                    + ". Envie duas options novas e completas, para haver uma reserva. "
                    + pedido
                )
                try:
                    bruto = g.modelos_ia.completar(
                        [
                            {"role": "system", "content": g._prompt_sistema(self.insumos.get("seguidores"))},
                            {"role": "user", "content": pedido},
                        ],
                        schema_nome="pauta_slot", max_tokens=6000, temperature=0.3, timeout=180,
                    )
                    novo = bruto.get("slot") if isinstance(bruto, dict) and isinstance(bruto.get("slot"), dict) else bruto
                    if isinstance(bruto, dict) and isinstance(bruto.get("slots"), list) and not (
                        isinstance(novo, dict) and novo.get("options")
                    ):
                        novo = next((x for x in bruto["slots"] if isinstance(x, dict)), bruto)
                    if not isinstance(novo, dict):
                        raise ValueError("a nova tentativa não devolveu um slot")
                    opcoes = novo.get("options") or []
                    if isinstance(opcoes, dict):
                        opcoes = list(opcoes.values())
                    candidatos = []
                    for op in opcoes:
                        try:
                            if esp["type"] == "i":
                                op = copy.deepcopy(g._desembrulhar_option(op))
                                if isinstance(op, dict):
                                    self._completar_imagem(op)
                            candidatos.append(g._normalizar_option(op, esp["type"], self.permitidas))
                        except ERROS_EXTRA as e:
                            motivos.append(str(e))
                    pares = [[existente, c] for c in candidatos]
                    if len(candidatos) >= 2:
                        pares.append(candidatos[:2])
                    for par in pares:
                        if self.parecidos(par[0], par[1]):
                            motivos.append("as duas opções das 14h tratam do mesmo tema; escolha outro assunto")
                            continue
                        teste = copy.deepcopy(doc)
                        alvo = next(s for s in teste["slots"] if str(s.get("time")) == "14h")
                        alvo["options"] = copy.deepcopy(par)
                        depois = self.repeticoes(teste)
                        if depois is None:
                            continue
                        extras = list(depois)
                        for antigo in antes or []:
                            if antigo in extras:
                                extras.remove(antigo)
                        if extras:
                            motivos.extend(extras[:4])
                            continue
                        slot["options"] = copy.deepcopy(par)
                        g._gravar(doc, self.arquivo)
                        print("14h completado com 2 opções na tentativa %d" % n, file=sys.stderr)
                        return doc
                except self.erros() as e:
                    motivos.append(str(e))
                    print("nova tentativa %d das 14h falhou: %s" % (n, e), file=sys.stderr)
                motivos = motivos[:2] + motivos[-8:] if len(motivos) > 10 else motivos
            print("aviso: 14h continua com 1 opção após novas tentativas", file=sys.stderr)
            doc.setdefault("avisos", []).append("slot 14h com apenas 1 opção mesmo após nova tentativa")
            g._gravar(doc, self.arquivo)
        return doc

    # ---------- tom ----------
    def itens(self, doc):
        out = {}
        for si, s in enumerate(doc.get("slots") or []):
            for oi, o in enumerate(s.get("options") or []):
                out["%d.%d" % (si, oi)] = (s, oi, o)
        return out

    def reescrever_tom(self, doc, chaves, avisos=None):
        g = self.g
        itens = self.itens(doc)
        enviadas = []
        for chave in chaves:
            s, _, o = itens[chave]
            b = self.base(o)
            campos = CAMPOS.get(s.get("type"), ("caption",))
            item = {
                "id": chave, "horario": s.get("time"), "tipo": s.get("type"),
                "title": b.get("title"), "fact": b.get("fact"), "fonte": self.fonte(b),
                "campos_para_reescrever": [k for k in campos if k in b],
            }
            reparo = (getattr(self, "reparos", {}) or {}).get(chave)
            for k in campos:
                if k in b:
                    # Só o formato: o texto anterior, muitas vezes morno, não deve influenciar a nova escrita.
                    item[k] = _formato_vazio(b[k])
            for k in ("duration", "style"):
                if k in b:
                    item[k] = b[k]
            if s.get("type") in ("i", "c"):
                # Preserva a assinatura e o selo da imagem.
                if "art_text" in b and isinstance(b["art_text"], list):
                    item["art_text"] = [_formato_arte(x) for x in b["art_text"]]
                prompt_antigo = b.get("prompt")
                if isinstance(prompt_antigo, str):
                    item["estilo_da_imagem"] = b.get("style") or ""
                    item["faces"] = b.get("faces") or ""
            if reparo is not None:
                rp = self.base(reparo)
                item["corrigir_sem_perder_a_forca"] = {k: rp[k] for k in campos + ("timeline",) if k in rp}
            if avisos and avisos.get(chave):
                item["problema_anterior"] = avisos[chave]
            if chave in getattr(self, "fatos_pendentes", set()):
                item["pode_corrigir_title_e_fact"] = True
            enviadas.append(item)
        sistema = LINHA + TOM_FORTE + """
Você é o colunista de opinião de Rogerio Pires. Escreva do ZERO TODAS as options recebidas, a partir de fact e fonte,
para deixá-las muito contundentes. Os campos enviados vazios só indicam o formato: preencha todos.
Se houver corrigir_sem_perder_a_forca, mantenha a indignação daquele texto e corrija apenas o fato apontado em problema_anterior.
Em imagem, mantenha os selos e assine a arte, e escreva o prompt descrevendo a imagem no estilo informado.
Mantenha o assunto, os fatos e o formato de cada uma. Não altere title, fact nem sources.
Exceção: se pode_corrigir_title_e_fact for true e o erro apontado em problema_anterior estiver no title ou no fact,
devolva também "title" e/ou "fact" corrigidos, estritamente conforme a fonte. Se o erro estiver só nos outros campos,
não devolva title nem fact. Mantenha o mesmo assunto.
Não cite autores e não escreva frases entre aspas atribuídas a ninguém.
Em imagem, art_text deve continuar com a linha "Siga @rogerrio (Instagram) @rogerrioX (X)", e o prompt deve
manter o estilo e usar o mesmo texto da arte. Carrossel: de 6 a 10 slides. Stories: poll com question e duas respostas em options.
Responda {"options": [{"id": "mesmo id", ...cada campo listado em campos_para_reescrever,
"angulo": "ângulo contundente em uma ou duas frases"}]}.
Mantenha o tipo de cada campo (texto continua texto, lista continua lista)."""
        # A reescrita de tom fica com o modelo forte durante a revisão final.
        anterior = getattr(self, "modelo_completo", False)
        if getattr(self, "tom_economico", False):
            self.modelo_completo = False
        try:
            r = self.ia(sistema, {"options": enviadas}, "pauta_tom", max_tokens=10000)
        finally:
            self.modelo_completo = anterior
        respostas = r.get("options") or []
        falhas = {}
        feitos = set()
        for resp in respostas if isinstance(respostas, list) else []:
            if not isinstance(resp, dict):
                continue
            chave = str(resp.get("id"))
            if chave not in chaves or chave in feitos:
                continue
            s, oi, original = itens[chave]
            tipo = s.get("type")
            try:
                novo = self.base(original)
                for k in CAMPOS.get(tipo, ("caption",)):
                    if k in original and original[k]:
                        if k not in resp or not resp[k]:
                            raise ValueError("a reescrita não trouxe o campo %s" % k)
                        if not isinstance(resp[k], type(original[k])):
                            raise ValueError("campo %s mudou de formato" % k)
                        novo[k] = resp[k]
                ang = resp.get("angulo")
                if not isinstance(ang, str) or not ang.strip():
                    raise ValueError("revisão sem ângulo")
                tl = novo.get("timeline") or {"rende": False}
                if tl.get("rende"):
                    novo["timeline"] = {"rende": True, "angle": ang.strip()}
                else:
                    novo["timeline"] = {"rende": False, "motivo": ang.strip()}
                novo["tone"] = "contundente"
                permitidas = {x.get("url") for x in original.get("sources") or [] if isinstance(x, dict)}
                normal = g._normalizar_option(novo, tipo, permitidas)
                normal["title"] = original["title"]
                normal["fact"] = original["fact"]
                if chave in getattr(self, "fatos_pendentes", set()):
                    for campo, limite in (("title", 140), ("fact", 800)):
                        valor = resp.get(campo)
                        if isinstance(valor, str) and valor.strip():
                            valor = g.sem_travessao(valor.strip())
                            if len(valor) > limite:
                                raise ValueError("correção de %s longa demais" % campo)
                            normal[campo] = valor
                normal["sources"] = copy.deepcopy(original["sources"])
                contexto = json.dumps([original, self.fonte(original)], ensure_ascii=False)
                nums_antes = set(re.findall(r"\d+(?:[.,]\d+)*", contexto))
                conferencia_numeros = copy.deepcopy(normal)
                # Proporção e resolução da imagem são dados técnicos, não números da notícia.
                if tipo in ("i", "c") and isinstance(conferencia_numeros.get("prompt"), str):
                    conferencia_numeros["prompt"] = re.sub(
                        r"(?<![\d.,])(?:4:5|9:16|1:1|16:9|3:4)(?!\d)|(?<!\d)1080\s*[x×]\s*(?:1080|1350|1920)(?!\d)",
                        "", conferencia_numeros["prompt"], flags=re.I)
                nums_depois = set(re.findall(r"\d+(?:[.,]\d+)*", json.dumps(conferencia_numeros, ensure_ascii=False)))
                if nums_depois - nums_antes:
                    raise ValueError(
                        "a reescrita trouxe números que não estavam no material: %s"
                        % ", ".join(sorted(nums_depois - nums_antes))
                    )
                if isinstance(original.get("angulo_conservador"), dict):
                    normal = self.colocar_angulo(normal, original["angulo_conservador"])
                if normal["title"] != original["title"] or normal["fact"] != original["fact"]:
                    antes = self.repeticoes(doc) or []
                    s["options"][oi] = normal
                    depois = self.repeticoes(doc)
                    extras = list(depois or [])
                    for linha in antes:
                        if linha in extras:
                            extras.remove(linha)
                    # Mudar o texto pode fazer uma repetição já existente aparecer com outro título.
                    # Com os dias anteriores, o verificador publicado ainda aponta qualquer repetição restante.
                    if depois is None:
                        s["options"][oi] = original
                        raise ValueError("não foi possível conferir repetição após corrigir o fato")
                    if any("no mesmo dia" in l or "excluído" in l for l in extras):
                        s["options"][oi] = original
                        raise ValueError("a correção do fato cria repetição: " + "; ".join(extras[:2]))
                s["options"][oi] = normal
                feitos.add(chave)
            except self.erros() as e:
                falhas[chave] = str(e)
                print("reescrita de tom recusada em %s: %s" % (original.get("title"), e), file=sys.stderr)
        return falhas

    def auditar(self, doc):
        """Conferência separada: tom de cada option, fidelidade aos fatos e pertinência das citações."""
        enviadas = []
        for chave, (s, _, o) in self.itens(doc).items():
            b = self.base(o)
            item = {"id": chave, "horario": s.get("time"), "fonte": self.fonte(o)}
            for k in ("title", "fact") + CAMPOS.get(s.get("type"), ("caption",)) + ("timeline",):
                if k in b:
                    item[k] = b[k]
            a = o.get("angulo_conservador")
            if isinstance(a, dict) and a.get("modo") == "citacao":
                c = self.idx.get(a.get("citacao_id"))
                item["citacao"] = {
                    "citacao_id": a.get("citacao_id"),
                    "texto": c.get("texto") if c else None,
                    "autor": c.get("autor") if c else None,
                    "comentario": a.get("comentario"),
                }
            enviadas.append(item)
        sistema = LINHA + """
Você é o revisor independente e rigoroso da pauta. Avalie cada option.
- tom_ok: true somente se a legenda E o conteúdo principal (roteiro, arte, slides ou enquete) forem claramente
  contundentes e conservadores. Texto informativo, neutro, equilibrado entre os dois lados ou que dá crédito
  ao governo, ao PT ou aos ministros alinhados é tom_ok false. Ignore o rótulo "tone".
- tom_ok é false se a primeira frase da legenda não trouxer um juízo de valor claro e forte, como "É inaceitável",
  "Absurdo" ou "O governo Lula trai...". A abertura pode usar outras palavras igualmente fortes.
- O padrão mínimo de tom é o desta legenda publicada: "Lula trai a educação e veta proteção orçamentária para
  universidades. O brasileiro vai continuar aceitando esse ataque ao futuro do país?" Se a legenda não começar com
  uma condenação ou defesa enfática, ou se a pergunta final for neutra, tom_ok é false. Ponto de exclamação sozinho
  não basta. Isso vale para os três horários.
- fatos_ok: opiniões e julgamentos de valor duros (como chamar uma decisão de traição, abuso, escândalo ou fracasso)
  são permitidos e não tornam os fatos incorretos. Marque fatos_ok false somente quando houver uma afirmação factual
  sem apoio ou uma acusação concreta de crime ou culpa sem apoio. Compare com a FONTE coletada (campo fonte). false se title, fact ou qualquer outro texto contradisser a fonte,
  inverter o sentido da notícia, acrescentar fato, número, fala ou relação de causa que não esteja na fonte,
  atribuir culpa ou negligência sem apoio na fonte, misturar assuntos diferentes ou afirmar crime sem condenação.
  Opinião forte sobre o fato é permitida. Se não houver fonte coletada, compare com fact.
- tom_ok também é false quando a legenda, a arte, os slides ou a enquete apenas pedem transparência, esclarecimento ou
  explicações de forma educada, ou apenas relatam o fato. Exija indignação ou juízo de valor explícito e firme.
  Exemplo morno: "O governo do Rio deve abrir as contas antes de abrir mão de receita pública." Separe tom de fatos:
  se o texto for forte mas trouxer um fato sem fonte, marque fatos_ok false e tom_ok true, e explique no motivo.
- citacao_ok: somente quando houver citacao. Se não houver citacao, use false. Se houver, aplique:
""" + CRITERIO_CITACAO + """
- Datas: o mês e o ano podem ser deduzidos da data da pauta e da data da edição quando a fonte informa apenas o dia
  ou o dia da semana. Se a dedução estiver correta no calendário, não a trate como fato inventado.
- tom_ok também é false quando a pergunta final é neutra ou apenas consulta o público, como "Você apoia...?" ou
  "Você condena...?". A pergunta deve trazer uma cobrança firme.
- principais: escolha os 1 ou 2 ids dos assuntos mais relevantes do dia, dando preferência aos temas políticos.
Responda {"options": [{"id": "...", "tom_ok": true, "fatos_ok": true, "citacao_ok": false, "motivo": "explicação curta"}],
"principais": ["id", "id"]}."""
        r = self.ia(sistema, {"data_da_pauta": str(self.dia), "edicao_noticias": self.insumos.get("edicao_quando") or self.insumos.get("edicao_nome"), "options": enviadas}, "pauta_conferencia", max_tokens=3000, temperature=0.0)
        res = {}
        for x in r.get("options") or []:
            if isinstance(x, dict):
                res[str(x.get("id"))] = x
        principais = [str(x) for x in (r.get("principais") or []) if str(x) in self.itens(doc)]
        return res, principais[:2]

    def reforcar_tom(self, doc, tentativas=3):
        falhas = {}
        pendentes = list(self.itens(doc))
        self.fatos_pendentes = set()
        if getattr(self, "preservar_primeira_versao", False):
            try:
                res, principais = self.auditar(doc)
                if principais:
                    self.principais = principais
                pendentes = []
                for chave in self.itens(doc):
                    x = res.get(chave) or {}
                    if x.get("fatos_ok") is False:
                        self.fatos_pendentes.add(chave)
                    if x.get("tom_ok") is not True or x.get("fatos_ok") is not True:
                        pendentes.append(chave)
                        falhas[chave] = str(x.get("motivo") or "texto ainda morno ou sem conferência; deixe mais contundente sem inventar fatos")
                print("primeira versão: %d de %d options precisam de reescrita de tom" % (len(pendentes), len(self.itens(doc))), file=sys.stderr)
            except self.erros() as e:
                print("conferência da primeira versão falhou: %s" % e, file=sys.stderr)
                pendentes = list(self.itens(doc))
        for n in range(1, tentativas + 1):
            if not pendentes:
                break
            # todas juntas numa só chamada, para não repetir o prompt e gastar menos
            grupos = {}
            itens = self.itens(doc)
            if pendentes:
                grupos["todas"] = list(pendentes)
            anteriores = {k: copy.deepcopy(itens[k][2]) for k in pendentes}
            self.tom_economico = False  # Sol reescreve o tom; o Luna ficou morno no ensaio
            for _, grupo in grupos.items():
                try:
                    falhas.update(self.reescrever_tom(doc, grupo, falhas))
                except self.erros() as e:
                    print("revisão de tom falhou na tentativa %d: %s" % (n, e), file=sys.stderr)
            try:
                res, principais = self.auditar(doc)
                if principais:
                    self.principais = principais
            except self.erros() as e:
                print("conferência de tom falhou na tentativa %d: %s" % (n, e), file=sys.stderr)
                # sem conferência, não publica a reescrita
                for chave, anterior in anteriores.items():
                    s, oi, _ = self.itens(doc)[chave]
                    s["options"][oi] = anterior
                continue
            novos = []
            for chave in list(self.itens(doc)):
                x = res.get(chave) or {}
                if not hasattr(self, "reparos"):
                    self.reparos = {}
                if x.get("fatos_ok") is False:
                    self.fatos_pendentes.add(chave)
                elif x.get("fatos_ok") is True:
                    self.fatos_pendentes.discard(chave)
                if x.get("fatos_ok") is False:
                    s, oi, _ = self.itens(doc)[chave]
                    if chave in anteriores:
                        if x.get("tom_ok") is True:
                            self.reparos[chave] = copy.deepcopy(s["options"][oi])
                        else:
                            self.reparos.pop(chave, None)
                        s["options"][oi] = anteriores[chave]
                        print("reescrita desfeita por fato sem fonte em %s: %s" % (
                            s["options"][oi].get("title"), x.get("motivo") or ""), file=sys.stderr)
                elif chave in anteriores:
                    self.reparos.pop(chave, None)
                if x.get("tom_ok") is not True or x.get("fatos_ok") is not True:
                    novos.append(chave)
                    falhas[chave] = str(x.get("motivo") or "texto ainda morno ou sem conferência; deixe mais contundente sem inventar fatos")
                else:
                    falhas.pop(chave, None)
            pendentes = novos
        self.tom_economico = False
        for chave in pendentes:
            _, _, o = self.itens(doc)[chave]
            print("aviso: tom ainda não confirmado em '%s': %s" % (o.get("title"), falhas.get(chave) or ""), file=sys.stderr)
            doc.setdefault("avisos", []).append("tom contundente não confirmado: %s" % o.get("title"))
        return doc

    # ---------- citações ----------
    def ordem_principais(self, doc, principais=None):
        itens = self.itens(doc)
        principais = principais or getattr(self, "principais", []) or []

        def nota(chave):
            s, oi, o = itens[chave]
            p = 0
            if chave in principais:
                p += 100 - 10 * principais.index(chave)
            if re.search(POLITICA, _n(_tema(o))):
                p += 20
            if o.get("angulo_conservador"):
                p += 8
            if (o.get("timeline") or {}).get("rende"):
                p += 4
            if str(s.get("time")) == "14h":
                p += 2
            if oi == 0:
                p += 1
            return -p

        return sorted(itens, key=nota)

    def conferir_citacao(self, o):
        """Segunda opinião, só sobre a ligação entre a citação e o tema."""
        a = o.get("angulo_conservador") or {}
        cid = str(a.get("citacao_id") or "")
        problema = incompatibilidade(cid, o, self.idx)
        if problema:
            return False, problema
        if not self.citacao_visivel(o):
            return False, "a citação não aparece com o texto exato, autor e obra"
        c = self.idx[cid]
        sistema = """Você confere se uma citação tem ligação real com uma notícia.""" + "\n" + CRITERIO_CITACAO + """
Aprove (pertinente true) quando o princípio da citação se aplicar ao caso noticiado. Não exija que a citação fale do mesmo assunto.
Só reprove quando a ligação for forçada, conforme o critério acima.
Reprove (fatos_ok false) se o comentário inventar fato ou distorcer o sentido da citação. Opinião forte é permitida.
O comentário deve ser contundente e conservador.
Responda {"pertinente": true ou false, "fatos_ok": true ou false, "motivo": "explicação curta"}."""
        r = self.ia(
            sistema,
            {
                "noticia": {"title": o.get("title"), "fact": o.get("fact"), "fonte": self.fonte(o)},
                "citacao": {"id": cid, "autor": c["autor"], "texto": c["texto"], "obra": c.get("obra")},
                "comentario": a.get("comentario"),
            },
            "pauta_conferir_citacao", max_tokens=800, temperature=0.0,
        )
        ok = r.get("pertinente") is True and r.get("fatos_ok") is True
        return ok, str(r.get("motivo") or ("ligação aprovada" if ok else "ligação fraca entre citação e tema"))

    def tirar_angulo(self, o):
        b = self.base(o)
        tl = b.get("timeline") or {}
        if tl.get("rende") and not tl.get("angle"):
            if tl.get("motivo"):
                tl["angle"] = tl["motivo"]
            else:
                b["timeline"] = {"rende": False, "motivo": "Não sustenta artigo agora."}
        elif not tl.get("rende"):
            # coloca_angulo grava a citação também em angle para o site mostrar
            tl.pop("angle", None)
            if not tl.get("motivo"):
                tl["motivo"] = "Não sustenta artigo agora."
        return b

    def pedir_citacao(self, o, slot, motivos, recusadas):
        permitidas = [c for c in self.lista if not incompatibilidade(c["id"], o, self.idx) and c["id"] not in recusadas]
        sistema = LINHA + """
Refaça o ÂNGULO deste tema principal para incluir OBRIGATORIAMENTE uma citação entre aspas da lista verificada.
Leia a lista inteira e escolha a citação MAIS PERTINENTE ao tema PRINCIPAL desta notícia. Prefira a citação cujo princípio aparece de forma evidente no fato, e não uma frase genérica quando houver outra mais específica.""" + "\n" + CRITERIO_CITACAO + """
A citação não precisa citar o mesmo assunto. Não devolva a lista sem escolha só porque nenhuma frase cita o mesmo assunto.
Use somente o id. Não escreva o texto da citação: o sistema copia o texto exato, o autor e a obra da lista.
O comentário deve ter uma ou duas frases contundentes, dizendo explicitamente qual é o princípio da citação e como ele se aplica ao fato,
sem aspas e sem inventar fatos. Comece com um juízo de valor claro e forte, como "É inaceitável", "Absurdo" ou "Basta de".
Responda {"modo": "citacao", "citacao_id": "id", "comentario": "..."}.
Somente se TODAS as citações da lista forem ligações forçadas neste tema, responda {"modo": "nenhuma", "motivo": "..."}."""
        return self.ia(
            sistema,
            {
                "horario": slot.get("time"),
                "tema": {"title": o.get("title"), "fact": o.get("fact"), "fonte": self.fonte(o)},
                "problemas_anteriores": motivos[-6:],
                "lista_verificada": CIT.lista_para_prompt(permitidas),
            },
            "pauta_citacao", max_tokens=1200, temperature=0.2,
        )

    def garantir_citacao(self, doc):
        # 1) mantém somente as citações que já vieram e têm ligação real, no máximo uma ou duas
        boas = []
        motivos_por_item = {}
        recusadas = {}
        ordem = self.ordem_principais(doc)
        for chave in ordem:
            s, oi, o = self.itens(doc)[chave]
            a = o.get("angulo_conservador")
            if not isinstance(a, dict) or a.get("modo") != "citacao":
                continue
            cid = str(a.get("citacao_id") or "")
            ok = False
            motivo = ""
            try:
                candidato = self.colocar_angulo(o, a)
                if len(boas) < 2:
                    ok, motivo = self.conferir_citacao(candidato)
                else:
                    motivo = "já há citações em dois temas principais"
            except self.erros() as e:
                motivo = str(e)
            if ok:
                s["options"][oi] = candidato
                boas.append(chave)
            else:
                print("citação %s retirada de '%s': %s" % (cid, o.get("title"), motivo), file=sys.stderr)
                s["options"][oi] = self.tirar_angulo(o)
                motivos_por_item.setdefault(chave, []).append("A citação %s foi recusada: %s" % (cid, motivo))
                recusadas.setdefault(chave, set()).add(cid)
        principais = self.temas_principais(doc)
        fora_dos_principais = []
        if boas and not any(k in principais for k in boas):
            # a citação do dia precisa estar num tema principal
            fora_dos_principais = list(boas)
            for k in fora_dos_principais:
                s0, oi0, o0 = self.itens(doc)[k]
                print("citação retirada de tema secundário '%s'" % o0.get("title"), file=sys.stderr)
                s0["options"][oi0] = self.tirar_angulo(o0)
            boas = []
        if boas:
            # uma citação já basta; as demais referências inspiradas continuam
            return self._limitar_inspiracoes(doc, boas)

        # 2) refaz o tema principal pedindo explicitamente a citação mais pertinente
        # O primeiro tema principal tem duas tentativas; se não houver citação adequada, passa ao segundo.
        for pos, chave in enumerate(ordem):
            s, oi, o = self.itens(doc)[chave]
            if pos >= 2:
                break
            tentativas = 2 if pos < 2 else 1
            motivos = list(motivos_por_item.get(chave) or [])
            rec = recusadas.setdefault(chave, set())
            for n in range(1, tentativas + 1):
                cid = ""
                try:
                    print("refazendo '%s' para incluir citação verificada, tentativa %d" % (o.get("title"), n), file=sys.stderr)
                    r = self.pedir_citacao(s["options"][oi], s, motivos, rec)
                    a = r.get("angulo_conservador") if isinstance(r.get("angulo_conservador"), dict) else r
                    if str(a.get("modo") or "").strip().lower() != "citacao":
                        raise ValueError(
                            "faltou a citação: é obrigatório enviar modo citacao e o id da citação mais pertinente da lista"
                        )
                    cid = str(a.get("citacao_id") or "").strip()
                    problema = incompatibilidade(cid, o, self.idx)
                    if problema:
                        raise ValueError(problema)
                    if cid in rec:
                        raise ValueError("a citação %s já foi recusada para este tema; escolha outra" % cid)
                    autor = str(a.get("autor") or "").strip()
                    if autor and CIT.normalizar(autor) != CIT.normalizar(self.idx[cid]["autor"]):
                        raise ValueError("autor não confere com o id %s" % cid)
                    texto_ia = str(a.get("texto") or "").strip()
                    if texto_ia and CIT.normalizar(texto_ia) != CIT.normalizar(self.idx[cid]["texto"]):
                        raise ValueError("texto da citação diferente do texto exato da lista")
                    comentario = self.g.sem_travessao(str(a.get("comentario") or "")).strip()
                    if not comentario:
                        raise ValueError("faltou o comentário ligando a citação ao tema")
                    candidato = self.colocar_angulo(
                        s["options"][oi],
                        {"modo": "citacao", "citacao_id": cid, "comentario": comentario},
                    )
                    ok, motivo = self.conferir_citacao(candidato)
                    if not ok:
                        raise ValueError("a citação %s não foi aceita: %s" % (cid, motivo))
                    s["options"][oi] = candidato
                    print("citação %s incluída em '%s'" % (cid, o.get("title")), file=sys.stderr)
                    return self._limitar_inspiracoes(doc, [chave])
                except self.erros() as e:
                    motivos.append(str(e))
                    if cid and cid in self.idx:
                        rec.add(cid)
                    print("citação não incluída em '%s', tentativa %d: %s" % (o.get("title"), n, e), file=sys.stderr)
                    if n == tentativas:
                        break
        # 3) última tentativa: o modelo forte, com raciocínio médio, compara todos os temas principais de uma vez
        if self.citacao_conjunta(doc, ordem, recusadas, motivos_por_item):
            return doc
        print("aviso: nenhuma citação pertinente foi aprovada", file=sys.stderr)
        doc.setdefault("avisos", []).append("nenhuma citação pertinente foi aprovada após novas tentativas")
        return doc

    def temas_principais(self, doc):
        itens = self.itens(doc)
        p = [k for k in (getattr(self, "principais", []) or []) if k in itens]
        return p or self.ordem_principais(doc)[:2]

    def _selecionar_melhor_citacao(self, doc):
        # Se nenhuma escolha conjunta for aprovada, o fluxo normal ainda pode aproveitar as citações anteriores.
        anterior_ok = copy.deepcopy(doc)
        for s0 in doc.get("slots") or []:
            for oi, o in enumerate(s0.get("options") or []):
                a = o.get("angulo_conservador")
                if isinstance(a, dict) and a.get("modo") == "citacao":
                    s0["options"][oi] = self.tirar_angulo(o)
        if self.citacao_conjunta(doc, self.ordem_principais(doc), {}, {}):
            return True
        doc.clear()
        doc.update(anterior_ok)
        return False

    def citacao_conjunta(self, doc, ordem, recusadas, motivos_por_item):
        """Seleção final: compara os temas principais e escolhe o melhor par entre tema e citação."""
        itens = self.itens(doc)
        principais = self.temas_principais(doc)
        temas = []
        for k in ordem:
            s, _, o = itens[k]
            if k in principais or re.search(POLITICA, _n(_tema(o))):
                temas.append({
                    "id": k, "horario": s.get("time"), "principal": k in principais,
                    "title": o.get("title"), "fact": o.get("fact"), "fonte": self.fonte(o),
                    "citacoes_recusadas": sorted(recusadas.get(k) or []),
                    "problemas_anteriores": list(motivos_por_item.get(k) or [])[-4:],
                })
        if not temas:
            return False
        sistema = LINHA + """
Escolha UMA citação entre aspas da lista verificada para um dos temas PRINCIPAIS do dia.
Compare todos os temas enviados com a lista inteira. Dê preferência aos temas com principal true.
Escolha o par em que o princípio da citação se aplica com mais clareza ao tema.""" + chr(10) + CRITERIO_CITACAO + """
Não repita uma citação listada em citacoes_recusadas do mesmo tema.
Envie até 3 pares, do melhor para o pior, para que outro possa entrar se o primeiro for recusado. Prefira citações cujo princípio aparece de forma evidente no fato, e não frases genéricas quando houver outras mais específicas.
O comentário deve ter uma ou duas frases contundentes, mostrando como o princípio se aplica ao fato,
sem aspas e sem inventar fatos. Comece com um juízo de valor claro e forte, como "É inaceitável", "Absurdo" ou "Basta de".
Responda {"pares": [{"id": "id do tema", "citacao_id": "id da citação", "comentario": "..."}]}."""
        anterior_modelo = getattr(self, "modelo_completo", False)
        anterior_esforco = os.environ.get("OPENAI_REASONING_FORTE")
        try:
            self.modelo_completo = True
            os.environ["OPENAI_REASONING_FORTE"] = "medium"
            print("seleção conjunta de citação com raciocínio médio", file=sys.stderr)
            r = self.ia(sistema, {"temas": temas, "lista_verificada": CIT.lista_para_prompt(self.lista)},
                        "pauta_citacao_conjunta", max_tokens=1500, temperature=0.2)
        except self.erros() as e:
            print("seleção conjunta de citação falhou: %s" % e, file=sys.stderr)
            return False
        finally:
            self.modelo_completo = anterior_modelo
            if anterior_esforco is None:
                os.environ.pop("OPENAI_REASONING_FORTE", None)
            else:
                os.environ["OPENAI_REASONING_FORTE"] = anterior_esforco
        permitidos = {t["id"] for t in temas}
        pares = r.get("pares") or []
        for par in pares[:3] if isinstance(pares, list) else []:
            try:
                if not isinstance(par, dict):
                    raise ValueError("par de citação inválido")
                chave = str(par.get("id") or "")
                if chave not in permitidos:
                    raise ValueError("tema inválido: %s" % chave)
                s, oi, o = itens[chave]
                cid = str(par.get("citacao_id") or "").strip()
                problema = incompatibilidade(cid, o, self.idx)
                if problema:
                    raise ValueError(problema)
                if cid in recusadas.get(chave, set()):
                    raise ValueError("a citação %s já foi recusada para este tema" % cid)
                comentario = self.g.sem_travessao(str(par.get("comentario") or "")).strip()
                if not comentario:
                    raise ValueError("faltou o comentário ligando a citação ao tema")
                candidato = self.colocar_angulo(o, {"modo": "citacao", "citacao_id": cid, "comentario": comentario})
                ok, motivo = self.conferir_citacao(candidato)
                if not ok:
                    raise ValueError("a citação %s não foi aceita: %s" % (cid, motivo))
                s["options"][oi] = candidato
                print("citação %s incluída em '%s' (seleção conjunta)" % (cid, o.get("title")), file=sys.stderr)
                self._limitar_inspiracoes(doc, [chave])
                return True
            except self.erros() as e:
                print("citação da seleção conjunta não incluída: %s" % e, file=sys.stderr)
        return False

    def _limitar_inspiracoes(self, doc, com_citacao):
        # ângulo conservador em no máximo 2 assuntos
        restantes = 2 - len(com_citacao)
        for chave in self.ordem_principais(doc):
            s, oi, o = self.itens(doc)[chave]
            a = o.get("angulo_conservador")
            if chave in com_citacao or not isinstance(a, dict):
                continue
            if restantes > 0:
                restantes -= 1
            else:
                s["options"][oi] = self.tirar_angulo(o)
        return doc

    # ---------- correção de fatos e escolha dos temas ----------
    def corrigir_temas(self, doc, tentativas=2):
        """Compara a pauta com as notícias coletadas e troca ou corrige opções com erro, repetição ou tema secundário."""
        noticias = self.insumos.get("noticias") or []
        if not noticias:
            return doc
        g = self.g
        estilo = g._texto(g.ROOT / "prompts" / "estilo-imagem.md")
        for n in range(1, tentativas + 1):
            itens = self.itens(doc)
            obrigatorias = {}
            chaves = list(itens)
            for i, a in enumerate(chaves):
                for b in chaves[i + 1:]:
                    if self.parecidos(itens[a][2], itens[b][2]):
                        obrigatorias[b] = "repete o assunto de outra option do dia; troque por outro assunto"
            atuais = []
            for chave, (s, _, o) in itens.items():
                item = {"id": chave, "horario": s.get("time"), "tipo": s.get("type"), "fonte_coletada": self.fonte(o)}
                for k in ("title", "fact", "sources", "desdobramento") + CAMPOS.get(s.get("type"), ("caption",)) + ("timeline",):
                    if k in o:
                        item[k] = o[k]
                if chave in obrigatorias:
                    item["troca_obrigatoria"] = obrigatorias[chave]
                atuais.append(item)
            usados = []
            for rp in (self.insumos.get("pautas_recentes") or [])[-3:]:
                if isinstance(rp, dict):
                    for x in rp.get("opcoes") or []:
                        if isinstance(x, dict) and x.get("title"):
                            usados.append({"data": rp.get("date"), "title": str(x.get("title")), "fact": str(x.get("fact") or "")})
            repetidas = self.repeticoes(doc) or []
            sistema = LINHA + TOM_FORTE + REGRA_DESDOBRAMENTO + """
Você é o revisor de fatos da pauta. Compare cada option APENAS com as notícias coletadas.
Devolva uma option completa nova para substituir cada option que:
1) contradiga a fonte, inverta o sentido, acrescente fato ou atribua culpa ou causa sem apoio na fonte;
2) misture dois assuntos;
3) repita outro assunto do mesmo dia, inclusive no mesmo horário. Com os dias anteriores, só é repetição se não houver
   fato novo. Se o tema político anterior tiver fato novo na fonte, preserve ou corrija a option, centralizando-a no fato
   novo e preenchendo "desdobramento", em vez de trocá-la por tema secundário;
4) trate de celebridade, doença, clima ou serviço, quando houver notícia política, do STF, econômica ou de segurança
   pública ainda não usada. Troque essas por notícias políticas.
Troque também notícias técnicas ou burocráticas (como mudança contábil) e casos sem conflito claro quando houver outra
notícia política, judicial, econômica ou de segurança pública ainda não usada, ou com fato novo, que permita uma crítica conservadora firme.
Troque também pela notícia política forte com fato novo qualquer tema secundário, se existir essa notícia.
Se o assunto for bom, corrija mantendo o mesmo assunto. Caso contrário, use outra notícia coletada ainda não usada.
Preserve as options que estão corretas. Planeje todas as trocas juntas para não criar repetição.
Toda option corrigida ou nova deve começar com uma afirmação firme e ter tom claramente contundente em todos os campos.
Não coloque no texto publicado as cautelas da revisão; elas vão em risk_note.
Responda {"trocas": [{"id": "id da option", "motivo": "...", "option": {option completa}}]}.
A option completa tem: title, tone ("contundente"), fact, sources [{"name": "...", "url": "..."}] (somente urls coletadas),
caption, "desdobramento" (somente quando retomar tema anterior), risk ("baixo", "médio" ou "alto"), risk_note, timeline {"rende": true, "angle": "..."}.
Conforme o tipo do horário: r = duration, hooks (2), script, screen_text (2 a 4); i = style, art_text (lista),
faces (texto), prompt; c = slides (6 a 10); s = poll {"question": "...", "options": ["...", "..."]}.
Todos os campos do tipo são obrigatórios. Não escreva citações de autores conservadores.
""" + "\nESTILO DAS IMAGENS:\n" + estilo
            try:
                r = self.ia(sistema, {
                    "pauta": atuais,
                    "noticias_coletadas": noticias,
                    "temas_dos_dias_anteriores": usados,
                    "repeticoes_apontadas": repetidas,
                    "excluidos": self.insumos.get("excluidos") or [],
                }, "pauta_corrigir_temas", max_tokens=8000, temperature=0.2)
            except self.erros() as e:
                print("correção de temas falhou na tentativa %d: %s" % (n, e), file=sys.stderr)
                continue
            falhou = False
            atendidas = set()
            trocas = r.get("trocas") or []
            for t in trocas if isinstance(trocas, list) else []:
                if not isinstance(t, dict):
                    continue
                chave = str(t.get("id"))
                if chave not in self.itens(doc):
                    continue
                s, oi, original = self.itens(doc)[chave]
                try:
                    bruta = t.get("option")
                    if not isinstance(bruta, dict):
                        raise ValueError("troca sem option")
                    bruta = copy.deepcopy(bruta)
                    bruta.pop("angulo_conservador", None)
                    if s.get("type") == "i":
                        self._completar_imagem(bruta)
                    nova = g._normalizar_option(bruta, s["type"], self.permitidas)
                    if not nova.get("desdobramento") and original.get("desdobramento") and nova.get("fact") == original.get("fact"):
                        nova["desdobramento"] = original["desdobramento"]
                    for k2, (_, _, outra) in self.itens(doc).items():
                        if k2 != chave and self.parecidos(nova, outra):
                            raise ValueError("a troca repete '%s'" % outra.get("title"))
                    antes = self.repeticoes(doc) or []
                    s["options"][oi] = nova
                    depois = self.repeticoes(doc)
                    extras = list(depois or [])
                    for l in antes:
                        if l in extras:
                            extras.remove(l)
                    if depois is None or extras:
                        s["options"][oi] = original
                        raise ValueError("a troca cria repetição: " + "; ".join(extras[:2]))
                    atendidas.add(chave)
                    print("option corrigida em %s: '%s' -> '%s' (%s)" % (
                        s.get("time"), original.get("title"), nova.get("title"), str(t.get("motivo") or "")[:200]
                    ), file=sys.stderr)
                except self.erros() as e:
                    falhou = True
                    print("troca recusada em %s: %s" % (original.get("title"), e), file=sys.stderr)
            if any(k not in atendidas for k in obrigatorias):
                falhou = True
            if not falhou:
                break
        self._gravar_doc(doc)
        return doc

    def _gravar_doc(self, doc):
        self.g._gravar(doc, self.arquivo)

    def _completar_imagem(self, o):
        """Se a IA não enviou a arte ou o prompt da imagem, monta um cartaz simples com o título."""
        titulo = str(o.get("title") or "").strip()
        if not titulo:
            return
        assinatura = "Siga @rogerrio (Instagram) @rogerrioX (X)"
        if not o.get("art_text"):
            o["art_text"] = [titulo, assinatura]
        if not o.get("prompt"):
            textos = o["art_text"] if isinstance(o["art_text"], list) else [str(o["art_text"])]
            principal = [str(x) for x in textos if "Siga @rogerrio" not in str(x)]
            o["style"] = "cartaz"
            o["faces"] = ""
            o["prompt"] = (
                "Crie um cartaz de texto vertical 4:5 (1080x1350), fundo escuro com textura, letras grandes "
                "condensadas em branco e vermelho. Texto exato: " + " / ".join("'" + x.replace('"', "'") + "'" for x in principal)
                + ". No rodapé, centralizado, em letras pequenas e discretas: 'Siga' + ícone do Instagram + '@rogerrio'"
                + " + ícone do X + '@rogerrioX'."
            )

    def executar(self, doc):
        self.modelo_completo = True
        self.preservar_primeira_versao = True
        try:
            self.completar_14h(doc)
            self.corrigir_temas(doc)
            return self._executar_resto(doc)
        finally:
            self.modelo_completo = False
            self.preservar_primeira_versao = False

    def atualizar_resumo(self, doc):
        """Refaz o resumo com os temas finais, depois de todas as correções. Não chama a IA."""
        titulos = []
        for s in doc.get("slots") or []:
            opcoes = [str(o.get("title") or "").strip().rstrip(".;") for o in s.get("options") or []]
            opcoes = [t for t in opcoes if t]
            if opcoes:
                titulos.extend(opcoes)
        doc["summary"] = self.g.sem_travessao("; ".join(titulos) + ".") if titulos else ""
        return doc["summary"]

    def _executar_resto(self, doc):
        self.reforcar_tom(doc)
        # Compara primeiro todos os temas com o modelo forte e raciocínio médio,
        # em vez de aceitar automaticamente a citação que veio na geração inicial.
        antes = copy.deepcopy(doc)
        escolhida = False
        if getattr(self, "modelo_completo", False):
            escolhida = self._selecionar_melhor_citacao(doc)
        if not escolhida:
            doc.clear()
            doc.update(antes)
            self.garantir_citacao(doc)
        # última conferência: nenhuma citação fora da lista vai para publicação
        for s in doc.get("slots") or []:
            for oi, o in enumerate(list(s.get("options") or [])):
                problemas = CIT.conferir_angulo(o, self.lista) + CIT.citacoes_irregulares(o, self.lista)
                if problemas:
                    raise ValueError("option '%s': %s" % (o.get("title") or "?", "; ".join(problemas)))
        self.atualizar_resumo(doc)
        self.g._gravar(doc, self.arquivo)
        return doc
