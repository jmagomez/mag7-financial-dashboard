# CLAUDE.md — manual operacional (fonte única do processo)

Dashboard "Magnificent 7" (AAPL MSFT NVDA GOOGL AMZN META TSLA). Ao vivo: https://jmagomez.github.io/mag7-financial-dashboard/ · branch `main`.
Público: analistas CFA / setor de tecnologia. Postura: especialista em finanças, crítico e rigoroso. Saída em **português**. Conteúdo informativo, **sem recomendação de investimento**.

## A regra que decide qualquer dúvida
**Nunca inventar número.** Sem fonte confiável e datada, mantenha o valor anterior ou use `n/d`. Fontes de segunda mão (ex.: Bloomberg citado por terceiros) devem ser declaradas como tal.

## Mapa de arquivos

| Arquivo | Papel |
|---|---|
| `data.json` | Dados **diários** (~16 KB): por empresa só `price`, `weight`, `marketCapB`, `cds`; em `meta`: `generated`, `marketSnapshot`, `totalMarketCapT`, `cdsRef`, `cdsAsOf`, `cdsLog` (últimos 6), `cdsNote`, `priceNote`, `dailyBrief`, `audit`, `catalysts`; mais `priceSource`. JSON compacto + `\n`. Escrito por `src/daily.py`. É o arquivo que dispara a Action de e-mail. |
| `fundamentals.json` | Dados **trimestrais/estáticos** (~20 KB): resultados, históricos, ratings, `derived`, notas metodológicas e fontes. Só muda na incorporação de um trimestre (ou revisão de consenso). Nunca é tocado pela rotina diária. |
| `history/snapshots.json` | Um snapshot por pregão (preços, marketCapB, CDS, `quality`, nota). `quality` = nível dos preços e idade dos CDS das Mag 7, gravado por `daily.py` desde o PR #33 (snapshots antigos não têm). |
| `history/email_log.json` | Trava de 1 e-mail/dia: `{"lastSent":"AAAA-MM-DD","note":"..."}`. **Gravado pela própria Action de envio** (commit `chore: trava de e-mail do dia [skip-email]`, por `github-actions[bot]`); a rotina diária só lê. |
| `glossary.json` | **Glossário único de siglas**: lido pelo dashboard (dicas + seção), pelo e-mail (rodapé) e por `validate.py`. |
| `src/common.py` | Constantes compartilhadas (TICKERS, NAMES, CDS_ALERT=100, R=0.40, CDS_LOG_KEEP=6), `pd5`, `glossary()` e `load_data()`/`merge()`, que juntam `data.json` + `fundamentals.json` no formato único usado por validador, e-mail e dashboard. |
| `src/daily.py` | Aplica o *delta* do dia a `data.json` + snapshot de forma determinística e roda `validate.py`. O market cap é preço × `derived.sharesOut` de `fundamentals.json` (recusa se faltar ticker, total ou data). Grava também `meta.provenance` (preços, market cap e peso `derived`, CDS por empresa; a âncora é a capa mais antiga de `sharesOut`). O validador avisa se essa âncora tiver mais de 90 dias, se as ações recalculadas (market cap ÷ preço) divergirem mais de 2% das reportadas, e bloqueia tier inválido ou `asOf` incoerente com `marketSnapshot`/`cdsAsOf`. Só escreve `data.json` e `history/snapshots.json`. |
| `src/validate.py` | Bloqueia o envio em erro; avisa em dado velho. Mesmas regras no CI. |
| `src/send_email.py` | E-mail executivo (Action `enviar-dashboard.yml`, disparada por push em `data.json`). |
| `src/reserva.py` | Edição automática para o dia em que a rotina não publica: fechamentos do Yahoo Finance + `daily.py`, sem pesquisa. Chamada por `rotina-reserva.yml`. |
| `web/` | Apresentação (Vite + TypeScript) + cálculos derivados; lê `data.json`, `fundamentals.json`, `history/snapshots.json`, `glossary.json`. Deploy: `pages.yml`. O `index.html` da raiz foi aposentado (commit `3acacf7`). |

