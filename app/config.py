import os
import secrets
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
# Load environment variables from .env file if present
load_dotenv(os.path.join(basedir, '.env'))

instance_dir = os.path.join(basedir, 'instance')
os.makedirs(instance_dir, exist_ok=True)


def _is_production():
    return (
        os.environ.get('FLASK_ENV', '').lower() == 'production'
        or bool(os.environ.get('RENDER'))
    )


def _resolve_secret_key():
    """Return SECRET_KEY from environment, or generate an ephemeral key in production."""
    env_key = (os.environ.get('SECRET_KEY') or '').strip()
    if env_key:
        return env_key
    if _is_production():
        return secrets.token_hex(32)
    return 'local-dev-session-key'


def _resolve_database_uri():
    """Resolve database URI from environment, normalizing Render postgres:// scheme."""
    raw_url = (os.environ.get('DATABASE_URL') or '').strip()
    if not raw_url:
        return f"sqlite:///{os.path.join(instance_dir, 'restaurant.db')}"
    if raw_url.startswith('postgres://'):
        return raw_url.replace('postgres://', 'postgresql://', 1)
    return raw_url


class Config:
    """Base application configuration."""
    SECRET_KEY = _resolve_secret_key()
    SQLALCHEMY_DATABASE_URI = _resolve_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {'pool_pre_ping': True, 'pool_recycle': 280}
        if not SQLALCHEMY_DATABASE_URI.startswith('sqlite')
        else {}
    )
    VISION_CAMERA_SOURCE = os.environ.get('VISION_CAMERA_SOURCE', 'simulation')
    DEBUG = os.environ.get('FLASK_DEBUG', 'False').lower() in ('true', '1', 't')
    IS_PRODUCTION = _is_production()



