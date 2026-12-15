# Project Aura — VeloGrid no Porto-Norte

Equipa de 4 agentes (CrewAI) que decide quantos veículos a VeloGrid deve pôr na rua
contra a MetroMove, respeitando o teto municipal e o desconto de 15% acima de 750 veículos.

```
Researcher ──MarketBrief──▶ Quant ──QuantitativeStrategy──▶ Critic ──RiskAudit──▶ Managing Partner ──▶ memo .md
                         cournot_equilibrium_solver   regulatory_and_retaliation_simulator
                                                      best_regulated_fleet_finder
```

## Ficheiros

| Ficheiro | O que faz |
|---|---|
| `economics.py` | Matemática pura (Cournot, teto, desconto, melhor frota). Testada sem LLM. |
| `tools.py` | Ferramentas `@tool` que os agentes chamam (embrulham `economics.py`). |
| `schemas.py` | Contratos Pydantic entre agentes: `MarketBrief`, `QuantitativeStrategy`, `RiskAudit`. |
| `llm_config.py` | LLM a partir do `.env` (OpenAI, Gemini ou Ollama). |
| `crew_pipeline.py` | Os 4 agentes, as 4 tarefas e a execução. Grava tudo em `runs/`. |
| `compare_runs.py` | Tabela das execuções para o caderno de laboratório. |
| `guardrails.py` | Verifica os números do Quant e do Critic contra as ferramentas; se não baterem, a resposta é rejeitada e o agente repete. |
| `tests/` | Testes da matemática e dos guardrails. |

## Arrancar

```bash
cp /caminho/para/mas-agentic-lab/.env .env   # ou: cp .env.example .env e preencher
uv sync
uv run pytest
uv run crew_pipeline.py                     # Run A: sequencial, cenário base
```

## Experiências do guia

```bash
# Fase 3 — topologia
CREW_PROCESS=sequential   uv run crew_pipeline.py
CREW_PROCESS=hierarchical uv run crew_pipeline.py

# Fase 4 — choque (subsídio à MetroMove + teto de 1150), sem mudar prompts nem tools
AURA_SCENARIO=shock uv run crew_pipeline.py

# Extensão 1 — humano aprova o memo
HUMAN_REVIEW=1 uv run crew_pipeline.py

# Comparar tudo
uv run compare_runs.py
```

## Valores de referência (calculados pelas ferramentas)

| Cenário | q1 Cournot | q2 Cournot | Lucro VeloGrid (Cournot, com regras) | Melhor q1 com regras | Lucro |
|---|---|---|---|---|---|
| Base (c2=45, teto 1400) | 766,67 | 566,67 | 20 955,56 € (desconto ativo) | **750** | 29 375,00 € |
| Choque (c2=22, teto 1150) | 613,33 | 873,33 | teto ultrapassado (1486,67 > 1150) | **276,67** | 13 141,82 € |

Use esta tabela para verificar se os agentes acertaram:
- o Critic tem de encontrar o "cliff" dos 750 no cenário base;
- no choque, o Researcher tem de ler c2 = 22 e teto = 1150, e o Quant tem de mostrar q1 a descer e q2 a subir.

No choque, o teto aplica-se mantendo a frota da MetroMove fixa, como no simulador do guia.
Isto é uma hipótese forte e um bom ponto para o Critic e para a discussão.

## Guardrails

Na 1.ª execução do choque, o Critic respondeu **sem chamar nenhuma ferramenta**:
- inventou 13 166,18 € de lucro (o valor certo é 13 141,82 €);
- marcou um "cliff" que não existe nesse cenário.

Por isso, as tarefas do Quant e do Critic passaram a ter `guardrail=`. O Python recalcula cada número com `economics.py` e, se algum não bater (tolerância de 0,1%), a resposta é rejeitada. O agente repete com a lista de erros. As rejeições ficam em `metrics.json` e na coluna "rejeições Q/C" do `compare_runs.py`.

## Checklist (guia, 4.5.2)

- [ ] Corre com `uv run crew_pipeline.py`
- [ ] Todos os números vêm de `@tool` (ver os `Action:` no log verbose)
- [ ] ≥ 2 tarefas com `output_pydantic` (aqui são 3)
- [ ] O Critic identifica 750 vs. 766,67
- [ ] Ligação ao projeto final identificada