## Rotina diária (dias úteis) — procedimento

1. **Ler estado**: `CLAUDE.md` (este arquivo), `data.json`, últimas entradas de `history/snapshots.json`, `history/email_log.json`. Data de hoje no fuso America/Sao_Paulo.
2. **Pesquisar** (cada número com fonte e data): fechamento do último pregão das 7 ações — comece por `https://stockanalysis.com/stocks/<ticker>/history/` (dados da S&P Global, 50 pregões por página, legível por `web_fetch`; conferiu com 260 de 294 preços já publicados, e o resto diferia de centavos, salvo Alphabet). Se vier com `stored copy` no cabeçalho ou com a linha do dia sem "At close", é cópia guardada durante o pregão: não use; abra `https://stockanalysis.com/stocks/<ticker>/`, que traz "At close: <data>, 4:00 PM" (em 29/12/2026 a cópia velha fez a rotina repetir o preço da Alphabet); CDS 5a (só cotações novas e confiáveis, com a data da cotação; procure primeiro em `https://thecapexreport.substack.com`, que publica a mediana diária dos negócios registrados na DTCC para Oracle, Meta, Alphabet, Amazon e Microsoft, com a mesma régua para todas; poucos negócios por dia, então cite a data); consenso/EBITDA, ratings, emissões de dívida; calendário de resultados (`meta.catalysts`); notícias relevantes ao crédito/IA.
3. **Montar `delta.json`** e rodar `python3 src/daily.py delta.json` (**sem `-I`**, senão o import de `common` falha). Chaves do delta:
   `tradeDate`, `today`, `prices` (7 tickers), `carried` (tickers cujo preço é o do pregão anterior por falta de fechamento: o painel mostra "—", não 0,00%), `flat` (preço igual ao anterior, conferido), `jump` (variação acima de 25% conferida; sem ele o script recusa), `cds` `{ticker:{bps,asOf}}` (apenas novas; se a fonte for outra que não a da cotação anterior, `newSource: true`, para o degrau não sair como variação do dia), `snapshotNote`, `cdsLog` (numeração "Nª checagem" automática; substitui entrada do mesmo dia), `dailyBrief` (com `alerts` opcional, ver passo 8), `audit`, `catalysts`, `cdsNote` (texto completo, opcional), `priceSource {label,url}`, `priceSourceShort`. Opcionais de proveniência: `priceTier` (`primary|secondary|derived`; padrão: o anterior, senão `secondary`) e `cds.<T>.tier` (vale só enquanto a cotação não muda). `sharesAnchor` foi aposentado (o script recusa): as ações vêm de `fundamentals.json`.
   O script recalcula: preço, `marketCapB = round(preço × derived.sharesOut[T].total ÷ 1000)` (ações reportadas na capa do último 10-Q/10-K; Alphabet e Meta com todas as classes ao preço da ação cotada), pesos (2 casas), `totalMarketCapT`, `marketSnapshot`, `generated`, `cdsRef/cdsAsOf`, o snapshot do dia, os "~N" de `cdsNote`, datas/total em `priceNote` e `priceSource` — mantém só os 6 últimos itens do `cdsLog` — e roda `validate.py`.
4. **Briefing** (`dailyBrief`): sempre nomear a empresa que passou de 100 bps de CDS; **escrever siglas por extenso na primeira menção** (o e-mail não tem as dicas do painel; siglas fora de `glossary.json` geram aviso — acrescente-as ao glossário).
   **Textos curtos**: `cdsNote` ≤ ~1.200 caracteres (níveis, datas, fontes principais; o histórico fica no `cdsLog` e nos snapshots), itens de `audit` ≤ ~400 caracteres, `cdsLog` uma linha de 1–3 frases por dia. Reescreva `cdsNote` quando mudarem datas/fontes (o script só sincroniza os níveis e a data "verificado em").
