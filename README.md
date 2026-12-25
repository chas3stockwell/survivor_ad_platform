# Survivor Ad Platform

Scene-aware streaming ad decisioning for a Survivor-style episode: **when** to trigger a break, **what pod duration** to allocate, and **how DSP bidders know when and what duration to bid**.

The platform scores every beat of an episode for narrative tension, churn risk, attention, and break fatigue. Protected moments — vote reveals, idol climaxes, challenge photo finishes, fire-making, torch snuffs — stay locked. When a break does fire, a sub-100ms auction packs 15s / 30s / 60s creatives into a 30–120s pod and publishes an OpenRTB 2.6-inspired bid request so bidders can price the moment.

Sample timelines are original Survivor-style narratives for demonstration. This project is not affiliated with CBS or Survivor.

## Architecture

```mermaid
flowchart LR
  UI[PM Command Center] --> API[FastAPI]
  API --> Timing[Break Timing and Pod Duration Engine]
  Timing --> Cues[SCTE-35 style candidate cues]
  Timing --> Lockouts[Protected-moment lockouts]
  Timing --> Policies[max_yield / balanced / viewer_first]
  Timing --> Auction[Sub-100ms Auction]
  Auction --> Retrieval[Retrieval and brand safety]
  Auction --> Score[Context scoring, freq caps, pacing]
  Auction --> Pack[Duration-aware knapsack packing]
  Pack --> BidReq[OpenRTB imp.video.poddur plus ext.survivor]
  BidReq --> DSPs[Simulated DSP bidders]
```

Request path:

1. Episode beats carry `narrative_tension`, `viewer_churn_risk`, `attention_index`, `cliffhanger_type`, `scene_context_tags`, and lockout flags.
2. The timing engine evaluates candidate cues, applies cooldown / fatigue / yield-vs-churn gates, and chooses `30/45/60/90/120s`.
3. The auction builds a bid request, retrieves eligible DSP creatives, scores them, and packs a competitive-separated pod.
4. The dashboard plays the episode, compares policies, and inspects every break.

## How bidders know when and what duration to bid

A bidder does not guess the Survivor clock. The ad server emits two contracts at break time:

**When.** A candidate cue is a SCTE-35-style splice opportunity at a beat boundary. The timing engine either triggers it or records a skip reason such as `Protected moment: Vote reveal`, `Cooldown active`, or `Churn penalty exceeded yield`.

**What duration.** The winning cue becomes an OpenRTB impression:

```json
{
  "imp": [{
    "video": {
      "poddur": 60,
      "minduration": 15,
      "maxduration": 60,
      "slotinpod": 0,
      "maxseq": 4
    },
    "bidfloor": 14.2
  }],
  "ext": {
    "survivor": {
      "episode_phase": "pre_tribal",
      "tension_score": 0.82,
      "cliffhanger_type": "alliance_fracture",
      "predicted_completion_rate": 0.91,
      "predicted_churn_risk": 0.28,
      "break_fatigue": 0.16,
      "brand_safety_tier": "standard",
      "scene_context_tags": ["strategy", "alliance", "whisper"],
      "recommended_durations_sec": [15, 30]
    }
  }
}
```

`imp.video.poddur` is the allocated pod length. `minduration` / `maxduration` bound legal creatives. `ext.survivor` tells the DSP *where* in the episode the pod sits: high-impact 30s/60s brand films bid up on pre-tribal suspense; 15s CPG bidders prefer high-frequency camp-life pods; sportsbook demand is excluded from vote-reveal inventory.

Duration policy of thumb used by the optimizer:

- High-attention cliffhangers (immunity photo finish, idol climax) → short 30s pods
- Natural camp / post-challenge transitions with lower churn → 90–120s pods
- `viewer_first` shortens pods and widens spacing; `max_yield` does the opposite

## Policies

| Policy | Intent |
| --- | --- |
| `max_yield` | More breaks, longer pods, lighter churn penalty |
| `balanced` | Default PM policy |
| `viewer_first` | Fewer, shorter pods, stricter fatigue and lockout buffers |
| `custom` | Override yield weight, churn penalty, max pod, min spacing, lockout strictness |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness |
| `GET` | `/ready` | Readiness (model warmup) |
| `GET` | `/api/v1/model` | Holdout calibration metrics |
| `GET` | `/docs` | OpenAPI |
| `GET` | `/` | Command-center UI |
| `GET` | `/api/v1/episodes` | Episode catalog |
| `GET` | `/api/v1/episodes/{episode_id}` | Beat-level timeline |
| `POST` | `/api/v1/simulate` | Run a policy on an episode |
| `POST` | `/api/v1/compare` | Compare the three named policies |
| `POST` | `/api/v1/auction/bid` | Live sub-100ms auction playground |
| `GET` | `/api/v1/bidders` | DSP profiles, caps, pacing, exclusions |

### Examples

```bash
curl -s http://localhost:8080/health

curl -s http://localhost:8080/api/v1/episodes

curl -s -X POST http://localhost:8080/api/v1/simulate \
  -H 'Content-Type: application/json' \
  -d '{"episode_id":"ep1-marooning","policy":"balanced"}'

curl -s -X POST http://localhost:8080/api/v1/compare \
  -H 'Content-Type: application/json' \
  -d '{"episode_id":"ep7-merge"}'

curl -s -X POST http://localhost:8080/api/v1/auction/bid \
  -H 'Content-Type: application/json' \
  -d '{
    "episode_id":"ep1-marooning",
    "episode_phase":"pre_tribal",
    "tension_score":0.84,
    "pod_duration":60,
    "attention_index":0.9
  }'
```

Episode IDs: `ep1-marooning`, `ep7-merge`, `ep13-finale`.

## Local run

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
```

Open [http://localhost:8080](http://localhost:8080) for the dashboard and [http://localhost:8080/docs](http://localhost:8080/docs) for OpenAPI.

```bash
ruff check app tests
pytest
python scripts/bench.py
```

## Docker

```bash
docker build -t survivor-ad-platform .
docker run --rm -p 8080:8080 -e PORT=8080 survivor-ad-platform
```

The image runs as a non-root user and honors `$PORT` (Cloud Run default `8080`).

## GCP Cloud Run

The deploy workflow (`.github/workflows/deploy-cloud-run.yml`) uses Workload Identity Federation and scales to zero.

Repository secrets:

- `GCP_PROJECT_ID`
- `GCP_WORKLOAD_IDENTITY_PROVIDER`
- `GCP_SERVICE_ACCOUNT`

Manual deploy:

```bash
gcloud run deploy survivor-ad-platform \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --min-instances 0 \
  --port 8080
```

## Project layout

```
app/
  main.py              FastAPI routes + static UI
  catalog.py           Episode timelines and DSP roster
  engine/timing.py     Break trigger + pod duration
  engine/auction.py    Retrieval, scoring, auction, telemetry
  engine/packing.py    Sparse knapsack pod packing + competitive separation
  engine/model.py      Calibrated completion/churn models + holdout metrics
  static/              Command-center UI
tests/                 pytest coverage for timing, packing, auction, API
```
