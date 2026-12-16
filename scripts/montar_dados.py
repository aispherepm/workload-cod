#!/usr/bin/env python3
"""Monta o data.json do painel a partir dos resultados de busca do Jira salvos em arquivos JSON.

Uso: python3 scripts/montar_dados.py pagina1.json pagina2.json ...
Cada arquivo é a resposta de uma busca JQL do conector Atlassian. Grava data.json na pasta atual.

A frente de atuação ("fr") de cada ticket vem do responsável, pelo cadastro em frentes.json.
O relator ("rep") vem do campo reporter do Jira.

Tempo em andamento: quando a busca inclui o campo "changelog", o script soma as horas úteis
(segunda a sexta, 9h às 18h, no máximo 8h por dia) que o ticket passou em andamento, do momento em que
entrou em "Em andamento" até ir para homologação ou conclusão. Grava "wh" (horas), "ws" (início),
"we" (fim, vazio se ainda está em andamento) e "wp" (1 quando o Jira devolveu só parte do histórico).
Do mesmo histórico saem "hi" e "he": data e hora da última vez em que o ticket entrou em
"Homologação interna" e em "Homologação externa".
Se uma carga vier sem "changelog", os valores da carga anterior são mantidos.

Formatos aceitos (o script detecta sozinho):
- conector antigo (v1): {"issues": [...]} ou {"issues": {"nodes": [...]}}, campos customfield_* direto em fields
- conector novo (v2, "Atlassian MCP"): {"data": {"issues": [...]}}, campos personalizados em fields.customFields
- qualquer um deles embrulhado em [{"type": "text", "text": "<json>"}], como o Claude salva respostas grandes
"""
import datetime
import json
import os
import sys
import unicodedata

CLIENTE, FERRAMENTA, HEAD, INICIO = "customfield_10528", "customfield_10935", "customfield_10936", "customfield_10015"
MINIMO = 500  # abaixo disso a carga é considerada incompleta
# Status que contam como "em andamento", incluindo os nomes dos quadros antigos e a espera de PR,
# que fica entre o andamento e a homologação.
ANDAMENTO = {"em andamento", "in progress", "em desenvolvimento", "desenvolvimento", "fazendo", "aguardando pr"}
FUSO = datetime.timezone(datetime.timedelta(hours=-3))  # horário de Brasília, o mesmo do Jira


def desembrulhar(dados):
    if isinstance(dados, list) and dados and isinstance(dados[0], dict) and "text" in dados[0]:
        dados = json.loads("".join(p.get("text", "") for p in dados))
    if isinstance(dados, dict) and isinstance(dados.get("data"), dict):
        dados = dados["data"]
    lista = dados.get("issues", []) if isinstance(dados, dict) else []
    if isinstance(lista, dict):
        lista = lista.get("nodes", [])
    return lista


def campo(f, cid):
    """Valor bruto de um campo personalizado, nos dois formatos."""
    if cid in f:
        return f[cid]
    for item in (f.get("customFields") or {}).values():
        if isinstance(item, dict) and item.get("id") == cid:
            return item.get("value")
    return None


def opcao(f, cid):
    v = campo(f, cid)
    return v.get("value") if isinstance(v, dict) else (v if isinstance(v, str) else None)


def data(f, cid):
    v = campo(f, cid)
    return v[:10] if isinstance(v, str) and v else None


def chave(nome):
    """Nome sem acento, em minúsculas e sem espaços sobrando, para comparar planilha e Jira."""
    sem = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    return " ".join(sem.lower().split())


def carregar_frentes():
    """Lê frentes.json (na raiz do repositório): nome da pessoa -> frente de atuação."""
    caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frentes.json")
    if not os.path.exists(caminho):
        return {}
    with open(caminho, encoding="utf-8") as fp:
        dados = json.load(fp)
    return {chave(n): p["frente"] for p in dados.get("pessoas", []) for n in p.get("nomes", [])}


def carregar_responsaveis():
    """Lê responsaveis.json (na raiz): ticket -> responsável, para quando o conector devolve o campo vazio."""
    caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "responsaveis.json")
    if not os.path.exists(caminho):
        return {}
    with open(caminho, encoding="utf-8") as fp:
        return json.load(fp).get("tickets", {})


def horas(s):
    return round(s / 3600, 2) if isinstance(s, (int, float)) and s else None


def momento(s):
    """Data e hora do Jira ("2026-12-04T18:06:19.490-0300") no horário de Brasília, sem fuso."""
    # O conector às vezes devolve sem segundos ("2026-12-15T18:06-0300").
    corpo, fuso = s[:16], s[-5:]
    seg = s[17:19] if len(s) > 21 and s[16] == ":" else "00"
    d = datetime.datetime.strptime(corpo + ":" + seg + fuso, "%Y-%m-%dT%H:%M:%S%z")
    return d.astimezone(FUSO).replace(tzinfo=None)


def horas_uteis(a, b):
    total, dia = 0.0, a.date()
    while dia <= b.date():
        if dia.weekday() < 5:
            ini = max(a, datetime.datetime.combine(dia, datetime.time(9)))
            fim = min(b, datetime.datetime.combine(dia, datetime.time(18)))
            if fim > ini:
                total += min((fim - ini).total_seconds() / 3600, 8)
        dia += datetime.timedelta(days=1)
    return total