5. **Validar**: `python3 src/validate.py` com 0 erros **e** `python3 -m pytest -q` verde (rodar também o `ruff check src tests tools` se tocar código). Erro = não commitar `data.json` final; corrigir ou manter o valor anterior. Teste vermelho depois de gerar o `data.json` quase nunca é dado ruim: confira antes se o teste não está lendo o estado do dia (ver Armadilhas) e **relate** o caso em vez de commitar com o CI quebrado (07/12/2026: commit `d27dddd` deixou o CI vermelho porque o teste assumia nível de preços `secondary`).
6. **Commits** (ver "E-mail"), via MCP GitHub `create_or_update_file` (conteúdo **integral** do arquivo, exige o SHA do blob atual). `git push` e `push_files` não funcionam; `.github/workflows` não pode ser editado. Clone somente-leitura (`git clone`) funciona para trabalhar localmente.
7. **Verificar** os arquivos remotos contra os locais.
8. **Avisar o dono: o canal é o e-mail do dia**, que sai pela Action e não depende da sessão. `send_email.py` calcula os fatos novos (preço ±5%, CDS ±15% ou que cruzou 100 bps) e põe "🔴 NOVO ALERTA" no assunto; "⚠️ ALERTA" quer dizer só que o CDS acima de 100 bps persiste. **Mudança de rating e divulgação de resultado o script não enxerga**: declare em `dailyBrief.alerts` (até 4 frases de até 80 caracteres; só fato novo do dia; omita se não houver).
   Push é complemento opcional: se a sessão tiver a ferramenta PushNotification **e** houver fato novo, use-a. Se não tiver, siga em frente e não relate como falha.
   **Falha da rotina ou bloqueio de validação**: diga na mensagem final o que falhou e o que ficou por fazer. Se o e-mail do dia não sair, a rotina de reserva do GitHub publica uma edição automática (abaixo); se nem ela sair, o vigia do repositório `b3-derivatives-dashboard` (`scripts/vigia.py`) fica vermelho e o GitHub avisa por e-mail. Os dois existem porque de 26/10 a 31/12/2026 a rotina deixou de publicar em 9 de 49 dias úteis sem nenhum aviso.

Não incorporar novo trimestre na rotina diária (é a tarefa mensal/manual, abaixo).

**Primeira execução depois da Fase 3d**: o market cap passa de ações implícitas (âncora de 27/08/2026) para ações reportadas; cada empresa muda até ~0,5% e o total, ~−0,05% (22.785 → 22.775 bi). Cite isso uma vez em `snapshotNote` (degrau de método, não de preço) e na `priceNote` (o script já reescreve a frase do método).

## Rotina de reserva (GitHub)
Esta rotina roda no Claude porque pesquisa CDS, ratings e notícias e escreve o briefing; o GitHub sozinho só executa script. O `rotina-reserva.yml` cobre a falta dela: em dia útil, a partir das 9h40 de Brasília, se `email_log.lastSent` não é hoje, `src/reserva.py` publica os fechamentos, com o título "Edição automática, sem pesquisa", e envia o e-mail.
- **Não toca** em CDS, `cdsNote`, `cdsLog`, `audit` nem `catalysts`: nada que não foi verificado muda de data.
- **Diz quem coleta**: o `User-Agent` leva o nome e o endereço do repositório; o Yahoo responde 200 a ele (medido em 02/01/2027).
- **Para com erro** (e o GitHub avisa) se faltar uma das 7 ações, se o fechamento anterior do Yahoo diferir mais de 0,5% do publicado (desdobramento) ou se a variação passar de 25%. Nesses casos é preciso gente.
- **Rotina atrasada, com a edição automática já no ar**: faça o procedimento inteiro normalmente, com todos os commits em `[skip-email]` (o e-mail do dia já saiu). A edição com pesquisa substitui a automática no painel.
- **Testar**: *Actions → Rotina de reserva → Run workflow* com "Ensaio" marcado compara o Yahoo com os últimos 10 snapshots, sem gravar nem enviar.

## Novo trimestre (tarefa mensal/manual) — só `fundamentals.json`
**Gatilho**: as 7 empresas divulgaram o trimestre-alvo (releases/SEC). Antes disso, só o status mensal; nada é alterado.

