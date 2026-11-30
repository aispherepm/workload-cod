#!/usr/bin/env python3
"""Monta o data.json do painel a partir dos resultados de busca do Jira salvos em arquivos JSON.

Uso: python3 scripts/montar_dados.py pagina1.json pagina2.json ...
Cada arquivo é a resposta de uma busca JQL do conector Atlassian. Grava data.json na pasta atual.

A frente de atuação ("fr") de cada ticket vem do responsável, pelo cadastro em frentes.json.
O relator ("rep") vem do campo reporter do Jira.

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


def horas(s):
    return round(s / 3600, 2) if isinstance(s, (int, float)) and s else None


def main(arquivos):
    vistos = {}
    frentes = carregar_frentes()
    for caminho in arquivos:
        with open(caminho, encoding="utf-8") as fp:
            lista = desembrulhar(json.load(fp))
        for i in lista:
            f = i["fields"]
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


if __name__ == "__main__":
    main(sys.argv[1:])
