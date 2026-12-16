import os
import django
import pytest
from datetime import datetime, timezone
from django.conf import settings
from django.core.management import call_command


# Variables d'environnement obligatoires avant import Django
os.environ.setdefault("DJANGO_SECRET_KEY", "test-key-insecure-do-not-use")
os.environ.setdefault("DJANGO_DEBUG", "True")
os.environ.setdefault("DATABASE_URL", "sqlite:///test_fasobet.db")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "True")
os.environ.setdefault("CELERY_TASK_EAGER_PROPAGATES", "True")
# make test-integration (FASOBET_INTEGRATION=1) : vraie base Postgres de la stack Docker
if os.environ.get("FASOBET_INTEGRATION") != "1":
    os.environ.setdefault("TESTING", "True")

# Désactiver Sentry en test
os.environ.setdefault("SENTRY_DSN", "")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "sportpred.settings")

# Configuration complète
test_settings = {
    'DATABASES': {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': 'test_fasobet.db',
        }
    },
    'INSTALLED_APPS': [
        'django.contrib.admin',
        'django.contrib.auth',
        'django.contrib.contenttypes',
        'django.contrib.sessions',
        'django.contrib.messages',
        'django.contrib.staticfiles',
        'rest_framework',
        'predictions',
        'api',
    ],
    'SECRET_KEY': 'test-key',
    'USE_TZ': True,
    'TIME_ZONE': 'Europe/Paris',
    'DEBUG': True,
    'ROOT_URLCONF': 'sportpred.urls',
    'CELERY_TASK_ALWAYS_EAGER': True,
    'CELERY_TASK_EAGER_PROPAGATES': True,
    'TESTING': True,
}

if not settings.configured:
    settings.configure(**test_settings)
    django.setup()

    # Important: ne pas appeler migrate avant fixtures multiples.
    # On le fera une seule fois au scope session.


@pytest.fixture(scope="session", autouse=True)
def django_migrate_once():
    """Base de test neuve à chaque session, migrée une seule fois."""
    from django.db import connections

    db_name = settings.DATABASES["default"]["NAME"]
    connections.close_all()
    if db_name and db_name not in (":memory:", "") and os.path.exists(db_name):
        os.remove(db_name)
    call_command("migrate", verbosity=0)
    yield
    connections.close_all()


@pytest.fixture
def mock_agent1_response():
    return {
        "verified_matches": [
            {
                "id": "match_test_001",
                "home": "Test FC",
                "away": "Sample United",
                "competition": "Test League",
                "date": "2025-12-25T20:00:00Z",
                "match_type": "club_official",
                "odds": {"home_win": 1.9, "draw": 3.2, "away_win": 3.8, "over_2_5": 1.7, "btts": 1.8},
                "odds_source": "Pinnacle",
                "odds_movement": "stable",
            }
        ],
        "collection_timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "success",
        "message": "1 match collecté"
    }


@pytest.fixture
def mock_prediction_response():
    return {
        "predictions": [
            {
                "match_id": "match_test_001",
                "home": "Test FC",
                "away": "Sample United",
                "competition": "Test League",
                "date": "2025-12-25T20:00:00Z",
                "market": "1X2",
                "selection": "HOME",
                "min_odds": 1.85,
                "confidence": 0.55,
                "risk": "FAIBLE",
                "signal": "value_bet",
                "value": 0.15,
                "consensus_pct": 55.0
            }
        ],
        "combos": [],
        "strategized_at": datetime.now(timezone.utc).isoformat()
    }


# Tables remplies par migrate : on les garde entre les tests.
_KEEP_TABLES = {"django_migrations", "django_content_type", "auth_permission"}


@pytest.fixture(autouse=True)
def flush_db():
    """Vide les tables de données après chaque test, sans toucher au schéma.

    L'ancienne version supprimait le fichier sqlite avant chaque test alors
    que la connexion restait ouverte sur le fichier migré : Django écrivait
    dans un fichier supprimé ("attempt to write a readonly database",
    "no such table"). Une transaction annulée ne convient pas non plus :
    certaines vues appellent close_old_connections(), qui ferme la connexion
    au milieu d'une transaction.
    """
    from django.db import connection

    yield
    connection.ensure_connection()
    tables = [t for t in connection.introspection.table_names() if t not in _KEEP_TABLES]
    with connection.cursor() as cursor:
        cursor.execute("PRAGMA foreign_keys = OFF")
        for table in tables:
            cursor.execute(f'DELETE FROM "{table}"')
        cursor.execute("PRAGMA foreign_keys = ON")