**Em `fundamentals.json`** (mantenha os **nomes das chaves** como estão — `balanceQ2_2026` e `cloudSegmentsQ2_2026` são lidos assim pelo painel e pelo validador; renomear quebra a rotina):
1. `revHistory`/`niHistory` de cada empresa: acrescente o novo trimestre e remova o mais antigo (janela fixa de 10); em `meta.historyLabels` faça o mesmo (formato `Qn'AA`, ex.: `Q3'26`). O último ponto deve igualar `quarter.revenueB`/`quarter.netIncomeB` (±0,5).
2. Substitua o objeto `quarter` (period, revenueB, revGrowth, operatingIncomeB, netIncomeB, netMargin, epsDiluted, grossMargin, note) e atualize `meta.quarterLabel` (`Qn AAAA`, trimestre-calendário). Apple, Microsoft e Nvidia têm ano fiscal deslocado: alinhe pelo calendário.
   **Ano fiscal novo:** o objeto `annual` e as últimas posições de `fcfAnnual` e `capex` mudam juntos, copiados da demonstração da própria empresa (LPA **diluído**, não o básico). O validador confere `operatingCashFlowB − capex = fcfAnnual`; a Amazon publica FCF com CapEx líquido e só tem o piso conferido. Em 30/12/2026 havia sete números errados nesse bloco, digitado à mão no começo do projeto.
3. `derived`: balanço (caixa+títulos e dívida financiada), `cloudSegmentsQ2_2026`, `fcfTTM`, `ocfTTM`/`capexTTM`, `fwdPE`/`ebitdaImplB`/`fwdEPS`, `oneOffTTM` — **só com dado confirmado**; o que não for confirmado fica com o valor anterior e vai para o relatório como revisão manual. Itens não recorrentes (ganho/perda com participações, encargo jurídico/tributário) entram em `oneOffTTM`. **Formato v2 obrigatório:** `fcfTTM`, `fwdPE`, `ebitdaImplB`, `fwdEPS`, `oneOffTTM`, `ocfTTM`, `capexTTM` e `dividendPS` (dividendo trimestral × 4; `asOf` = data-ex) guardam, por empresa, `{value, asOf, tier, source:{label,url}}` (`asOf` = fim do período ou data do snapshot de preços; `tier` = `primary`, `secondary` ou `derived`; fonte https), e `balanceQ2_2026` guarda `{cash, debt, asOf, tier, source}`, mais `equityB` (ações de outras empresas dentro de `cash`) e `prefB` (preferenciais, que entram no EV) quando houver. `cash` = caixa + **todos** os títulos negociáveis do balanço, com a mesma regra nas 7. Ao atualizar, edite o `value` (ou `cash`/`debt`) e a `asOf`/fonte; nunca volte ao número solto: `python src/validate.py` e o leitor (`merge`, painel) recusam. Nomes dos blocos não mudam.
   **CapEx em 12 meses** (`ocfTTM`, `capexTTM`): atualize junto com o `fcfTTM`, na mesma data-base; CapEx = compras de imobilizado, bruto e positivo. O validador exige `ocfTTM − capexTTM + fcfAdjB = fcfTTM`; `fcfAdjB` existe só para diferença de definição do FCF publicado (hoje Amazon e Meta), nunca para forçar a conta a fechar.
   **Margem bruta em 12 meses** (`grossMarginTTM`, em %): atualize as 7 juntas, na data-base do `fcfTTM`, com o "Gross Margin" de `https://stockanalysis.com/stocks/<ticker>/statistics/` (lucro bruto ÷ receita, 12 meses), no mesmo formato v2. O validador recusa data-base diferente. Ele também confere que os 4 trimestres somam a receita anual nas empresas de ano-calendário.
   **P/E projetado** (`fwdPE`, `fwdEPS`): atualize as 7 juntas, na mesma data, com o "Forward PE" de `https://stockanalysis.com/stocks/<ticker>/statistics/`; `fwdEPS` = fechamento da data ÷ `fwdPE` (um teste confere). Compare com o consenso anual em `/forecast/`: o LPA implícito deve ficar entre o do ano fiscal corrente e o do seguinte. Se faltar uma empresa, mantenha as 7 como estão.
   Também `derived.sharesOut` (ações da capa do novo 10-Q/10-K, por classe quando houver; milhões; com `asOf`, `form` e `source` https). **Desde a Fase 3d é a base do market cap diário**: mudar este bloco muda os market caps do dia seguinte (≈ a variação de ações entre trimestres). Atualize-o assim que cada empresa divulgar o 10-Q/10-K; o validador avisa quando a capa mais antiga passa de 90 dias. O teste `tests/test_shares.py` cobra as 7 empresas, fonte https, data válida e classes somando o total.
   **WACC por empresa** (`derived.waccInputs`, base do DCF reverso; o método e as fontes estão no próprio bloco): atualize na tarefa mensal o juro de 10 anos do Tesouro (`rfPct`, `asOf`), o prêmio de risco da Damodaran (`erpPct`, `erpAsOf`) e, a cada ~4 meses, os betas de 5 anos (`betas.<T>.beta`/`asOf`) e, se o rating mudar, o spread; sempre com fonte https. O validador avisa com rf/ERP acima de 45 dias e betas acima de 120. Sem o bloco, o painel volta ao WACC único de `dcfAssumptions` (9%).
   **SBC e EV ajustado** (`derived.sbcTTM`, por empresa; `derived.evAdjust`, só quem tem os três itens confirmados): ao incorporar o trimestre, recalcule o SBC dos últimos 12 meses (linha de remuneração em ações do fluxo de caixa: ano fiscal + acumulado atual − acumulado do ano anterior, mesma janela do `fcfTTM`) e os arrendamentos operacionais e financeiros e a participação de não controladores do balanço do trimestre, sempre com a data e a fonte https (URL dos dados XBRL da SEC); a coluna `parts` de `sbcTTM` mostra a conta e um teste a confere com `valueB`. Item sem dado confirmado na data do balanço **não entra** (fica n/d): hoje Apple, Meta, Nvidia e Tesla ficam fora do EV ajustado (motivos em `evAdjustNote`). O validador avisa com dado de mais de 180 dias.
