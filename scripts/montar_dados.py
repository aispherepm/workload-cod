#!/usr/bin/env python3
"""Monta o data.json do painel a partir dos resultados de busca do Jira salvos em arquivos JSON.

Uso: python3 scripts/montar_dados.py pagina1.json pagina2.json ...
Cada arquivo é a resposta de uma busca JQL (com a chave "issues"). Grava data.json na pasta atual.
"""
import datetime
import json
import sys

CLIENTE, FERRAMENTA, HEAD, INICIO = "customfield_10528", "customfield_10935", "customfield_10936", "customfield_10015"


def opcao(f, k):
    v = f.get(k)
    return v.get("value") if isinstance(v, dict) else None


def horas(s):
    return round(s / 3600, 2) if s else None


def main(arquivos):
    vistos = {}
    for caminho in arquivos:
        with open(caminho, encoding="utf-8") as fp:
            dados = json.load(fp)
        lista = dados.get("issues", [])
        if isinstance(lista, dict):  # formato novo do conector: {"issues": {"nodes": [...]}}
            lista = lista.get("nodes", [])
        for i in lista:
            f = i["fields"]
            vistos[i["key"]] = {
                "k": i["key"], "s": f.get("summary"), "st": f["status"]["name"], "t": f["issuetype"]["name"],
                "p": (f.get("priority") or {}).get("name"), "a": (f.get("assignee") or {}).get("displayName"),
                "due": f.get("duedate"), "start": f.get(INICIO),
                "est": horas(f.get("timeoriginalestimate")), "spent": horas(f.get("timespent")),
                "c": opcao(f, CLIENTE), "f": opcao(f, FERRAMENTA), "h": opcao(f, HEAD),
                "par": (f.get("parent") or {}).get("key"),
                "cr": (f.get("created") or "")[:10], "up": (f.get("updated") or "")[:10],
            }
    issues = sorted(vistos.values(), key=lambda r: int(r["k"].split("-")[1]))
    if len(issues) < 100:
        sys.exit(f"Só {len(issues)} tickets lidos. Carga incompleta, data.json não foi alterado.")
    saida = {"generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "issues": issues}
    with open("data.json", "w", encoding="utf-8") as fp:
        json.dump(saida, fp, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(issues)} tickets gravados em data.json")


if __name__ == "__main__":
    main(sys.argv[1:])
