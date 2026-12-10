# AtmoSync: Micro-Climate Arbitrage Analytics

A cold-chain analytics pipeline. It streams **synthetic** IoT telemetry from refrigerated containers, scores spoilage risk, estimates time-to-spoilage, and recommends rerouting a shipment to a better market before the cargo spoils.

> **All data is SYNTHETIC.** Telemetry comes from a simulator and commodity prices are generated mock values. Every result is a simulated output, not a real-world measurement, and the model has not been validated against real shipments. See `docs/assumptions_and_limitations.md`.

## What it does

1. A Python simulator generates telemetry (container ID, timestamp, temperature, humidity, vibration, location) for a fleet of containers, including door-open events, compressor failures and vibration shocks.
2. Events stream through **Apache Kafka**. Invalid messages go to a dead-letter topic.
3. A consumer validates, de-duplicates and loads events into **Snowflake** (raw layer). Mock commodity prices are loaded too.
4. **dbt Core** cleans the data and computes quality loss, spoilage risk, time-to-spoilage, and the spoilage-arbitrage recommendation (best alternative market, estimated financial benefit).
5. **Apache Superset** shows an executive dashboard: container health, at-risk shipments, price comparison and rerouting opportunities.
6. An alert service notifies on newly critical containers (console and `ALERT_LOG` always; Slack, email or a Kafka topic if you configure them).

## Architecture

```
Simulator --JSON--> Kafka (atmosync.telemetry) --> Consumer (validate, dedupe, DLQ)
                          |                                |
                    atmosync.telemetry.dlq          MERGE on event_id
                                                           v
 mock prices (CSV) ---------------------------> Snowflake ATMOSYNC
                                                 RAW -> STAGING -> INTERMEDIATE -> MARTS
                                                           |  (dbt Core)
                                      +--------------------+--------------------+
                                      v                                         v
                              Superset dashboard                     Alert service (polls MARTS)
```

## Technology stack

| Layer | Technology | Notes |
|---|---|---|
| Simulation | Python 3.11 | deterministic with a seed |
| Streaming | Apache Kafka 3.8.1 (KRaft, Docker) | Kafka UI on port 8080 |
| Warehouse | Snowflake | X-Small warehouse, resource monitor |
| Transformation | dbt Core 1.12 + dbt-snowflake | 11 models, 33 data tests, 1 unit test |
| Dashboard | Apache Superset 4.0.2 (Docker) | reads through a read-only role |
| Infrastructure | Docker Compose | Kafka, Kafka UI, Superset, Postgres |

## Prerequisites

- Windows 10/11 with PowerShell
- Docker Desktop (running)
- Python 3.11 (`py -3.11 --version`)
- A Snowflake account (the free trial is enough)

## Installation

All commands run in PowerShell from the project root.

### 1. Environment file

```powershell
copy .env.example .env
notepad .env
```

Fill in the blanks (see the configuration table below). Generate secrets with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(42))"
```

`.env` is in `.gitignore`. Never commit it and never paste its values into chat or documents.

### 2. Python environments

Two separate virtual environments: dbt's dependencies conflict with the consumer's.

`requirements.txt`:
```
python-dotenv
confluent-kafka==2.3.0
pydantic
snowflake-connector-python==3.12.4
requests
pytest
```

`requirements-dbt.txt`:
```
dbt-core
dbt-snowflake
snowflake-connector-python==3.12.4
```

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
deactivate

py -3.11 -m venv .venv-dbt
.venv-dbt\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dbt.txt
deactivate
```

Use `python -m pip`, not bare `pip`. The pinned versions matter on machines with Windows Application Control policies, which can block newer compiled wheels (see `docs/troubleshooting.md`).

### 3. Docker services

```powershell
docker compose up -d --build
docker compose ps
```

Expected: `atmosync-kafka` healthy, Kafka UI at http://localhost:8080, Superset at http://localhost:8088 (the compose file maps host port 8088; change it to `8089:8088` if 8088 is busy on your machine).

### 4. Snowflake objects

In Snowsight, open a SQL worksheet and **Run all** (not just the play button, which runs one statement) for each file in order:

1. `snowflake/01_setup.sql` (edit the username in the last GRANT line)
2. `snowflake/02_raw_tables.sql`
3. `snowflake/03_bi_role.sql` (read-only role for Superset; SQL in `docs/technical_documentation.md`, Appendix A)
4. `snowflake/04_alerts.sql`

Then fill `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD` in `.env`. `SNOWFLAKE_ACCOUNT` is the bare identifier such as `ORGNAME-ACCOUNTNAME`, with no `https://` and no `.snowflakecomputing.com`.

### 5. Reference data and connectivity

With `(.venv)` active:

```powershell
python -m scripts.check_snowflake
python -m scripts.generate_prices --days 90
python -m scripts.load_prices
```

Expected: `PASS connected ... role=ATMOSYNC_ROLE`, then `Loaded 4500 SYNTHETIC price rows`.

### 6. Run the whole pipeline

```powershell
.\scripts\run_pipeline.ps1                        # normal day
.\scripts\run_pipeline.ps1 -FaultMultiplier 3     # incident scenario
```

