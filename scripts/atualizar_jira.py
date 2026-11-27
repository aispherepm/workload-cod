#!/usr/bin/env python3
"""Baixa os tickets do espaço COD no Jira e grava data.json para o painel de workload.

Variáveis de ambiente obrigatórias:
  JIRA_EMAIL      e-mail da conta Atlassian usada para leitura
  JIRA_API_TOKEN  token de API criado em id.atlassian.com (Segurança > Tokens de API)
Opcionais:
  JIRA_SITE       padrão: https://deepcenter.atlassian.net
  JIRA_PROJECT    padrão: COD
"""
import base64
import datetime
import json
import os
import sys
import urllib.request

SITE = os.environ.get("JIRA_SITE", "https://deepcenter.atlassian.net").rstrip("/")
PROJECT = os.environ.get("JIRA_PROJECT", "COD")
EMAIL = os.environ["JIRA_EMAIL"]
TOKEN = os.environ["JIRA_API_TOKEN"]

CLIENTE = "customfield_10528"
FERRAMENTA = "customfield_10935"
HEAD = "customfield_10936"
INICIO = "customfield_10015"
FIELDS = ["summary", "status", "issuetype", "priority", "assignee", "duedate",
          "timeoriginalestimate", "timespent", CLIENTE, FERRAMENTA, HEAD, INICIO,
          "parent", "created", "updated"]

AUTH = base64.b64encode(f"{EMAIL}:{TOKEN}".encode()).decode()


def buscar(token=None):
    corpo = {"jql": f"project = {PROJECT} ORDER BY key ASC", "fields": FIELDS, "maxResults": 100}
    if token:
        corpo["nextPageToken"] = token
    req = urllib.request.Request(
        f"{SITE}/rest/api/3/search/jql",
        data=json.dumps(corpo).encode(),
        headers={"Authorization": f"Basic {AUTH}", "Content-Type": "application/json",
                 "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def opcao(campos, chave):
    v = campos.get(chave)
    return v.get("value") if isinstance(v, dict) else None


def horas(segundos):
    return round(segundos / 3600, 2) if segundos else None


def main():
    issues, token = [], None
    while True:
        pagina = buscar(token)
        for i in pagina.get("issues", []):
            f = i["fields"]
            issues.append({
                "k": i["key"],
                "s": f.get("summary"),
                "st": f["status"]["name"],
                "t": f["issuetype"]["name"],
                "p": (f.get("priority") or {}).get("name"),
                "a": (f.get("assignee") or {}).get("displayName"),
                "due": f.get("duedate"),
                "start": f.get(INICIO),
                "est": horas(f.get("timeoriginalestimate")),
                "spent": horas(f.get("timespent")),
                "c": opcao(f, CLIENTE),
                "f": opcao(f, FERRAMENTA),
                "h": opcao(f, HEAD),
                "par": (f.get("parent") or {}).get("key"),
                "cr": (f.get("created") or "")[:10],
                "up": (f.get("updated") or "")[:10],
            })
        token = pagina.get("nextPageToken")
        if not token or pagina.get("isLast"):
            break

    if not issues:
        sys.exit("Nenhum ticket retornado. Confira o token e a permissão de leitura no espaço COD.")

    saida = {"generatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "issues": issues}
    with open("data.json", "w", encoding="utf-8") as fp:
        json.dump(saida, fp, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(issues)} tickets gravados em data.json")


if __name__ == "__main__":
    main()
