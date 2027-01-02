"""Gera a pauta diária de conteúdo do Instagram com o cliente de IA das notícias.

Substitui o Claude Code Action do workflow pautas.yml. Lê os mesmos insumos
de prompts/pautas.md, chama modelos_ia.completar (OpenAI ou GitHub Models) e
grava pautas/AAAA-MM-DD.json e pautas/index.json. Não faz commit nem push:
isso fica a cargo do workflow.

Uso:
  python3 tools/gerar_pauta.py
  python3 tools/gerar_pauta.py --data 2026-11-20
  python3 tools/gerar_pauta.py --self-test
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ia_comum as C
import modelos_ia
import citacoes_pauta as CIT
import revisao_pauta as REF

ROOT = Path(__file__).resolve().parent.parent
BRT = timezone(timedelta(hours=-3))
WD = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")
TIPOS = {"i": "imagem", "r": "reel", "c": "carrossel", "s": "stories"}
RISCOS = {"baixo", "médio", "medio", "alto"}
# Horário de relógio (hora marcada): 7h, 08h, 14h30. Não aceita data (11/11).
HORA_RE = re.compile(r"^([01]?\d|2[0-3])h([0-5]\d)?$")
HORA_COLON_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
DATA_RE = re.compile(r"^\d{1,2}/\d{1,2}(/\d{2,4})?$")
HORA_NO_TEXTO_RE = re.compile(
    r"(?:às|as|as)\s+(\d{1,2})h(?:([0-5]\d))?"
    r"|(\d{1,2})h([0-5]\d)?"
    r"|(\d{1,2}):([0-5]\d)",
    re.I,
)
TRAVESSAO_RE = re.compile(r"[—–]")
# Sobras de Ela/novela/horóscopo que a classificação ainda pode mandar como política.
ENTRETENIMENTO_RE = re.compile(
    r"\b(unha|unhas|novela|hor[oó]scopo|moda|beleza|celebridade|"
    r"reality|bbb|a fazenda|anitta)\b",
    re.I,
)
SLOTS_PADRAO = [
    ("r", "8h", "Reel com o fato mais forte do dia"),
    ("s", "Noite", "Stories com enquete sobre o tema do Reel"),
]


def agora_sp(agora=None):
    if agora is None:
        agora = datetime.now(BRT)
    elif agora.tzinfo is None:
        agora = agora.replace(tzinfo=BRT)
    else:
        agora = agora.astimezone(BRT)
    return agora


def data_da_pauta(agora=None):
    """Amanhã, salvo se ainda for antes das 6h em Brasília: aí é hoje."""
    agora = agora_sp(agora)
    dia = agora.date() if agora.hour < 6 else (agora + timedelta(days=1)).date()
    return dia


def weekday_de(dia):
    return WD[dia.weekday()]


def _ler_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _texto(path, padrao=""):
    p = Path(path)
    return p.read_text(encoding="utf-8") if p.exists() else padrao


def sem_travessao(valor):
    if isinstance(valor, str):
        return TRAVESSAO_RE.sub("-", valor)
    if isinstance(valor, list):
        return [sem_travessao(x) for x in valor]
    if isinstance(valor, dict):
        return {k: sem_travessao(v) for k, v in valor.items()}
    return valor


def _campo_str(valor):
    """Texto plano: a IA às vezes devolve lista no lugar de string (ex.: faces)."""
    if isinstance(valor, list):
        partes = []
        for x in valor:
            if isinstance(x, dict):
                s = " ".join(str(v).strip() for v in x.values() if str(v).strip())
            else:
                s = str(x).strip()
            if s:
                partes.append(s)
        return ", ".join(partes)
    if valor is None:
        return ""
    return str(valor).strip()


ESTILOS_VALIDOS = {"ilustracao", "realista", "foto-oficial", "cartaz", "print"}
ESTILO_PADRAO = "ilustracao"


def _normalizar_style(valor, titulo=""):
    estilo = _campo_str(valor).lower().replace("ç", "c").replace("ã", "a")
    estilo = estilo.replace("á", "a").replace("é", "e")
    if estilo in ESTILOS_VALIDOS:
        return estilo
    if estilo:
        print(
            f"aviso: style {valor!r} em '{titulo}' trocado por '{ESTILO_PADRAO}'",
            file=sys.stderr,
        )
    else:
        print(
            f"aviso: style vazio em '{titulo}' preenchido com '{ESTILO_PADRAO}'",
            file=sys.stderr,
        )
    return ESTILO_PADRAO


def normalizar_hora(valor, texto=""):
    """Devolve hora no formato 7h / 14h30, ou None se não for horário de relógio."""
    v = (valor or "").strip().lower().replace(" ", "")
    v = v.replace("hs", "h").replace("hrs", "h")
    m = HORA_COLON_RE.match(v)
    if m:
        h, mm = int(m.group(1)), m.group(2)
        return f"{h}h{mm}" if mm != "00" else f"{h}h"
    m = HORA_RE.match(v)
    if m:
        h, mm = int(m.group(1)), m.group(2)
        return f"{h}h{mm}" if mm and mm != "00" else f"{h}h"
    # Data no campo de hora (ex.: "11/11") não serve; tenta achar hora no texto.
    if DATA_RE.match((valor or "").strip()) or not HORA_RE.match(v or "x"):
        for m in HORA_NO_TEXTO_RE.finditer(texto or ""):
            if m.group(1) is not None:
                h, mm = int(m.group(1)), m.group(2)
            elif m.group(3) is not None:
                h, mm = int(m.group(3)), m.group(4)
            else:
                h, mm = int(m.group(5)), m.group(6)
            if 0 <= h <= 23:
                return f"{h}h{mm}" if mm and mm != "00" else f"{h}h"
    return None


def limpar_agenda(agenda):
    """Garante hora marcada em cada item; descarta data no lugar da hora."""
    out = []
    for item in agenda or []:
        if not isinstance(item, dict):
            continue
        texto = item.get("text") or item.get("texto") or ""
        hora = normalizar_hora(item.get("time") or item.get("hora") or "", texto)
        if not hora:
            print(
                f"aviso: item de agenda sem hora marcada ignorado "
                f"(time={item.get('time')!r})",
                file=sys.stderr,
            )
            continue
        src = item.get("source") or item.get("fonte") or {}
        if not isinstance(src, dict):
            src = {}
        out.append({
            "time": hora,
            "text": sem_travessao(texto).strip(),
            "source": {
                "name": (src.get("name") or src.get("nome") or "").strip(),
                "url": (src.get("url") or "").strip(),
            },
        })
    return out


def slots_do_plano(analysis, dia):
    """Usa tipo e horário do week_plan; o texto do tema pode estar defasado."""
    wd = weekday_de(dia)
    plano = (analysis or {}).get("week_plan") or []
    for row in plano:
        if not row:
            continue
        if str(row[0]).startswith(wd):
            brutos = row[1] if len(row) > 1 else []
            out = []
            for item in brutos:
                if not item or len(item) < 2:
                    continue
                tipo, hora = item[0], item[1]
                if tipo not in TIPOS:
                    continue
                desc = item[2] if len(item) > 2 else TIPOS[tipo]
                out.append({"time": hora, "type": tipo, "kind": desc})
            if out:
                return out
    return [{"time": t, "type": tp, "kind": k} for tp, t, k in SLOTS_PADRAO]


def _seguidores():
    path = ROOT / "data.json"
    if not path.exists():
        return None
    try:
        acc = _ler_json(path).get("account") or {}
        n = acc.get("followers")
        return int(n) if n is not None else None
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def _edicao_recente():
    ix = ROOT / "noticias" / "index.json"
    if not ix.exists():
        return None, None
    dias = _ler_json(ix).get("editions") or []
    if not dias:
        return None, None
    nome = dias[-1]
    path = ROOT / "noticias" / f"{nome}.json"
    if not path.exists():
        return nome, None
    return nome, _ler_json(path)


def _pautas_recentes(dia, n=5):
    pasta = ROOT / "pautas"
    arquivos = sorted(pasta.glob("20[0-9][0-9]-[01][0-9]-[0-3][0-9].json"))
    escolhidos = []
    for path in reversed(arquivos):
        if path.stem >= dia.isoformat():
            continue
        escolhidos.append(path)
        if len(escolhidos) >= n:
            break
    return list(reversed(escolhidos))


def _resumo_pauta(path):
    d = _ler_json(path)
    opcoes = []
    for s in d.get("slots") or []:
        for o in s.get("options") or []:
            opcoes.append({
                "time": s.get("time"),
                "type": s.get("type"),
                "title": o.get("title"),
                "fact": (o.get("fact") or "")[:280],
            })
    return {
        "date": d.get("date") or path.stem,
        "summary": (d.get("summary") or "")[:400],
        "excluidos": d.get("excluidos") or [],
        "opcoes": opcoes,
    }


def _excluidos_anteriores(dia, sob, quentes):
    titulos = []
    for k in range(0, 8):
        f = ROOT / "pautas" / f"{(dia - timedelta(days=k)).isoformat()}.json"
        if not f.exists():
            continue
        for x in _ler_json(f).get("excluidos") or []:
            t = x.get("titulo") or x.get("title") or ""
            if t:
                titulos.append(t)
    for x in (sob or {}).get("excluidos") or []:
        t = x.get("titulo") or x.get("title") or ""
        if t:
            titulos.append(t)
    for x in (quentes or {}).get("excluidos") or []:
        t = x.get("titulo") or x.get("title") or ""
        if t:
            titulos.append(t)
    # únicos, ordem preservada
    vistos, out = set(), []
    for t in titulos:
        k = t.strip().lower()
        if k and k not in vistos:
            vistos.add(k)
            out.append(t)
    return out


def _janela_dias(dia, quando):
    if not quando:
        return False
    q = str(quando)[:10]
    return (dia - timedelta(days=3)).isoformat() <= q < dia.isoformat()


def _resumo_sob(sob, dia):
    out = []
    for x in (sob or {}).get("items") or []:
        quando = (x.get("done") or x.get("requested") or "")[:10]
        if not _janela_dias(dia, quando):
            continue
        for o in x.get("options") or []:
            out.append({"quando": quando, "title": o.get("title"), "fact": (o.get("fact") or "")[:220]})
    return out[:20]


def _resumo_quentes(quentes, dia):
    out = []
    for x in (quentes or {}).get("alerts") or []:
        quando = (x.get("time") or x.get("published") or "")[:10]
        if not _janela_dias(dia, quando):
            continue
        out.append({"quando": quando, "title": x.get("title"), "fact": (x.get("fact") or "")[:220]})
    return out[:20]


def _entretenimento(titulo, resumo=""):
    return bool(ENTRETENIMENTO_RE.search((titulo or "") + " " + (resumo or "")))


def _resumo_noticias(edicao):
    if not edicao:
        return [], [], []
    itens = []
    pulados = []
    for it in edicao.get("items") or []:
        titulo = it.get("title") or ""
        resumo = it.get("summary") or ""
        if _entretenimento(titulo, resumo):
            pulados.append(titulo)
            continue
        outlets = []
        for o in (it.get("outlets") or it.get("sources") or [])[:3]:
            if isinstance(o, dict) and (o.get("url") or o.get("name")):
                outlets.append({"name": o.get("name") or o.get("nome") or "", "url": o.get("url") or ""})
        itens.append({
            "id": it.get("id"),
            "segment": it.get("segment"),
            "score": it.get("score") if it.get("score") is not None else it.get("nota"),
            "title": titulo,
            "summary": resumo[:500],
            "outlets": outlets,
            "desdobramento": it.get("desdobramento") or None,
        })
    itens.sort(key=lambda x: float(x["score"] or 0), reverse=True)
    trends = []
    for t in edicao.get("x_trends") or []:
        fonte = t.get("fonte") or t.get("source") or {}
        trends.append({
            "nome": t.get("nome") or t.get("name"),
            "sobre": t.get("sobre") or "",
            "leitura": t.get("leitura") or "",
            "uso": t.get("uso") or "",
            "fonte": {
                "name": (fonte.get("name") or fonte.get("nome") or "") if isinstance(fonte, dict) else "",
                "url": (fonte.get("url") or "") if isinstance(fonte, dict) else "",
            },
        })
    return itens[:24], trends, pulados


def _urls_permitidas(*blocos):
    urls = set()

    def andar(obj):
        if isinstance(obj, dict):
            u = obj.get("url")
            if isinstance(u, str) and u.startswith("http"):
                urls.add(u)
            for v in obj.values():
                andar(v)
        elif isinstance(obj, list):
            for v in obj:
                andar(v)

    for b in blocos:
        andar(b)
    return urls


def _trends_arquivo():
    path = ROOT / "noticias" / "trends.json"
    if not path.exists():
        return None
    try:
        d = _ler_json(path)
    except (OSError, json.JSONDecodeError):
        return None
    return {
        "coletado": d.get("coletado"),
        "fonte": d.get("fonte"),
        "trends": [{"nome": t.get("nome"), "volume": t.get("volume")} for t in (d.get("trends") or [])[:20]],
    }


def _cards_analise(analysis):
    out = []
    for c in (analysis or {}).get("cards") or []:
        out.append({
            "title": c.get("title"),
            "status": c.get("status"),
            "diagnosis": (c.get("diagnosis") or "")[:400],
        })
    return out[:6]


def carregar_insumos(dia, agora=None):
    analysis = _ler_json(ROOT / "analysis.json") if (ROOT / "analysis.json").exists() else {}
    sob = _ler_json(ROOT / "pautas" / "sob-demanda.json") if (ROOT / "pautas" / "sob-demanda.json").exists() else {}
    quentes = _ler_json(ROOT / "pautas" / "quentes.json") if (ROOT / "pautas" / "quentes.json").exists() else {}
    ed_nome, edicao = _edicao_recente()
    if not C.edicao_atual(edicao, agora):
        ed_nome, edicao = None, None
    noticias, x_trends, pulados = _resumo_noticias(edicao)
    recentes = [_resumo_pauta(p) for p in _pautas_recentes(dia)]
    excluidos = _excluidos_anteriores(dia, sob, quentes)
    existente = ROOT / "pautas" / f"{dia.isoformat()}.json"
    excluidos_hoje = []
    if existente.exists():
        excluidos_hoje = _ler_json(existente).get("excluidos") or []
        for x in excluidos_hoje:
            t = x.get("titulo") or x.get("title") or ""
            if t and t not in excluidos:
                excluidos.append(t)
    return {
        "analysis": analysis,
        "slots": slots_do_plano(analysis, dia),
        "cards": _cards_analise(analysis),
        "headline_analise": (analysis or {}).get("headline"),
        "pautas_recentes": recentes,
        "sob": _resumo_sob(sob, dia),
        "quentes": _resumo_quentes(quentes, dia),
        "excluidos": excluidos,
        "excluidos_hoje": excluidos_hoje,
        "edicao_nome": ed_nome,
        "edicao_quando": (edicao or {}).get("generated") if edicao else None,
        "headline_noticias": (edicao or {}).get("headline") if edicao else None,
        "noticias": noticias,
        "x_trends": x_trends,
        "entretenimento_ignorado": pulados,
        "trends_x": _trends_arquivo(),
        "seguidores": _seguidores(),
    }


BLOCO_EDITORIAL = '\nLINHA EDITORIAL OBRIGATÓRIA DA PAUTA (vale para todas as options, todos os horários):\n- A pauta é SEMPRE da direita conservadora e de oposição ao governo Lula, ao PT e aos ministros do STF indicados por eles ou alinhados a eles, especialmente Alexandre de Moraes, Flávio Dino, Gilmar Mendes, Dias Toffoli e Cristiano Zanin. Tom contundente, sem concessões ao governo: nada de elogio, alívio, "avanço" ou crédito dado ao governo, ao PT ou a esses ministros.\n- Rigor factual: os FATOS (fact, números, datas, falas) ficam presos ao que está nos insumos. Nunca invente fato, número, data ou fala. A opinião entra no ÂNGULO e na ABORDAGEM: título fiel ao fato, mas texto da arte, ganchos, roteiro, slides, enquete e legenda com a leitura conservadora e crítica.\n- Quando o fato for do governo, do PT ou do STF, mostre o custo para o cidadão, a contradição ou o abuso. Quando o fato for da direita, apresente a proposta ou a posição pelo que ela é, sem ressalvas.\n- Mesmo em tema sem política direta (economia, segurança, cotidiano), procure o efeito das decisões do governo sobre o cidadão, sem inventar ligação que os fatos não mostrem.\n\nÂNGULO DOS GRANDES CONSERVADORES (obrigatório em 1 ou 2 assuntos mais relevantes do dia):\n- Escolha os 1 ou 2 assuntos mais relevantes da pauta e dê a cada um deles um ângulo inspirado em um destes autores: Olavo de Carvalho, Roberto Campos, Nelson Rodrigues, Edmund Burke, Margaret Thatcher, Ronald Reagan, Roger Scruton, Thomas Sowell, G. K. Chesterton.\n- Nessas options, acrescente o campo "angulo_conservador":\n  - com citação: {{"modo": "citacao", "citacao_id": "id da lista abaixo", "autor": "nome do autor", "comentario": "uma ou duas frases contundentes, começando com juízo claro e forte, ligando a citação ao fato do dia"}}\n  - sem citação que caiba: {{"modo": "inspiracao", "autor": "nome do autor", "comentario": "interpretação inspirada no pensamento do autor, SEM aspas e sem atribuir frase a ele"}}\n- Citação só pode vir da LISTA DE CITAÇÕES VERIFICADAS abaixo, pelo id, copiada com o texto EXATO (em português). Nunca cite de memória, nunca parafraseie dentro de aspas, nunca use frase que não esteja na lista. Obrigatório: pelo menos um dos assuntos principais deve usar o modo \"citacao\". Somente para um segundo assunto, se nenhuma citação couber bem, use o modo "inspiracao".\n- Para escolher a citação, compare os temas principais da pauta e escolha, da lista inteira, a citação MAIS PERTINENTE ao tema principal. Basta que o princípio da citação se aplique ao caso; a citação não precisa tratar do mesmo assunto. Evite apenas ligações forçadas.\n- Qualquer texto entre aspas atribuído a um desses autores que não esteja na lista com o texto exato faz a option ser descartada.\n- As outras options não precisam do campo.\n\nLISTA DE CITAÇÕES VERIFICADAS (id | autor | texto exato | obra, ano):\n{citacoes}\n'


def _prompt_sistema(seguidores):
    voz = _texto(ROOT / "prompts" / "voz-editorial.md")
    estilo = _texto(ROOT / "prompts" / "estilo-imagem.md")
    publico = f"cerca de {seguidores:,} seguidores".replace(",", ".") if seguidores else "cerca de 80 mil seguidores"
    return f"""Você é o pauteiro de Rogerio Pires (@rogerrio, Instagram verificado, {publico}). Ele é jornalista, professor, gestor público no Rio de Janeiro, comentarista da Jovem Pan News Rio e escreve na Revista Timeline. Linha editorial: direita conservadora, crítica ao governo Lula, ao PT, ao ativismo do STF e à grande mídia; apoio a Flávio Bolsonaro e ao PL. Tom: contundente em todos os horários e em todas as pautas, sem concessões. Público: maioria acima de 45 anos, Rio e São Paulo à frente, compartilha muito por mensagem.

