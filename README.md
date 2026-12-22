# BioinfUW Community – boty Discord

| Bot | Prefiks | Co robi |
|---|---|---|
| **bdellovibrio** | `$` | roczniki (role, kanały, absolwenci, Onboarding, zmiana roku 1.09), słowo na dzień, wyzwiska (`$zglos_wyzwisko`, zatwierdza admin bota) |
| **bambi** | `@` | losowe wersy, `@quiz [n]` (zgadnij piosenkę po n wersach), `@ranking` |
| **szymon** | `&` | „Aha.” na spamie co ~33. wiadomość |
| **wanda** | `%` | `%plyny` (ukryte w `help`), pytania z materiałów |
| **myxococcus** | `!` | gry: status serwera Minecraft w nazwach kanałów, `!gracze`, czat Discord ↔ gra (przez API Crafty) |

`legacy/` – poprzednie wersje botów, do usunięcia po migracji.

## Struktura

```
common/            wspólne: BaseBot, config, uprawnienia, SQLite, komendy help/ping/kanaly/czatuj
bots/<bot>/
  main.py          start: python -m bots.<bot>.main
  config.yaml      ID kanałów/ról per środowisko (prod/test) – bez sekretów
  cogs/            funkcje bota
  assets/, seed/   pliki statyczne i dane startowe (importowane do SQLite przy pierwszym starcie)
deploy/k8s/        Deployment (+ PVC) dla klastra
scripts/dry_run.py podgląd planu roczników bez wykonywania
```

Sekret to tylko `DISCORD_TOKEN` (`bots/<bot>/.env` lokalnie, Secret w k8s). Środowisko wybiera `ENV`
(`test` domyślnie, `prod` w klastrze). Stan (słowa, wyzwiska, roczniki) leży w SQLite w `DATA_DIR`.

## Lokalnie

```bash
python3 -m venv venv && venv/bin/pip install -r requirements-dev.txt
cp .env.example bots/bdellovibrio/.env   # wpisz token
ENV=test venv/bin/python -m bots.bdellovibrio.main
venv/bin/ruff check . && venv/bin/pytest
```

## Roczniki (bdellovibrio, komendy admina)

- `$rocznik` – stan roczników.
- `$rocznik plan` – podgląd zmian: brakujące role, przejęcie ról z `cohorts.seed`, nazwy kanoniczne
  (`🦈2024-Lic`), prywatne kanały roczników, `member`/`BIBS`/`absolwent` dla ludzi, Onboarding. Nic się nie
  dzieje do kliknięcia **Wykonaj**.
- `$rocznik kanaly` – jednorazowa migracja dostępu: wpisy ról roczników na kanałach zamieniane na jeden
  wpis `member` / `BIBS` / `student-UW` (lista w `channel_access`).
- Co roku od 1 września bot sam wykonuje plan (dopiero po pierwszym ręcznym zatwierdzeniu) i loguje to
  na `cohorts.log_channel_id`.

Zasady: Lic 3 lata (emoji zwierzę), Mgr 2 lata (roślina), emoji wraca najwcześniej po 6 latach, rok = rok
rozpoczęcia studiów. Absolwent dostaje rolę `absolwent` po każdym zakończonym etapie.

## Pytania z materiałów (szymon, wanda; na razie tylko w `test`)

`pytanie` odpowiada wyłącznie z plików i zawsze z cytatem (Claude API, `ANTHROPIC_API_KEY`), `szukaj` działa bez API.
Materiały dodaje `scripts/dodaj_material.sh <bot> plik.pdf`; leżą na wolumenie bota, nigdy w repo (jest publiczne).
Limity dzienne: sekcja `materialy` w `config.yaml`.

## Wdrożenie

Push na `main` → CI (ruff, pytest) → obraz `ghcr.io/stangoleb/bioinf-community-discord-bot-<bot>:latest`
→ Keel w klastrze codziennie podmienia obraz. Pierwsze wdrożenie: `kubectl apply -f deploy/k8s/<bot>.yaml`.