4. Quando um **ano fiscal** fecha: `annual`, `fcfAnnual`/`fcfLabels` e `capex`/`capexLabels`.
5. `data.json` (não é desta tarefa, mas conferir): marcar `done` nos `catalysts` já divulgados e revisar `meta.audit` (remover item resolvido, ex.: "Calendário"/"Itens não recorrentes").

**Textos fixos em `web/src/ui/`** (narrativa de trimestre, ex.: segNotes, qoeNotes, valNotes, rótulos "2T 2026"/"Q2 2026", "jun–jul/2026"): não são gerados dos dados. `validate.py` **avisa** quando esses arquivos citam no máximo um trimestre anterior ao `quarterLabel`. A tarefa automática **não** reescreve o código da UI: liste esses textos no relatório para revisão manual (o dashboard continua correto nos números, mas a narrativa fica defasada).

**Validar e publicar**: rode `python3 src/validate.py` num clone (sem `-I`) com 0 erros — o validador cobra `quarterLabel` × `historyLabels`, últimos pontos × `quarter` e tamanhos das séries. Commit de `fundamentals.json` com `[skip-email]`; depois **um** commit de `data.json` (`meta.generated` = hoje) **sem** a tag para disparar o e-mail, respeitando a trava de 1 por dia e a validação. Mudanças só em `fundamentals.json` não disparam a Action de e-mail (o gatilho é `data.json`).

## E-mail: exatamente um por dia
- Todo commit intermediário leva `[skip-email]` na mensagem. Só o **commit final de `data.json`** não leva a tag.
- Se `email_log.lastSent` já é hoje (America/Sao_Paulo), **todos** os commits levam `[skip-email]`.
- **Ordem obrigatória**: (1) snapshot, (2) demais arquivos, (3) `data.json` final (dispara a Action, que envia o e-mail e **ela mesma** commita `history/email_log.json` com `lastSent` de hoje). A rotina **não grava mais** `email_log.json`; depois do commit final, confira em `history/email_log.json` (ou nos commits) se o bot gravou a trava, e avise na mensagem final se não gravou (grave à mão com `[skip-email]` só nesse caso). `validate.py` dá **erro** se `data.json` avançar sem o snapshot correspondente, e se preços/market cap/CDS divergirem do snapshot do mesmo pregão.
- Rodapé de todo commit:
  `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` e `Claude-Session: <url da sessão>`.