Responda SOMENTE com um objeto JSON da pauta, sem markdown e sem texto fora do JSON.

VOZ EDITORIAL OBRIGATÓRIA:
{voz}

ESTILO DAS IMAGENS (vale para option de imagem e capa de carrossel, inclusive o campo "style"):
{estilo}

REGRAS DE SAÍDA:
- O objeto tem: date (AAAA-MM-DD), weekday (Seg/Ter/Qua/Qui/Sex/Sáb/Dom), generated (já informado; copie-o), summary (1 ou 2 frases), agenda (lista), slots (lista), excluidos (copie a lista recebida, sem alterar).
- agenda: só compromissos do DIA da pauta com hora marcada. Campo "time" é relógio (exemplos: "10h", "14h30", "7h"). NUNCA coloque data nesse campo (proibido: "11/11", "8/11", "8/10"). Se não houver horário conhecido, o item não entra na agenda; a data pode ir no summary.
- Cada item de agenda: {{"time": "14h", "text": "...", "source": {{"name": "...", "url": "..."}}}}. A url tem de ser uma das urls fornecidas.
- slots: use exatamente os slots informados (mesmo time e type). kind pode ser reescrito para o fato de hoje, sem repetir tema velho do plano (Enem, feriado já passado, etc.).
- Cada slot tem exatamente DUAS options (A e B) com temas diferentes.
- Todo fato tem 1 a 3 sources com name e url. Use SOMENTE urls fornecidas nos insumos. Nunca invente link, número, data ou citação.
- Imagem (type i): art_text (linhas exatas da arte, incluindo "Siga @rogerrio (Instagram) @rogerrioX (X)"), faces (uma STRING com os nomes, nunca uma lista), prompt completo em português para o ChatGPT, style OBRIGATÓRIO (só: ilustracao, realista, foto-oficial, cartaz ou print), caption curta terminando em pergunta fechada.
- Reel (type r): duration (notícia ou reação até 30s; análise até 60s; teste com 2 ganchos em hooks), script corrido para teleprompter (frase mais forte primeiro, fecha com pergunta fechada ou pedido de envio), screen_text com 2 a 4 linhas, hooks quando for teste.
- Carrossel (type c): slides com 6 a 10 strings (capa com gancho, um dado por slide, último pedindo salvar ou enviar); prompt e art_text para a capa; style.
- Stories (type s): poll com question e options (duas respostas curtas). slides opcionais de resumo.
- risk: OBRIGATÓRIO e só um destes valores exatos: "baixo", "médio" ou "alto" (nunca vazio). risk_note objetiva. Nunca afirme crime sem condenação.

