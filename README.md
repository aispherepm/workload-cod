# Workload COD | Deep

Painel de carga de trabalho do espaço **COD (Central de Operações Deep)** no Jira.

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `index.html` | O painel. Já traz um retrato dos dados embutido, então abre sozinho com dois cliques. |
| `data.json` | Dados do Jira. Quando existe ao lado do `index.html`, o painel usa este arquivo no lugar do retrato embutido. |
| `responsaveis.json` | Responsáveis informados à mão, por ticket, para os casos em que o Jira mostra o nome na tela mas o conector devolve o campo vazio. Só vale quando o Jira vem sem responsável. |
| `scripts/montar_dados.py` | Monta o `data.json` a partir das buscas do Jira feitas pela tarefa agendada. |
| `scripts/atualizar_jira.py` | Alternativa com token: baixa os tickets direto do Jira. |
| `.github/workflows/atualizar-dados.yml` | Rotina alternativa com token, desligada por padrão. |

## Atualização dos dados

O `data.json` é atualizado por uma tarefa agendada do Claude, que lê o COD no Jira, roda `scripts/montar_dados.py` e publica o arquivo novo aqui.

Existe também uma rotina alternativa em `.github/workflows/atualizar-dados.yml`, que roda no próprio GitHub com um token do Jira. Ela está desligada. Para usar, crie os segredos `JIRA_EMAIL` e `JIRA_API_TOKEN` em Settings > Secrets and variables > Actions e ative o agendamento no arquivo.

## Atenção ao acesso

O painel mostra nomes de clientes, de pessoas e títulos de tickets. Um site do GitHub Pages
é aberto para qualquer pessoa na internet, a não ser que a organização tenha o GitHub Enterprise Cloud
e o site seja publicado como privado. Confirme isso antes de divulgar o link.

## Fonte

O painel usa a fonte Inter, embutida no `index.html`. É uma fonte de licença livre (SIL Open Font License), feita para telas e tabelas, então pode ser publicada sem restrição.

## Regras de cálculo

- **Abertos**: tickets em Pendente, Em andamento, Aguardando PR, Homologação interna e Homologação externa. Epics ficam de fora.
- **Atrasados**: abertos com Data de entrega anterior a hoje.
- **Calendário**: as horas de cada ticket são divididas igualmente pelos dias úteis entre a Data de início e a Data de entrega. Se só houver uma das datas, o painel usa a estimativa para calcular a duração (8h por dia, com 40h por semana). Tickets com prazo vencido vão para a coluna Em atraso e tickets sem nenhuma data vão para Sem data.
- **Horas**: campo Estimativa original. Quando o ticket não tem estimativa, valem as horas úteis em andamento: da entrada em Em andamento até a ida para homologação ou conclusão, de segunda a sexta, das 9h às 18h, no máximo 8h por dia, incluindo o tempo em Aguardando PR. Esses valores aparecem com "~" nas tabelas. Dependem do histórico de status do Jira: a busca precisa trazer o campo `changelog`.
- **Validar horas**: tickets com esforço acima de 24 horas (3 dias), seja pela estimativa, seja pelo intervalo em andamento.
- **Espaço livre**: capacidade (horas por semana × semanas, ajustável na tela) menos as horas estimadas dos tickets em Pendente, Em andamento e Aguardando PR. Homologação entra na conta se a chave for marcada.

## Frente de atuação

A frente de atuação de cada ticket vem do responsável. O cadastro fica em `frentes.json` (pessoa, frente), montado a partir da planilha do time de tecnologia. Para incluir alguém ou mudar a frente de uma pessoa, edite esse arquivo: a próxima atualização automática já aplica. Quem não está no cadastro aparece como "Não informado".

## Datas de homologação e ordenação

Na aba Homologação, as colunas "Homol. interna" e "Homol. externa" mostram a data e a hora da última vez em que o ticket entrou em cada etapa, lidas do histórico de status do Jira (campos `hi` e `he` do `data.json`). Em todas as listas e tabelas, clicar no título de uma coluna ordena: o primeiro clique ordena, o segundo inverte e o terceiro volta à ordem original.