## Invariantes (o validador cobra)
- Pesos somam ~100; soma dos caps ≈ total (±2); peso × total ≈ cap.
- CDS: bps a 5 anos, data em `meta.cdsAsOf` (aviso se > 30 dias); salto > 2× ou < 0,5× contra o pregão anterior é **erro** (se for real, `"jump": true` na cotação do delta), > 25% é aviso; `cdsNote` contém "~<cds>" de cada CDS das Mag 7.
- Preço com variação > 25% contra o pregão anterior é erro em `daily.py` e em `validate.py`, salvo se declarado em `jump`. Antes de declarar, conferir desdobramento ou dividendo em ações.
- `cdsLog` em ordem e sem data posterior a `generated`; snapshots ordenados e únicos por data.
- `quarterLabel` no formato `Qn AAAA` e igual ao último rótulo de `historyLabels`.
- PD 5a implícita: 1 − exp(−5·s/(1−R)), R = 0,40 (neutra ao risco; compara, não prevê).

## Armadilhas conhecidas
- **Meta, ação classe C (8-K de 18/11/2026).** A Meta vai distribuir 1 ação classe C por ação A ou B. O estatuto novo vale a partir de 19/01/2027; a data de pagamento não foi definida e a empresa se comprometeu a não emitir enquanto durar o processo (julgamento em 19/04/2027). No dia, o preço da classe A tende a cair perto da metade: some a classe C em `derived.sharesOut.META` (total e `classes`) e ajuste `fwdEPS` e `dividendPS` no mesmo PR, antes de rodar o delta com `jump`. A variação do dia e o histórico de preços também precisam de ajuste (o painel não ajusta por proventos).
- **Meta, preferenciais (8-K de 29/10/2026).** US$ 12,5 bi vendidos depois do balanço de 30/09. No balanço do 4T 2026, entram em `cash` e em `prefB` juntos; só um dos dois distorce o EV.
- MCP escreve arquivo inteiro: nunca retipar conteúdo de saída truncada; use `daily.py` e copie o arquivo gerado.
- O conteúdo enviado pelo MCP interpreta a sequência barra invertida + `u` + 4 dígitos hexadecimais como o caractere correspondente: para gravar o texto literal do escape do BOM (barra invertida, `uFEFF`) num arquivo, o envio direto não serve; use um clone local e confira com `cmp` depois.
- `merge()` aceita também o formato antigo (tudo em `data.json`), mas `daily.py` recusa esse formato.
- O CI roda em **pull request** e em push na `main`, não em push de rascunho numa branch (um PR feito em vários commits mandava e-mail de falha por etapa intermediária, 27/12/2026). Para testar uma branch antes do PR: *Actions → CI → Run workflow*. `validate.yml` (`validate.py` + dry-run do e-mail, em segundos) roda só na `main`, como alarme rápido dos commits de dado; no PR, o `ci.yml` já faz as mesmas checagens. Só a Action de e-mail tem filtro (`data.json`).
- `get_file_contents` de arquivos grandes salva em disco como JSON `[{type,text}]`.
- **Testes não podem depender do estado do dia.** Vários testes usam o `data.json` real como base e rodam `daily.apply`, que **preserva** o nível (`tier`) de preços e de cada cotação de CDS do dia anterior (`priceTier` omitido = mantém). Se a rotina declarar `priceTier: "derived"` (preços derivados de variações %) ou `primary`, um teste que assume `secondary` quebra o CI sem nenhum erro de dado (foi o caso de `d27dddd`, 07/12/2026). A fixture `base` de `tests/test_provenance.py` agora **remove** `meta.provenance` antes de rodar, e o teste `test_nivel_derived_dos_precos_persiste_sem_priceTier` cobre a persistência do nível `derived`. Regra para testes novos: declare o nível/data que o teste exige (`priceTier=...`, `cds.<T>.tier`) ou limpe a proveniência herdada; nunca assuma o valor gravado em `data.json`.
- A v2 não usa Chart.js (SVG próprio). O `index.html` antigo (Chart.js via CDN) só existe no histórico do git (commit `3acacf7`); `tools/golden_from_dashboard.py` o lê de lá e, no sandbox, simula o Chart.js (`page.route`).
- O workflow dispara por push em `data.json`; qualquer mudança de caminho/trigger exige edição manual de `.github/workflows` pelo dono.

