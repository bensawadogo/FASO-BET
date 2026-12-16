# FasoBet

Prédictions de football (Next.js + Django + FastAPI + modèles ML).

## Tests

### Tests unitaires (ce que lance la CI)
Sans Postgres, sans modèles ML, sans réseau.

```bash
pnpm install && pnpm typecheck && pnpm test     # frontend (si la PR pnpm est fusionnée)
python -m pytest api/tests/ -m "not integration" # backend
# ou : make test-unit
```

### Tests d'intégration (sur ta machine)
Marqués `@pytest.mark.integration`. Ils ont besoin de la stack Docker complète :
Postgres, les modèles entraînés dans `ml/models/` (non versionnés) et les clés API
du `.env` (API-Football, TheOddsAPI…).

```bash
docker compose up -d
make test-integration
# = docker compose exec -e FASOBET_INTEGRATION=1 fastapi python -m pytest api/tests/ -m integration
```

`FASOBET_INTEGRATION=1` empêche `api/tests/conftest.py` de couper la connexion
Postgres (`TESTING`), pour que le pipeline écrive dans la vraie base de la stack.