def andamento(i, agora):
    """Tempo em andamento a partir do histórico. Devolve None se a busca veio sem histórico."""
    log = i.get("changelog") or (i.get("fields") or {}).get("changelog")
    if not isinstance(log, dict) or "histories" not in log:
        return None
    hist = log["histories"]
    parcial = len(hist) < (log.get("total") or 0)
    trans = sorted((momento(h["created"]), it.get("fromString") or "", it.get("toString") or "")
                   for h in hist for it in h.get("items", []) if it.get("field") == "status")
    trechos, aberto = [], None
    if parcial and trans and trans[0][1].lower() in ANDAMENTO:
        aberto = min(momento(h["created"]) for h in hist)  # início real ficou fora do histórico devolvido
    for quando, _, para in trans:
        dentro = para.lower() in ANDAMENTO
        if dentro and aberto is None:
            aberto = quando
        elif not dentro and aberto is not None:
            trechos.append((aberto, quando))
            aberto = None
    fim = None if aberto is not None else (trechos[-1][1] if trechos else None)
    if aberto is not None:
        trechos.append((aberto, agora))
    if not trechos:
        return {"wh": None, "ws": None, "we": None, "wp": 1 if parcial else None}
    fmt = "%Y-%m-%dT%H:%M"
    return {"wh": round(sum(horas_uteis(a, b) for a, b in trechos), 1), "ws": trechos[0][0].strftime(fmt),
            "we": fim.strftime(fmt) if fim else None, "wp": 1 if parcial else None}


def homologacao(i):
    """Última entrada em homologação interna ("hi") e externa ("he"). None se a busca veio sem histórico."""
    log = i.get("changelog") or (i.get("fields") or {}).get("changelog")
    if not isinstance(log, dict) or "histories" not in log:
        return None
    saida = {"hi": None, "he": None}
    trans = sorted((momento(h["created"]), chave(it.get("toString")))
                   for h in log["histories"] for it in h.get("items", []) if it.get("field") == "status")
    for quando, para in trans:
        if para == "homologacao interna":
            saida["hi"] = quando.strftime("%Y-%m-%dT%H:%M")
        elif para == "homologacao externa":
            saida["he"] = quando.strftime("%Y-%m-%dT%H:%M")
    return saida


def anteriores():
    """Tempo em andamento da carga anterior, para não perder o dado se uma busca vier sem histórico."""
    try:
        with open("data.json", encoding="utf-8") as fp:
            return {r["k"]: {c: r.get(c) for c in ("wh", "ws", "we", "wp", "hi", "he")} for r in json.load(fp)["issues"]}
    except (OSError, ValueError, KeyError):
        return {}


def main(arquivos):
    vistos = {}
    frentes = carregar_frentes()
    antes, agora, sem_hist = anteriores(), datetime.datetime.now(FUSO).replace(tzinfo=None), 0
    manuais, usados = carregar_responsaveis(), set()
    for caminho in arquivos:
        with open(caminho, encoding="utf-8") as fp:
            lista = desembrulhar(json.load(fp))
        for i in lista:
            f = i["fields"]
            if not f.get("assignee") and manuais.get(i["key"]):
                f["assignee"] = {"displayName": manuais[i["key"]]}
                usados.add(i["key"])
            vistos[i["key"]] = {
                "k": i["key"], "s": f.get("summary"), "st": f["status"]["name"], "t": f["issuetype"]["name"],
                "p": (f.get("priority") or {}).get("name"), "a": (f.get("assignee") or {}).get("displayName"),
                "fr": frentes.get(chave((f.get("assignee") or {}).get("displayName"))),
                "rep": (f.get("reporter") or {}).get("displayName"),
                "due": f.get("duedate"), "start": data(f, INICIO),
                "est": horas(f.get("timeoriginalestimate")), "spent": horas(f.get("timespent")),
                "c": opcao(f, CLIENTE), "f": opcao(f, FERRAMENTA), "h": opcao(f, HEAD),
                "par": (f.get("parent") or {}).get("key"),
                "cr": (f.get("created") or "")[:10], "up": (f.get("updated") or "")[:10],
            }
            w = andamento(i, agora)
            if w is None:
                sem_hist += 1
                w = antes.get(i["key"]) or {}
                w = {c: w.get(c) for c in ("wh", "ws", "we", "wp")}
            vistos[i["key"]].update(w)
            hm = homologacao(i)
            if hm is None:
                hm = {c: (antes.get(i["key"]) or {}).get(c) for c in ("hi", "he")}
            vistos[i["key"]].update(hm)
    issues = sorted(vistos.values(), key=lambda r: int(r["k"].split("-")[1]))
    if len(issues) < MINIMO:
        sys.exit(f"Só {len(issues)} tickets lidos (mínimo {MINIMO}). Carga incompleta, data.json não foi alterado.")
    sem_cliente = sum(1 for r in issues if not r["c"])
    if sem_cliente > len(issues) * 0.5:
        sys.exit(f"{sem_cliente} de {len(issues)} tickets sem Cliente: o formato do conector mudou. data.json não foi alterado.")
    saida = {"generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "issues": issues}
    with open("data.json", "w", encoding="utf-8") as fp:
        json.dump(saida, fp, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(issues)} tickets gravados em data.json")
    if usados:
        print(f"{len(usados)} tickets com responsável vindo de responsaveis.json (o conector devolveu vazio).")
    if sem_hist:
        print(f"Aviso: {sem_hist} tickets vieram sem histórico de status (campo changelog). "
              "O tempo em andamento deles foi mantido da carga anterior.")


if __name__ == "__main__":
    main(sys.argv[1:])