## Comandos

Os mesmos quatro gates que o `ci.yml` cobra, na ordem em que ele os roda:

```bash
# Dados + Python
pip install -r requirements-dev.txt ruff
ruff check src tests tools
python src/validate.py            # data.json, fundamentals.json e snapshots
python -m pytest                  # schemas, invariantes, daily.py
python src/send_email.py --dry-run

# Web (TypeScript), dentro de web/
npm ci && npm run typecheck && npm test && npm run build

# E2E, dentro de web/e2e/ (serve o dist com vite preview)
npm ci && npx playwright install --with-deps chromium
npm test                          # 6 rotas x 2 temas no axe, teclado, ordenacao, CSV
npm run lighthouse                # desempenho e acessibilidade >= 95
```

O `ci.yml` executa `validate.py` e o dry-run do e-mail em todo PR. Rodar
`python src/validate.py` antes de abrir o PR evita a ida e volta.

## Workflows

| arquivo | o que faz | quando roda | escreve no repo |
|---|---|---|---|
| `ci.yml` | ruff, `validate.py`, `pytest`, dry-run do e-mail, web e e2e | push na `main`, pull request, manual | não (`contents: read`) |
| `validate.yml` | `validate.py` e dry-run do e-mail | push na `main`, manual | não (`contents: read`) |
| `enviar-dashboard.yml` | envia o e-mail e grava a trava do dia | push em `data.json`; manual | **sim** (`history/email_log.json`) |
| `pages.yml` | publica o painel | push em `web/`, `data.json`, `fundamentals.json`; manual | não (publica no Pages) |
| `rotina-reserva.yml` | edição automática e e-mail, só se o do dia não saiu | `40 12,14,16,18 * * 1-5`; manual (ensaio) | **sim** (`data.json`, snapshots, trava) |
| `sincronizar-convencoes.yml` | traz o `CONVENCOES-COMUNS.md` canônico | `17 8 * * 1`; manual | **sim** (via PR) |

A rotina diária e a mensal são tarefas agendadas do agente, não do GitHub. O
cron da reserva só age quando a diária falta; o resto do Actions reage ao push.
Push feito com o `GITHUB_TOKEN` não dispara workflow: por isso a reserva envia o
e-mail ela mesma e aciona o `pages.yml` por `gh workflow run`.

O gatilho do e-mail é o push em `data.json`, e só ele. É por isso que a ordem
dos commits importa (ver "E-mail: exatamente um por dia") e que mudanças só em
`fundamentals.json` não disparam envio. `enviar-dashboard.yml` é também quem
commita `history/email_log.json`: a rotina lê essa trava, não a escreve.

`ci.yml` e `validate.yml` não têm filtro de caminho; `tests/test_workflows.py`
recusa workflow que rode em push de qualquer branch.

## Prompts mínimos das tarefas agendadas
- Diária: "Siga o `CLAUDE.md` na raiz do repositório `jmagomez/mag7-financial-dashboard` (branch main). Use `src/daily.py` para a parte numérica."
- Mensal: "Siga a seção 'Novo trimestre' do `CLAUDE.md`; mexa só em `fundamentals.json`; sem as 7 divulgações, apenas o status mensal."

## Convenções comuns a todos os pipelines

@CONVENCOES-COMUNS.md

Esse arquivo é uma cópia sincronizada de
https://github.com/jmagomez/convencoes-claude. Não edite a cópia daqui: a
próxima sincronização a sobrescreve sem avisar. Mude a fonte, e o workflow
"Sincronizar convenções" traz a mudança de volta.
