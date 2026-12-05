"""Confere o artigo gerado antes de publicar."""
import json, sys, re, unicodedata

def norm(s):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKD', s.lower()).encode('ascii', 'ignore').decode()))
a = json.load(open(sys.argv[1], encoding="utf-8"))
BIO = "Rogerio Pires é jornalista, professor, pesquisador, mestre, doutor H.C. em educação e gestor público com atuação na área de educação tecnológica e políticas de inovação no Estado do Rio de Janeiro."
erros = []
t = a.get("texto", "")
if not t.startswith("RIO DE JANEIRO, "): erros.append("texto não começa com RIO DE JANEIRO, ")
if not t.rstrip().endswith(BIO): erros.append("texto não termina com a apresentação do autor")
corpo = t.split(" — ", 1)[1] if " — " in t[:60] else t
if "—" in corpo or "–" in corpo: erros.append("travessão no corpo do texto")
tt = a.get("titulos") or []
if len(tt) != 5 or not all(x.get("titulo") and x.get("subtitulo") for x in tt): erros.append("precisa de 5 títulos com subtítulo")
if any(c in json.dumps(tt, ensure_ascii=False) for c in "—–"): erros.append("travessão em título")
if len([k for k in (a.get("palavras_chave") or "").split(",") if k.strip()]) < 5: erros.append("menos de 5 palavras-chave")
if not a.get("titulo") or not a.get("subtitulo"): erros.append("sem título/subtítulo escolhido")
pi = a.get("prompt_imagem") or ""
if not pi or "1200" not in pi or "630" not in pi: erros.append("falta o prompt_imagem (1200 x 630) seguindo prompts/estilo-imagem-artigo.md")
elif "anexe antes de enviar" in pi.lower() and "referência de identidade" not in pi.lower(): erros.append("prompt_imagem pede foto anexada mas não manda preservar o rosto pela referência (prompts/estilo-imagem-artigo.md, REALISMO E ROSTOS)")
elif "fotojornalismo cinematogr" not in pi.lower(): erros.append("prompt_imagem fora do padrão: precisa pedir fotojornalismo cinematográfico (prompts/estilo-imagem-artigo.md)")
elif "—" in pi or "–" in pi: erros.append("travessão no prompt_imagem")
if len(sys.argv) > 2:
    try: ped = json.load(open(sys.argv[2], encoding="utf-8"))
    except Exception: ped = {}
    if ped.get("modo") == "reescrever":
        fb = (ped.get("feedback") or "").lower(); at = ped.get("atual") or {}; ed = ped.get("editado") or {}
        if "títul" not in fb and "titul" not in fb:
            for k in ("titulo", "subtitulo"):
                if at.get(k) and a.get(k) != at.get(k): erros.append(f"{k} do Rogerio foi alterado (precisa ficar exatamente: {at.get(k)})")
        historico = (ped.get("historico_feedback") or []) + [ped.get("feedback") or ""]
        if norm(t) == norm(at.get("texto") or "") and norm(a.get("titulo") or "") == norm(at.get("titulo") or "") and norm(a.get("subtitulo") or "") == norm(at.get("subtitulo") or ""):
            erros.append("reescrita idêntica ao artigo anterior; aplique as instruções editoriais")
        for pedido in historico:
            if not re.search(r"(?i)pare|retir|remov|exclu|não|idiota|rejeit|putaria|elimin", pedido):
                continue
            for frase in re.findall(r'“([^”]+)”|"([^"]+)"', pedido):
                if len(norm(frase).split()) >= 5 and norm(frase) in norm(t):
                    erros.append("trecho expressamente rejeitado reapareceu: " + frase)
        # A preservação literal de parágrafos não pode invalidar uma edição solicitada.
        # O gerador recebe os parágrafos manuais como contexto, sujeitos ao feedback.
if erros: sys.exit("artigo inválido: " + "; ".join(erros))
print("ok:", len(t.split()), "palavras")