FORMATO OBRIGATÓRIO DE CADA OPTION (use exatamente estes nomes de chave, em inglês; nunca deixe title, fact, sources, caption ou risk vazios):
{{"title": "manchete", "tone": "contundente", "fact": "o fato em 1 ou 2 frases", "sources": [{{"name": "Veículo", "url": "url dos insumos"}}], "caption": "legenda terminando em pergunta fechada", "risk": "baixo", "risk_note": "...", "timeline": {{"rende": false, "motivo": "..."}}, ...campos do tipo do slot}}
Cada slot: {{"time": "...", "type": "...", "kind": "...", "options": [option A, option B]}}. "options" é uma LISTA com dois objetos, nunca um objeto com chaves A e B.
- timeline: {{"rende": true, "angle": "..."}} quando der artigo de 600 a 1.200 palavras; {{"rende": false, "motivo": "..."}} caso contrário.
- title: manchete direta, sujeito e verbo, fiel ao que os jornais publicaram, sem metáfora nem enigma, até cerca de 90 caracteres. Provocação fica na arte, nos ganchos e na legenda. Português do Brasil. NUNCA use travessão (— ou –). Primeira pessoa quando for fala dele.
- Não repita o mesmo fato já pautado nos 3 dias anteriores, nem itens excluídos, nem pedidos sob demanda ou pautas quentes da janela sem fato novo. Porém, retome um tema político forte dos últimos dias quando a notícia coletada trouxer fato novo, em vez de cair em tema secundário. Fato novo pode ser uma decisão, declaração, reação, consequência, número ou detalhe relevante que não estava na pauta anterior, mesmo que não seja das últimas 24 horas. Outro título ou outro ângulo não basta. Aí o title e o fact giram em torno do fato novo e a option leva "desdobramento": "o fato novo, em uma frase". Temas que o usuário excluiu nunca voltam. Carrossel de resumo da semana leva "desdobramento": "resumo da semana" e traz pelo menos 2 fatos novos.
- Ignore notícias que sejam claramente moda, novela, horóscopo, celebridade ou lifestyle sem interesse público, mesmo que apareçam na lista.
- Priorize temas com histórico de bom desempenho: STF, corrupção, economia no bolso, imprensa, eleição, segurança pública, Rio de Janeiro. Um fato forte que também está em alta no X ganha prioridade; um ataque à direita em alta pode virar pauta de resposta com fato.
- Fontes só no campo sources. No máximo uma atribuição por texto.
""" + BLOCO_EDITORIAL.format(citacoes=CIT.lista_para_prompt()) + "\n" + REF.LINHA + REF.TOM_FORTE + REF.REGRA_DESDOBRAMENTO + REF.REGRA_CITACAO


def _prompt_usuario(dia, gerado, insumos, aviso=None):
    payload = {
        "date": dia.isoformat(),
        "weekday": weekday_de(dia),
        "generated": gerado,
        "slots_obrigatorios": insumos["slots"],
        "headline_analise": insumos.get("headline_analise"),
        "cards_analise": insumos.get("cards"),
        "edicao_noticias": insumos.get("edicao_nome"),
        "edicao_quando": insumos.get("edicao_quando"),
        "headline_noticias": insumos.get("headline_noticias"),
        "noticias": insumos["noticias"],
        "x_trends_da_edicao": insumos["x_trends"],
        "trends_x_coletados_agora": insumos.get("trends_x"),
        "pautas_recentes": insumos["pautas_recentes"],
        "sob_demanda_3_dias": insumos["sob"],
        "pautas_quentes_3_dias": insumos["quentes"],
        "excluidos": insumos["excluidos"],
        "entretenimento_ignorado": insumos.get("entretenimento_ignorado") or [],
    }
    extra = ""
    if aviso:
        extra = (
            "\n\nCORREÇÃO OBRIGATÓRIA: a tentativa anterior falhou. "
            "Reescreva a pauta inteira, corrigindo isto:\n"
            + aviso
        )
    return (
        "Monte a pauta do dia indicado. Os fatos e as urls abaixo são o único "
        "material autorizado; não invente fonte nem busque na web. Se a agenda "
        "do dia não tiver horário conhecido nos insumos, deixe a agenda curta "
        "ou vazia, mas nunca invente um horário.\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
        + extra
    )


def _prompt_slot(dia, gerado, insumos, esp, motivos, evitar):
    payload = {
        "date": dia.isoformat(),
        "weekday": weekday_de(dia),
        "generated": gerado,
        "slot_a_refazer": esp,
        "motivos_da_reprovacao": motivos,
        "temas_ja_usados_hoje_ou_nos_3_dias_anteriores": evitar,
        "noticias": insumos["noticias"],
        "x_trends_da_edicao": insumos["x_trends"],
        "trends_x_coletados_agora": insumos.get("trends_x"),
        "pautas_recentes": insumos["pautas_recentes"],
        "excluidos": insumos["excluidos"],
    }
    return (
        "Um horário da pauta ficou sem nenhuma opção válida e não pode sumir. "
        "Refaça SOMENTE este horário, com DUAS options novas e completas, de temas DIFERENTES entre si e diferentes dos outros horários de hoje, corrigindo os motivos abaixo. "
        "Pode retomar tema político forte de dias anteriores somente com fato novo da notícia coletada, preenchendo desdobramento. Prefira isso a um tema secundário. "
        "Responda SOMENTE com um objeto JSON {\"slot\": {\"time\": \"...\", \"type\": \"...\", \"kind\": \"...\", \"options\": [option A, option B]}}. "
        "Para imagem, preencha prompt, art_text, faces e style. Use somente urls dos insumos.\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def _motivos_do_slot(problemas, esp):
    t = str(esp["time"])
    return [p for p in problemas or [] if t in p] or list(problemas or [])[:6]


def _encaixar_slot(doc, novo, slots_esperados):
    """Coloca o horário recuperado na posição da grade."""
    ordem = {str(e["time"]): i for i, e in enumerate(slots_esperados)}
    slots = [s for s in doc.get("slots") or [] if str(s.get("time")) != str(novo.get("time"))]
    slots.append(novo)
    slots.sort(key=lambda s: ordem.get(str(s.get("time")), 99))
    doc["slots"] = slots
    return doc


def _evitar_do_doc(doc, insumos, exceto=None):
    evitar = []
    for s in (doc or {}).get("slots") or []:
        if exceto is not None and str(s.get("time")) == str(exceto):
            continue
        for o in s.get("options") or []:
            if o.get("title"):
                evitar.append(o["title"])
    for rp in insumos.get("pautas_recentes") or []:
        if isinstance(rp, dict):
            for op in rp.get("opcoes") or []:
                if isinstance(op, dict) and op.get("title"):
                    evitar.append(str(op["title"]))
            for k in ("titulos", "titles", "temas"):
                if isinstance(rp.get(k), list):
                    evitar.extend(str(x) for x in rp[k])
        elif isinstance(rp, str):
            evitar.append(rp)
    for x in insumos.get("excluidos") or []:
        evitar.append(x if isinstance(x, str) else str((x or {}).get("titulo") or ""))
    return [e for e in evitar if e][:60]


def _slots_repetidos(arquivo, doc, slots_esperados):
    """Horários cujas options repetem outro horário do mesmo dia ou os dias anteriores.

    Devolve {time: [mensagens]}. Numa repetição dentro do mesmo dia, refaz o horário
    que vem depois na grade.
    """
    codigo, texto = _rodar_repeticao(arquivo)
    if codigo == 0:
        return {}, texto
    ordem = [str(e["time"]) for e in slots_esperados]
    dono = {}
    for s in (doc or {}).get("slots") or []:
        for o in s.get("options") or []:
            dono[o.get("title") or ""] = str(s.get("time"))
    alvos = {}
    for linha in (texto or "").splitlines():
        if "REPETIDO" not in linha:
            continue
        m = re.search(r'REPETIDO:\s*(\S+) op[çc][ãa]o \S+ "(.*?)" repete (.*)', linha)
        if not m:
            continue
        t1, _tit, resto = m.group(1), m.group(2), m.group(3)
        alvo = t1
        m2 = re.match(r'(\S+) op[çc][ãa]o \S+ ".*?" no mesmo dia', resto)
        if m2 and m2.group(1) in ordem and t1 in ordem:
            alvo = max((t1, m2.group(1)), key=ordem.index)
        if alvo in ordem:
            alvos.setdefault(alvo, []).append(linha.strip())
    if not alvos and codigo != 0:
        # não deu para localizar: refaz o último horário da grade que existe
        presentes = [str(s.get("time")) for s in doc.get("slots") or []]
        if presentes:
            alvos[presentes[-1]] = [l.strip() for l in texto.splitlines() if "REPETIDO" in l][:4]
    return alvos, texto


def _refazer_slots(doc, alvos, dia, gerado, insumos, permitidas, tentativas_por_slot=2):
    """Refaz horários apontados (sumidos ou repetidos). Só troca um horário se a nova versão for válida."""
    problemas = list(doc.get("avisos") or [])
    for esp in insumos["slots"]:
        t = str(esp["time"])
        if t not in alvos:
            continue
        motivos = list(alvos[t]) + _motivos_do_slot(problemas, esp)
        for n in range(1, tentativas_por_slot + 1):
            mensagens = [
                {"role": "system", "content": _prompt_sistema(insumos.get("seguidores"))},
                {"role": "user", "content": _prompt_slot(dia, gerado, insumos, esp, motivos, _evitar_do_doc(doc, insumos, exceto=t))},
            ]
            try:
                bruto = modelos_ia.completar(
                    mensagens, schema_nome="pauta_slot", max_tokens=5000, temperature=0.3, timeout=180,
                )
                slot = bruto.get("slot") if isinstance(bruto, dict) and isinstance(bruto.get("slot"), dict) else bruto
                if isinstance(bruto, dict) and isinstance(bruto.get("slots"), list) and not (isinstance(slot, dict) and slot.get("options")):
                    slot = next((x for x in bruto["slots"] if isinstance(x, dict) and str(x.get("time")) == t), slot)
                if not isinstance(slot, dict):
                    raise ValueError("a nova tentativa não devolveu um slot")
                slot = dict(slot, time=esp["time"])
                parcial = normalizar_pauta({"slots": [slot]}, dia, gerado, [esp], permitidas, insumos["excluidos_hoje"])
            except (modelos_ia.ModelError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as e:
                print(f"nova tentativa {n} do horário {t} falhou: {e}", file=sys.stderr)
                motivos.append(str(e))
                continue
            novos = parcial.get("slots") or []
            if novos and novos[0].get("options"):
                _encaixar_slot(doc, novos[0], insumos["slots"])
                print(f"horário {t} refeito na nova tentativa {n}", file=sys.stderr)
                break
            motivos.extend(parcial.get("avisos") or [])
    return doc


def _recuperar_slots(doc, dia, gerado, insumos, permitidas, tentativas_por_slot=2):
    """Nova tentativa só para cada horário que ficou sem opção válida, antes de publicar sem ele."""
    faltando = slots_faltando(doc, insumos["slots"])
    if not faltando:
        return doc
    problemas = list(doc.get("avisos") or [])
    for esp in faltando:
        for n in range(1, tentativas_por_slot + 1):
            evitar = _evitar_do_doc(doc, insumos, exceto=esp["time"])
            mensagens = [
                {"role": "system", "content": _prompt_sistema(insumos.get("seguidores"))},
                {"role": "user", "content": _prompt_slot(dia, gerado, insumos, esp, _motivos_do_slot(problemas, esp), evitar)},
            ]
            try:
                bruto = modelos_ia.completar(
                    mensagens, schema_nome="pauta_slot", max_tokens=5000, temperature=0.3, timeout=180,
                )
                slot = bruto.get("slot") if isinstance(bruto, dict) and isinstance(bruto.get("slot"), dict) else bruto
                if isinstance(bruto, dict) and isinstance(bruto.get("slots"), list) and not (isinstance(slot, dict) and slot.get("options")):
                    slot = next((x for x in bruto["slots"] if isinstance(x, dict) and str(x.get("time")) == str(esp["time"])), slot)
                if not isinstance(slot, dict):
                    raise ValueError("a nova tentativa não devolveu um slot")
                slot = dict(slot, time=esp["time"])
                parcial = normalizar_pauta(
                    {"slots": [slot]}, dia, gerado, [esp], permitidas, insumos["excluidos_hoje"],
                )
            except (modelos_ia.ModelError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as e:
                print(f"nova tentativa {n} do horário {esp['time']} falhou: {e}", file=sys.stderr)
                problemas.append(f"slot {esp['time']}: {e}")
                continue
            novos = parcial.get("slots") or []
            if novos and novos[0].get("options"):
                _encaixar_slot(doc, novos[0], insumos["slots"])
                print(f"horário {esp['time']} recuperado na nova tentativa {n}", file=sys.stderr)
                break
            problemas.extend(parcial.get("avisos") or [])
    ainda = slots_faltando(doc, insumos["slots"])
    avisos = [a for a in doc.get("avisos") or [] if "sem option válida" not in a and "não veio na resposta" not in a]
    for e in ainda:
        avisos.append(f"slot {e['time']} sem option válida mesmo após nova tentativa")
    if avisos:
        doc["avisos"] = avisos[:10]
    else:
        doc.pop("avisos", None)
    return doc


def _filtrar_fontes(sources, permitidas):
    out = []
    vistos = set()
    for s in sources or []:
        if not isinstance(s, dict):
            continue
        url = (s.get("url") or "").strip()
        name = (s.get("name") or s.get("nome") or "").strip()
        if url not in permitidas:
            continue
        if url in vistos:
            continue
        vistos.add(url)
        out.append({"name": name, "url": url})
        if len(out) >= 3:
            break
    return out


# Chaves alternativas que o modelo às vezes usa no lugar das oficiais.
CHAVES_TITLE = ("title", "titulo", "título", "manchete", "headline", "tema")
CHAVES_FACT = ("fact", "fato", "fatos", "facts", "resumo_fato", "descricao", "descrição", "contexto")
# Variações de risco aceitas; vazio ou desconhecido vira "médio" (cautela).
RISCO_MAP = {
    "baixo": "baixo", "low": "baixo", "baixa": "baixo", "pequeno": "baixo",
    "médio": "médio", "medio": "médio", "média": "médio", "media": "médio",
    "medium": "médio", "moderado": "médio", "moderate": "médio",
    "alto": "alto", "alta": "alto", "high": "alto", "elevado": "alto",
}
RISCO_PADRAO = "médio"


def _primeiro_texto(opt, chaves):
    for k in chaves:
        v = opt.get(k)
        if isinstance(v, list):
            v = " ".join(str(x) for x in v if str(x).strip())
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _titulo_do_fato(fact, limite=90):
    """Manchete de emergência: primeira frase do fato, cortada em ~90 caracteres."""
    frase = re.split(r"(?<=[.!?])\s+", fact.strip(), maxsplit=1)[0].rstrip(".")
    if len(frase) > limite:
        frase = frase[:limite].rsplit(" ", 1)[0]
    return frase


def _desembrulhar_option(opt):
    """Aceita {"A": {...}} ou {"option": {...}} quando o modelo embrulha a option."""
    if isinstance(opt, dict) and len(opt) == 1:
        (unico,) = opt.values()
        if isinstance(unico, dict) and any(k in unico for k in CHAVES_TITLE + CHAVES_FACT):
            return unico
    return opt


def _normalizar_risco(valor):
    v = str(valor or "").strip().lower()
    return RISCO_MAP.get(v), v


def _normalizar_option(opt, tipo, permitidas):
    opt = _desembrulhar_option(opt)
    if not isinstance(opt, dict):
        raise ValueError("option não é objeto")
    title = sem_travessao(_primeiro_texto(opt, CHAVES_TITLE))
    fact = sem_travessao(_primeiro_texto(opt, CHAVES_FACT))
    if not fact:
        chaves = ", ".join(sorted(opt.keys())) or "nenhuma"
        raise ValueError(
            f"option '{title or '?'}' sem o campo \"fact\" (chaves recebidas: {chaves}). "
            "Toda option precisa de \"title\" e \"fact\" preenchidos."
        )
    if not title:
        title = _titulo_do_fato(fact)
    fontes = _filtrar_fontes(opt.get("sources") or opt.get("fontes") or [], permitidas)
    if not fontes:
        raise ValueError(f"option '{title}' ficou sem fonte válida (url precisa ter vindo dos insumos)")
    risk, risk_bruto = _normalizar_risco(opt.get("risk") or opt.get("risco"))
    risk_note = sem_travessao(_campo_str(opt.get("risk_note") or opt.get("nota_risco")))
    if risk is None:
        print(
            f"aviso: risk {risk_bruto!r} em '{title}' trocado por '{RISCO_PADRAO}'",
            file=sys.stderr,
        )
        risk = RISCO_PADRAO
        if not risk_note:
            risk_note = "Risco não informado pelo modelo; revisar antes de publicar."
    tl = opt.get("timeline") or {}
    if not isinstance(tl, dict):
        tl = {}
    rende = bool(tl.get("rende"))
    timeline = {"rende": rende}
    if rende:
        timeline["angle"] = sem_travessao(_campo_str(tl.get("angle")))
        if not timeline["angle"]:
            # sem ângulo não há artigo, mas a option continua válida
            timeline = {"rende": False, "motivo": "Ângulo de artigo não informado."}
    else:
        timeline["motivo"] = sem_travessao(_campo_str(tl.get("motivo") or tl.get("angle"))) or "Não sustenta artigo agora."
    out = {
        "title": title,
        "tone": sem_travessao(_campo_str(opt.get("tone"))),
        "fact": fact,
        "sources": fontes,
        "caption": sem_travessao(_campo_str(opt.get("caption"))),
        "risk": risk,
        "risk_note": risk_note,
        "timeline": timeline,
    }
    if opt.get("desdobramento"):
        out["desdobramento"] = sem_travessao(_campo_str(opt.get("desdobramento")))
    if tipo == "i":
        estilo = _normalizar_style(opt.get("style"), title)
        art = opt.get("art_text") or []
        if isinstance(art, str):
            art = [art]
        out["style"] = estilo
        out["art_text"] = [sem_travessao(str(x)) for x in art if str(x).strip()]
        out["faces"] = sem_travessao(_campo_str(opt.get("faces")))
        out["prompt"] = sem_travessao(_campo_str(opt.get("prompt")))
        if not out["prompt"] or not out["art_text"]:
            raise ValueError(f"imagem '{title}' sem prompt ou art_text")
    elif tipo == "r":
        out["duration"] = sem_travessao(_campo_str(opt.get("duration")))
        hooks = opt.get("hooks") or []
        if hooks:
            out["hooks"] = [sem_travessao(str(x)) for x in hooks[:4]]
        out["script"] = sem_travessao(_campo_str(opt.get("script")))
        st = opt.get("screen_text") or []
        if isinstance(st, str):
            st = [st]
        out["screen_text"] = [sem_travessao(str(x)) for x in st if str(x).strip()][:4]
        if not out["script"]:
            raise ValueError(f"reel '{title}' sem script")
    elif tipo == "c":
        slides = opt.get("slides") or []
        if isinstance(slides, str):
            slides = [slides]
        out["slides"] = [sem_travessao(str(x)) for x in slides if str(x).strip()]
        if not (6 <= len(out["slides"]) <= 10):
            raise ValueError(f"carrossel '{title}' precisa de 6 a 10 slides (veio {len(out['slides'])})")
        if opt.get("style"):
            out["style"] = _campo_str(opt.get("style"))
        if opt.get("prompt"):
            out["prompt"] = sem_travessao(_campo_str(opt.get("prompt")))
        if opt.get("art_text"):
            art = opt.get("art_text")
            if isinstance(art, str):
                art = [art]
            out["art_text"] = [sem_travessao(str(x)) for x in art]
        if opt.get("faces"):
            out["faces"] = sem_travessao(_campo_str(opt.get("faces")))
    elif tipo == "s":
        poll = opt.get("poll") or {}
        if not isinstance(poll, dict) or not poll.get("question") or not poll.get("options"):
            raise ValueError(f"stories '{title}' sem poll")
        opcoes = [sem_travessao(str(x)) for x in (poll.get("options") or []) if str(x).strip()]
        if len(opcoes) < 2:
            raise ValueError(f"stories '{title}' precisa de 2 opções na enquete")
        out["poll"] = {
            "question": sem_travessao(str(poll.get("question")).strip()),
            "options": opcoes[:4],
        }
        if opt.get("slides"):
            slides = opt.get("slides")
            if isinstance(slides, str):
                slides = [slides]
            out["slides"] = [sem_travessao(str(x)) for x in slides if str(x).strip()]
        if opt.get("style"):
            out["style"] = _campo_str(opt.get("style"))
    else:
        raise ValueError(f"tipo de slot desconhecido: {tipo}")
    if not out.get("caption"):
        raise ValueError(f"option '{title}' sem caption")
    if isinstance(opt.get("angulo_conservador"), dict):
        out["angulo_conservador"] = opt["angulo_conservador"]
    # citação de conservador fora da lista verificada, ou com texto diferente, derruba só esta option
    CIT.aplicar_angulo(out)
    return out


def _casar_slots(slots_esperados, slots_in):
    """Liga cada horário da grade ao slot devolvido pela IA com o mesmo horário.

    Antes a ligação era só pela posição: se a IA pulasse ou trocasse um horário,
    os seguintes andavam uma casa e um horário podia sumir. Sem horário igual,
    usa a posição, como antes.
    """
    def chave(t):
        return str(t or "").strip().lower().replace(" ", "")

    usados = set()
    pares = []
    for esp in slots_esperados:
        achado = None
        for i, s in enumerate(slots_in):
            if i in usados or not isinstance(s, dict):
                continue
            if chave(s.get("time")) and chave(s.get("time")) == chave(esp["time"]):
                achado = i
                break
        if achado is not None:
            usados.add(achado)
        pares.append(achado)
    horarios = {chave(e["time"]) for e in slots_esperados}
    for k, esp in enumerate(slots_esperados):
        if pares[k] is not None:
            continue
        if k < len(slots_in) and k not in usados:
            s = slots_in[k]
            # não rouba pela posição um slot que diz ser de outro horário da grade
            if isinstance(s, dict) and chave(s.get("time")) in horarios and chave(s.get("time")) != chave(esp["time"]):
                continue
            pares[k] = k
            usados.add(k)
    return [(esp, slots_in[i] if i is not None else None) for esp, i in zip(slots_esperados, pares)]


def slots_faltando(doc, slots_esperados):
    presentes = {str(s.get("time")) for s in (doc or {}).get("slots") or [] if s.get("options")}
    return [e for e in slots_esperados if str(e["time"]) not in presentes]


def normalizar_pauta(bruto, dia, gerado, slots_esperados, permitidas, excluidos_hoje):
    if not isinstance(bruto, dict):
        raise ValueError("o modelo não devolveu um objeto JSON")
    if TRAVESSAO_RE.search(json.dumps(bruto, ensure_ascii=False)):
        bruto = sem_travessao(bruto)
    slots_in = bruto.get("slots") or []
    if isinstance(slots_in, dict):
        slots_in = list(slots_in.values())
    if len(slots_in) != len(slots_esperados):
        print(f"aviso: esperava {len(slots_esperados)} slots, veio {len(slots_in)}; sigo com os que vieram", file=sys.stderr)
    slots, problemas = [], []
    for esp, s in _casar_slots(slots_esperados, slots_in):
        if s is None:
            problemas.append(f"slot {esp['time']} não veio na resposta")
            continue
        if not isinstance(s, dict):
            problemas.append(f"slot {esp['time']} inválido")
            continue
        tipo = esp["type"]  # o tipo do slot é o da grade, não o que o modelo escreveu
        opts = s.get("options") or []
        if isinstance(opts, dict):
            opts = list(opts.values())
        boas = []
        for o in opts:
            try:
                boas.append(_normalizar_option(o, tipo, permitidas))
            except (ValueError, TypeError, AttributeError) as e:
                # descarta só a option ruim; a outra segue
                problemas.append(str(e))
                print(f"aviso: option descartada no slot {esp['time']}: {e}", file=sys.stderr)
            if len(boas) == 2:
                break
        if not boas:
            problemas.append(f"slot {esp['time']} sem option válida")
            continue
        slots.append({
            "time": esp["time"],
            "type": esp["type"],
            "kind": sem_travessao(_campo_str(s.get("kind") or esp.get("kind"))),
            "options": boas,
        })
    if not slots:
        raise ValueError("nenhum slot válido: " + "; ".join(problemas[:4]))
    doc = {
        "date": dia.isoformat(),
        "weekday": weekday_de(dia),
        "generated": gerado,
        "summary": sem_travessao(_campo_str(bruto.get("summary"))) or "Conteúdo do dia: " + "; ".join(
            s["options"][0]["title"] for s in slots[:3]
        ) + ".",
        "agenda": limpar_agenda(bruto.get("agenda") or []),
        "slots": slots,
        "excluidos": excluidos_hoje or [],
    }
    if problemas:
        doc["avisos"] = problemas[:10]
    if TRAVESSAO_RE.search(json.dumps(doc, ensure_ascii=False)):
        doc = sem_travessao(doc)
    return doc


def atualizar_index(dia, pasta=None):
    pasta = Path(pasta or (ROOT / "pautas"))
    path = pasta / "index.json"
    if path.exists():
        ix = _ler_json(path)
    else:
        ix = {"days": []}
    days = list(ix.get("days") or [])
    chave = dia.isoformat() if hasattr(dia, "isoformat") else str(dia)
    if chave not in days:
        days.append(chave)
    days = sorted(set(days))
    path.write_text(json.dumps({"days": days}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _rodar_repeticao(arquivo):
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "repeticao.py"), str(arquivo)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    texto = (r.stdout or "") + (r.stderr or "")
    return r.returncode, texto


def _gravar(doc, arquivo):
    Path(arquivo).write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _escrever_output(arquivo, dia):
    dest = os.environ.get("GITHUB_OUTPUT")
    if not dest:
        return
    with open(dest, "a", encoding="utf-8") as fh:
        fh.write(f"arquivo={arquivo}\n")
        fh.write(f"data={dia.isoformat()}\n")


_CONTEXTO_GERACAO = {}


def _com_modelo_da_pauta(funcao):
    """Toda a pauta, inclusive novas tentativas e reservas, usa o modelo da pauta."""
    def executar(*args, **kwargs):
        modelo = modelos_ia.MODELO_PAUTA
        valores = {
            "OPENAI_MODEL": modelo,
            "OPENAI_MODEL_MINI": modelo,
            "OPENAI_MODEL_RESERVA": modelo,
            "GITHUB_MODELS_MODEL": "openai/" + modelo,
        }
        anteriores = {k: os.environ.get(k) for k in valores}
        os.environ.update(valores)
        try:
            return funcao(*args, **kwargs)
        finally:
            for k, v in anteriores.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    executar.__name__ = funcao.__name__
    executar.__doc__ = funcao.__doc__
    return executar


@_com_modelo_da_pauta
def gerar(dia=None, agora=None):
    """Gera a pauta e, em qualquer caminho de saída, faz a revisão editorial final antes de devolver."""
    _CONTEXTO_GERACAO.clear()
    arquivo = _gerar_inicial(dia=dia, agora=agora)
    ctx = dict(_CONTEXTO_GERACAO)
    doc = _ler_json(arquivo)
    anterior = json.loads(json.dumps(doc))
    try:
        REF.Revisao(__import__("sys").modules[__name__], ctx["dia"], ctx["gerado"], ctx["insumos"], ctx["permitidas"], arquivo).executar(doc)
    except (modelos_ia.ModelError, ValueError, TypeError, AttributeError, KeyError, IndexError) as e:
        print(f"aviso: revisão editorial final não concluída; mantida a pauta anterior ({e})", file=sys.stderr)
        _gravar(anterior, arquivo)
    return arquivo


def _gerar_inicial(dia=None, agora=None):
    agora = agora_sp(agora)
    dia = dia or data_da_pauta(agora)
    gerado = agora.replace(microsecond=0).isoformat()
    insumos = carregar_insumos(dia, agora)
    _CONTEXTO_GERACAO.update(dia=dia, gerado=gerado, insumos=insumos)
    permitidas = _urls_permitidas(
        insumos["noticias"], insumos["x_trends"], insumos.get("trends_x"),
        insumos["pautas_recentes"], insumos["sob"], insumos["quentes"],
    )
    print(
        f"pauta de {dia.isoformat()} ({weekday_de(dia)}), generated={gerado}, "
        f"edição={insumos.get('edicao_nome') or 'nenhuma'}, "
        f"notícias={len(insumos['noticias'])}, slots={len(insumos['slots'])}",
        file=sys.stderr,
    )
    _CONTEXTO_GERACAO.update(permitidas=permitidas)
    arquivo = ROOT / "pautas" / f"{dia.isoformat()}.json"
    aviso = None
    ultimo_erro = None
    melhor = None
    for tentativa in range(1, 4):
        mensagens = [
            {"role": "system", "content": _prompt_sistema(insumos.get("seguidores"))},
            {"role": "user", "content": _prompt_usuario(dia, gerado, insumos, aviso)},
        ]
        try:
            bruto = modelos_ia.completar(
                mensagens,
                schema_nome="pauta",
                max_tokens=8000,
                temperature=0.3,
                timeout=180,
            )
            doc = normalizar_pauta(
                bruto, dia, gerado, insumos["slots"], permitidas, insumos["excluidos_hoje"],
            )
        except (modelos_ia.ModelError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as e:
            ultimo_erro = e
            aviso = str(e)
            print(f"tentativa {tentativa} falhou: {e}", file=sys.stderr)
            continue
        if melhor is None or _n_options(doc) >= _n_options(melhor):
            melhor = doc
        if slots_faltando(doc, insumos["slots"]) and tentativa < 3:
            ultimo_erro = ValueError("pauta incompleta: " + "; ".join(doc.get("avisos") or []))
            aviso = "Algumas options vieram inválidas e foram descartadas; refaça todas completas:\n" + "\n".join(doc.get("avisos") or [])
            print(f"tentativa {tentativa}: {ultimo_erro}", file=sys.stderr)
            continue
        _gravar(doc, arquivo)
        codigo, texto = _rodar_repeticao(arquivo)
        if codigo == 0:
            atualizar_index(dia)
            usados = ", ".join(modelos_ia.modelos_usados()) or "desconhecido"
            usd, _por = modelos_ia.custo_usd()
            print(f"pauta gravada em {arquivo} (modelo {usados}, ~US$ {usd:.4f})")
            print(texto.strip() or "sem repetição")
            _escrever_output(arquivo, dia)
            return arquivo
        ultimo_erro = RuntimeError(texto.strip() or "repetição")
        aviso = "O verificador de repetição recusou a pauta:\n" + texto
        print(f"tentativa {tentativa}: repetição\n{texto}", file=sys.stderr)
        if not slots_faltando(doc, insumos["slots"]) and insumos.get("noticias"):
            # A pauta completa segue para a revisão editorial, que resolve todas as repetições de uma vez.
            # Evita gerar várias vezes a mesma pauta com o modelo forte.
            atualizar_index(dia)
            print(f"pauta gravada em {arquivo}; repetições seguem para a revisão editorial final")
            _escrever_output(arquivo, dia)
            return arquivo
        if tentativa >= 2:
            # refaz só o horário repetido, em vez de refazer a pauta inteira
            if slots_faltando(doc, insumos["slots"]):
                doc = _recuperar_slots(doc, dia, gerado, insumos, permitidas)
            alvos, _t = _slots_repetidos(arquivo, doc, insumos["slots"])
            if alvos:
                print(f"refazendo por repetição os horários: {', '.join(alvos)}", file=sys.stderr)
                doc = _refazer_slots(doc, alvos, dia, gerado, insumos, permitidas)
                _gravar(doc, arquivo)
                codigo2, texto2 = _rodar_repeticao(arquivo)
                if melhor is None or (_n_options(doc) >= _n_options(melhor) and not slots_faltando(doc, insumos["slots"])):
                    melhor = doc
                if codigo2 == 0 and not slots_faltando(doc, insumos["slots"]):
                    atualizar_index(dia)
                    print(f"pauta gravada em {arquivo} após refazer horário repetido")
                    _escrever_output(arquivo, dia)
                    return arquivo
                ultimo_erro = RuntimeError(texto2.strip() or "repetição")
                aviso = "O verificador de repetição recusou a pauta:\n" + texto2
    if melhor is not None:
        # três tentativas sem pauta perfeita: antes de publicar sem um horário, tenta de novo só aquele horário
        if slots_faltando(melhor, insumos["slots"]):
            melhor = _recuperar_slots(melhor, dia, gerado, insumos, permitidas)
        _gravar(melhor, arquivo)
        alvos, _t = _slots_repetidos(arquivo, melhor, insumos["slots"])
        if alvos:
            print(f"antes de publicar, refazendo por repetição os horários: {', '.join(alvos)}", file=sys.stderr)
            candidato = _refazer_slots(json.loads(json.dumps(melhor)), alvos, dia, gerado, insumos, permitidas)
            _gravar(candidato, arquivo)
            cod3, txt3 = _rodar_repeticao(arquivo)
            if cod3 == 0 and not slots_faltando(candidato, insumos["slots"]):
                melhor = candidato
            else:
                _gravar(melhor, arquivo)
        # três tentativas sem pauta perfeita: publica a melhor versão válida, com aviso
        atualizar_index(dia)
        print(f"aviso: publiquei a melhor versão após 3 tentativas ({_n_options(melhor)} options); último problema: {ultimo_erro}", file=sys.stderr)
        print(f"pauta gravada em {arquivo}")
        _escrever_output(arquivo, dia)
        return arquivo
    raise SystemExit(f"não consegui gerar uma pauta válida: {ultimo_erro}")


def _n_options(doc):
    return sum(len(s.get("options") or []) for s in (doc or {}).get("slots") or [])


def _self_test():
    # data da pauta
    d6 = agora_sp(datetime(2026, 11, 19, 5, 59, tzinfo=BRT))
    d7 = agora_sp(datetime(2026, 11, 19, 6, 0, tzinfo=BRT))
    assert data_da_pauta(d6).isoformat() == "2026-11-19", data_da_pauta(d6)
    assert data_da_pauta(d7).isoformat() == "2026-11-20", data_da_pauta(d7)
    assert weekday_de(data_da_pauta(d7)) == "Sex"

    # hora marcada, nunca data
    assert normalizar_hora("10h") == "10h"
    assert normalizar_hora("14h30") == "14h30"
    assert normalizar_hora("7h00") == "7h"
    assert normalizar_hora("14:30") == "14h30"
    assert normalizar_hora("11/11") is None
    assert normalizar_hora("8/11") is None
    assert normalizar_hora("8/10") is None
    assert normalizar_hora("11/11", "O prazo termina às 16h desta terça") == "16h"
    assert normalizar_hora("Noite") is None
    agenda = limpar_agenda([
        {"time": "10h", "text": "STF julga a lei.", "source": {"name": "Folha", "url": "https://folha.uol.com.br/x"}},
        {"time": "11/11", "text": "Vaquinha termina.", "source": {"name": "CNN", "url": "https://cnn.com/x"}},
        {"time": "8/11", "text": "A sessão começa às 14h30 no Senado.", "source": {"name": "GP", "url": "https://g.com/x"}},
    ])
    assert [a["time"] for a in agenda] == ["10h", "14h30"], agenda
    assert all(DATA_RE.match(a["time"]) is None for a in agenda)

    assert sem_travessao("um — dois – três") == "um - dois - três"

    # index sem duplicar
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        pasta = Path(td)
        (pasta / "index.json").write_text('{"days": ["2026-11-09"]}\n', encoding="utf-8")
        atualizar_index(datetime(2026, 11, 20).date(), pasta=pasta)
        atualizar_index(datetime(2026, 11, 20).date(), pasta=pasta)
        ix = json.loads((pasta / "index.json").read_text(encoding="utf-8"))
        assert ix["days"] == ["2026-11-09", "2026-11-20"], ix

    # normalização recusa fonte inventada e aceita fonte do insumo
    permitidas = {"https://exemplo.com/materia"}
    slots = [{"time": "8h", "type": "r", "kind": "Reel teste"}]
    opt_r = {
        "title": "Senado aprova o ajuste fiscal do governo",
        "tone": "contundente",
        "fact": "O Senado aprovou o texto e enviou à Câmara.",
        "sources": [{"name": "Exemplo", "url": "https://exemplo.com/materia"}],
        "duration": "até 30s",
        "hooks": ["O Senado aprovou o ajuste.", "E agora vai para a Câmara?"],
        "script": "O Senado aprovou o ajuste fiscal. Você acha que a Câmara deve confirmar?",
        "screen_text": ["Senado aprovou", "Vai à Câmara"],
        "caption": "O Senado aprovou o ajuste. A Câmara deve confirmar, sim ou não?",
        "risk": "baixo",
        "risk_note": "Fato público da votação.",
        "timeline": {"rende": False, "motivo": "Votação pontual, sem fôlego de artigo."},
    }
    bruto = {
        "summary": "Quinta de votação no Congresso.",
        "agenda": [{"time": "10h", "text": "Sessão no Senado.", "source": {"name": "Exemplo", "url": "https://exemplo.com/materia"}}],
        "slots": [{"time": "8h", "type": "r", "kind": "Reel teste", "options": [opt_r, dict(opt_r, title="A Câmara ainda não votou o texto")]}],
    }
    doc = normalizar_pauta(bruto, datetime(2026, 11, 20).date(), "2026-11-19T20:00:00-03:00", slots, permitidas, [])
    assert doc["date"] == "2026-11-20"
    assert doc["agenda"][0]["time"] == "10h"
    assert len(doc["slots"][0]["options"]) == 2
    # chaves alternativas, título derivado do fato e risk vazio viram padrão
    alt = {k: v for k, v in opt_r.items() if k not in ("title", "fact", "risk")}
    alt["fato"] = "O Senado aprovou o ajuste fiscal. O texto vai à Câmara."
    alt["risk"] = ""
    o = _normalizar_option(alt, "r", permitidas)
    assert o["fact"].startswith("O Senado aprovou") and o["title"] == "O Senado aprovou o ajuste fiscal", o["title"]
    assert o["risk"] == "médio" and o["risk_note"] == "Fato público da votação.", o
    assert _normalizar_option(dict(opt_r, risk="Medium"), "r", permitidas)["risk"] == "médio"
    assert _normalizar_option({"A": opt_r}, "r", permitidas)["title"] == opt_r["title"]
    try:
        _normalizar_option({k: v for k, v in opt_r.items() if k != "fact"}, "r", permitidas)
        raise SystemExit("deveria recusar option sem fact")
    except ValueError as e:
        assert "fact" in str(e)
    b2 = json.loads(json.dumps(bruto))
    b2["slots"][0]["options"] = {"A": b2["slots"][0]["options"][0], "B": b2["slots"][0]["options"][1]}
    assert len(normalizar_pauta(b2, datetime(2026, 11, 20).date(), "2026-11-19T20:00:00-03:00", slots, permitidas, [])["slots"][0]["options"]) == 2

    # option com url inventada sai sozinha; o slot segue com a outra
    ruim = json.loads(json.dumps(bruto))
    ruim["slots"][0]["options"][0]["sources"] = [{"name": "Fake", "url": "https://inventado.example/x"}]
    d_ruim = normalizar_pauta(ruim, datetime(2026, 11, 20).date(), "2026-11-19T20:00:00-03:00", slots, permitidas, [])
    assert len(d_ruim["slots"][0]["options"]) == 1 and any("fonte válida" in a for a in d_ruim["avisos"])
    assert _n_options(d_ruim) == _n_options(doc) - 1
    # todas as options ruins: aí sim falha (o gerar tenta de novo)
    pior = json.loads(json.dumps(bruto))
    for sl in pior["slots"]:
        for op in sl["options"]:
            op["sources"] = [{"name": "Fake", "url": "https://inventado.example/x"}]
    try:
        normalizar_pauta(pior, datetime(2026, 11, 20).date(), "2026-11-19T20:00:00-03:00", slots, permitidas, [])
        raise SystemExit("deveria recusar pauta sem nenhuma option válida")
    except ValueError as e:
        assert "nenhum slot válido" in str(e)
    # duration numérica, summary vazio e timeline.angle como lista não derrubam
    b3 = json.loads(json.dumps(bruto))
    b3["summary"] = ""
    for sl in b3["slots"]:
        for op in sl["options"]:
            op["duration"] = 45
            op["timeline"] = {"rende": True, "angle": ["Custo", "do ajuste"]}
    d3 = normalizar_pauta(b3, datetime(2026, 11, 20).date(), "2026-11-19T20:00:00-03:00", slots, permitidas, [])
    assert d3["summary"].startswith("Conteúdo do dia")
    assert d3["slots"][0]["options"][0]["timeline"]["angle"] == "Custo, do ajuste"

    # faces como lista e style vazio não derrubam a option (só normalizam)
    opt_i = {
        "title": "Lula oficializa Geraldo Alckmin como ministro da Segurança Pública",
        "tone": "contundente",
        "fact": "O presidente formalizou a escolha. O anúncio foi feito em Brasília.",
        "sources": [{"name": "Exemplo", "url": "https://exemplo.com/materia"}],
        "caption": "Alckmin assume a Segurança. Você confia nessa escolha, sim ou não?",
        "risk": "médio",
        "risk_note": "Anúncio oficial.",
        "timeline": {"rende": False, "motivo": "Nomeação pontual."},
        "style": "",
        "faces": ["Lula", "Alckmin"],
        "art_text": ["Alckmin na Segurança", "Siga @rogerrio (Instagram) @rogerrioX (X)"],
        "prompt": "Ilustração de posse ministerial em Brasília, tom sóbrio.",
    }
    oi = _normalizar_option(opt_i, "i", permitidas)
    assert oi["style"] == "ilustracao", oi["style"]
    assert isinstance(oi["faces"], str) and "Lula" in oi["faces"] and "Alckmin" in oi["faces"], oi["faces"]
    opt_i2 = dict(opt_i, style="cartaz", faces="Lula")
    assert _normalizar_option(opt_i2, "i", permitidas)["style"] == "cartaz"
    opt_c = {
        "title": "Os 7 fatos que explicam a crise fiscal",
        "tone": "contundente",
        "fact": "O governo amplia gastos. O teto volta ao centro do debate.",
        "sources": [{"name": "Exemplo", "url": "https://exemplo.com/materia"}],
        "caption": "A crise fiscal aperta. O governo deve conter os gastos, sim ou não?",
        "risk": "baixo",
        "risk_note": "Debate público.",
        "timeline": {"rende": False, "motivo": "Resumo do dia."},
        "slides": ["Capa", "Dado 1", "Dado 2", "Dado 3", "Dado 4", "Dado 5", "Envie este card"],
        "faces": ["Lula", "Haddad"],
    }
    oc = _normalizar_option(opt_c, "c", permitidas)
    assert isinstance(oc["faces"], str) and "Haddad" in oc["faces"], oc["faces"]

    # week_plan
    plano = {"week_plan": [["Sex", [["r", "8h", "tema velho"], ["s", "Noite", "enquete"]]]]}
    sl = slots_do_plano(plano, datetime(2026, 11, 20).date())
    assert [s["type"] for s in sl] == ["r", "s"] and sl[0]["time"] == "8h"


    # --- linha editorial, citações e horários que somem ---
    sab = [
        {"time": "10h", "type": "r", "kind": "Resumo"},
        {"time": "14h", "type": "i", "kind": "Opinião"},
        {"time": "Noite", "type": "s", "kind": "Stories"},
    ]
    opt_i = {
        "title": "Lula veta proteção contra bloqueio de verbas",
        "tone": "contundente",
        "fact": "O presidente vetou o trecho aprovado pelo Congresso.",
        "sources": [{"name": "Exemplo", "url": "https://exemplo.com/materia"}],
        "caption": "O veto protege quem?",
        "risk": "baixo",
        "risk_note": "Ato oficial.",
        "timeline": {"rende": False, "motivo": "Tema pontual."},
        "style": "ilustracao",
        "faces": "Lula",
        "art_text": ["Veto"],
        "prompt": "Ilustração.",
    }
    opt_s = {
        "title": "Enquete sobre 2027",
        "tone": "sóbrio",
        "fact": "O ano começa com o Congresso em recesso.",
        "sources": [{"name": "Exemplo", "url": "https://exemplo.com/materia"}],
        "caption": "Qual tema você quer mais?",
        "risk": "baixo",
        "risk_note": "Enquete.",
        "timeline": {"rende": False, "motivo": "Interação."},
        "poll": {"question": "Qual tema?", "options": ["STF", "Economia"]},
    }
    dia_s = datetime(2027, 1, 2).date()
    ger = "2027-01-01T19:40:00-03:00"
    # a IA pula o 10h e manda 14h e Noite: antes, o 14h era lido como 10h e o Noite sumia
    pulou = {"slots": [
        {"time": "14h", "type": "i", "options": [opt_i, dict(opt_i, title="Outra imagem")]},
        {"time": "Noite", "type": "s", "options": [opt_s, dict(opt_s, title="Outra enquete")]},
    ]}
    d_p = normalizar_pauta(pulou, dia_s, ger, sab, permitidas, [])
    assert [x["time"] for x in d_p["slots"]] == ["14h", "Noite"], d_p["slots"]
    assert [x["time"] for x in slots_faltando(d_p, sab)] == ["10h"]
    # caso de 02/01: as duas imagens das 14h sem prompt ou art_text derrubam o horário
    sem_img = json.loads(json.dumps(opt_i))
    sem_img.pop("prompt")
    caso = {"slots": [
        {"time": "10h", "type": "r", "options": [opt_r, dict(opt_r, title="Outro reel")]},
        {"time": "14h", "type": "i", "options": [sem_img, dict(sem_img, title="Outra sem prompt")]},
        {"time": "Noite", "type": "s", "options": [opt_s]},
    ]}
    d_c = normalizar_pauta(caso, dia_s, ger, sab, permitidas, [])
    assert [x["time"] for x in slots_faltando(d_c, sab)] == ["14h"], d_c.get("avisos")
    # nova tentativa só das 14h recupera o horário, na posição certa
    chamadas = []
    original = modelos_ia.completar
    def falso_ok(mensagens, **kw):
        chamadas.append(mensagens[1]["content"])
        return {"slot": {"time": "14h", "type": "i", "options": [opt_i, dict(opt_i, title="Imagem refeita")]}}
    modelos_ia.completar = falso_ok
    try:
        ins = {"slots": sab, "noticias": [], "x_trends": [], "pautas_recentes": [], "excluidos": [], "excluidos_hoje": [], "seguidores": None}
        d_r = _recuperar_slots(json.loads(json.dumps(d_c)), dia_s, ger, ins, permitidas)
    finally:
        modelos_ia.completar = original
    assert len(chamadas) == 1 and "14h" in chamadas[0]
    assert [x["time"] for x in d_r["slots"]] == ["10h", "14h", "Noite"], d_r["slots"]
    assert not slots_faltando(d_r, sab)
    assert not any("sem option válida" in a for a in d_r.get("avisos") or [])
    # se a nova tentativa também falha, a pauta sai sem o horário, com aviso, sem derrubar o resto
    def falso_ruim(mensagens, **kw):
        return {"slot": {"time": "14h", "options": [sem_img]}}
    modelos_ia.completar = falso_ruim
    try:
        d_f = _recuperar_slots(json.loads(json.dumps(d_c)), dia_s, ger, ins, permitidas)
    finally:
        modelos_ia.completar = original
    assert [x["time"] for x in d_f["slots"]] == ["10h", "Noite"]
    assert any("14h sem option válida mesmo após nova tentativa" in a for a in d_f["avisos"]), d_f["avisos"]
    # citação fora da lista derruba só a option; citação da lista aparece no ângulo mostrado no site
    ruim_cit = dict(opt_r, script="Como disse Thatcher, \"o socialismo acaba quando acaba o dinheiro dos outros\". Roteiro.")
    try:
        _normalizar_option(ruim_cit, "r", permitidas)
        raise SystemExit("deveria recusar citação fora da lista")
    except ValueError as e:
        assert "não está na lista" in str(e), e
    boa_cit = dict(opt_r, angulo_conservador={"modo": "citacao", "citacao_id": "reagan-01", "comentario": "O governo cresce e o cidadão paga."})
    o_cit = _normalizar_option(boa_cit, "r", permitidas)
    assert "Citação: \"Nesta presente crise" in o_cit["timeline"]["motivo"], o_cit["timeline"]
    assert o_cit["angulo_conservador"]["autor"] == "Ronald Reagan"
    sistema = _prompt_sistema(None)
    assert "LINHA EDITORIAL OBRIGATÓRIA" in sistema and "nelson-01" in sistema and "Alexandre de Moraes" in sistema

    print("gerar_pauta: ok")


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        _self_test()
        return
    dia = None
    if "--data" in args:
        i = args.index("--data")
        try:
            dia = datetime.fromisoformat(args[i + 1]).date()
        except (IndexError, ValueError):
            print("uso: python3 tools/gerar_pauta.py [--data AAAA-MM-DD]", file=sys.stderr)
            raise SystemExit(2)
    gerar(dia=dia)


if __name__ == "__main__":
    main()