If script execution is blocked: `powershell -ExecutionPolicy Bypass -File .\scripts\run_pipeline.ps1`.

The script resets the synthetic demo data, simulates telemetry into Kafka, loads it into Snowflake, runs `dbt build`, verifies the results and sends alerts. It stops at the first failing step. **It deletes existing raw telemetry and alert tables first.**

### 7. Dashboard

Follow the Superset section of `docs/technical_documentation.md`: connect Superset to Snowflake with the read-only role, add six datasets, build the 14 charts and assemble the dashboard.

## Running modules individually

| Module | Command (venv) |
|---|---|
| Producer | `python -m simulator.producer --containers 10 --seed 7 --max-ticks 60 --interval 0.1 --fault-multiplier 1.5` (`.venv`) |
| Consumer | `python -m consumer.consumer --sink snowflake --idle-exit 15` (`.venv`) |
| dbt | `.\scripts\load_env.ps1`, then `python -m dbt.cli.main build --project-dir dbt\atmosync_dbt --profiles-dir dbt\atmosync_dbt` (`.venv-dbt`) |
| Alerts | `python -m alerts.alert_service --once` (add `--dry-run` to preview) (`.venv`) |
| Results | `python -m scripts.show_results` (`.venv`) |

Always run `python -m scripts.reset_telemetry` before a new producer run. The simulated clock starts at the current time on each run, so two runs for the same container IDs overlap in time and corrupt the per-trip calculations.

## Configuration (`.env`)

| Variable | Meaning | Default |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | broker address from the host | `localhost:9092` |
| `KAFKA_TOPIC_TELEMETRY`, `KAFKA_TOPIC_DLQ`, `KAFKA_TOPIC_ALERTS` | topic names | `atmosync.telemetry`, `.dlq`, `atmosync.alerts` |
| `KAFKA_CONSUMER_GROUP` | consumer group | `atmosync-snowflake-loader` |
| `SIM_NUM_CONTAINERS`, `SIM_INTERVAL_SECONDS`, `SIM_SEED`, `SIM_STEP_MINUTES`, `SIM_FAULT_MULTIPLIER` | simulator settings | 20, 5, 42, 5, 1.0 |
| `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD` | **you must fill** | none |
| `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA_RAW` | Snowflake context | `ATMOSYNC_ROLE`, `ATMOSYNC_WH`, `ATMOSYNC`, `RAW` |
| `SUPERSET_SECRET_KEY`, `SUPERSET_ADMIN_USER`, `SUPERSET_ADMIN_PASSWORD`, `SUPERSET_DB_PASSWORD` | **you must fill** (except the user) | none |
| `ALERT_SLACK_WEBHOOK_URL` | optional Slack incoming webhook | empty |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO` | optional email | empty |
| `ALERT_STATUSES`, `ALERT_RENOTIFY_MINUTES`, `ALERT_POLL_SECONDS`, `ALERT_PUBLISH_TO_KAFKA` | alert behaviour | `CRITICAL`, 120, 30, `false` |
| `LOG_LEVEL` | log verbosity | `INFO` |

## Tests

```powershell
python -m pytest tests/unit -v          # no Docker or Snowflake needed
python -m pytest tests -v               # includes integration tests (needs Docker and Snowflake)
python -m scripts.check_dashboard_data  # dashboard tables readable by the read-only role
python -m scripts.verify_pipeline --expected-rows 600 --containers 10
```

dbt tests and the unit test run as part of `dbt build`.

## Project structure

```
atmosync/
  .env.example  .gitignore  README.md  pytest.ini  docker-compose.yml
  requirements.txt  requirements-dbt.txt
  docker/superset/        Dockerfile, superset_config.py
  common/                 settings, logging, message model, reference data, Kafka and Snowflake helpers
  simulator/              container_sim.py, producer.py
  consumer/               consumer.py, processing.py, dedupe.py, sinks.py, snowflake_sink.py
  alerts/                 config.py, logic.py, notifiers.py, alert_service.py
  snowflake/              01_setup.sql, 02_raw_tables.sql, 03_bi_role.sql, 04_alerts.sql
  data/seed/              markets.csv, commodity_specs.csv, commodity_prices.csv (generated)
  dbt/atmosync_dbt/       models/{staging,intermediate,marts}, seeds, macros, tests
  scripts/                run_pipeline.ps1, verify_pipeline.py, reset_telemetry.py, show_results.py, ...
  tests/                  unit/, integration/
  docs/                   technical documentation, assumptions, troubleshooting, demo, report, viva
```

## Known limitations (short list)

- Synthetic data only; the spoilage and arbitrage models use documented assumptions that have not been validated against real shipments.
- The arbitrage estimate assumes a full load sells at the quoted price in any market (no demand limits), so figures are upper bounds.
- The simulator's clock is simulated, so runs for the same container IDs must not overlap (reset between runs).
- Slack and email delivery are implemented but untested until you supply your own credentials.

Full list: `docs/assumptions_and_limitations.md`. Problems: `docs/troubleshooting.md`.
