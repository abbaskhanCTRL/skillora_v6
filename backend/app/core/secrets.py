import os
from abc import ABC, abstractmethod
from typing import Optional
import structlog
from app.core.config import settings

logger = structlog.get_logger(__name__)

class SecretsProvider(ABC):
    @abstractmethod
    def get_secret(self, key: str, default: Optional[str] = None) -> Optional[str]:
        pass

class EnvSecretsProvider(SecretsProvider):
    """
    Development-only secrets provider.
    Section 1.10: Marked 'development only'. Never use in production.
    """
    def __init__(self):
        logger.warning(
            "secrets_provider_insecure_mode",
            provider="EnvSecretsProvider",
            notice="Marked development only. Use VaultSecretsProvider in production."
        )

    def get_secret(self, key: str, default: Optional[str] = None) -> Optional[str]:
        return os.environ.get(key, default or getattr(settings, key, None))

class VaultSecretsProvider(SecretsProvider):
    """
    Production HashiCorp Vault secrets provider via hvac AppRole auth.
    Section 1.10: VaultSecretsProvider (hvac AppRole; production).
    """
    def __init__(self, vault_url: str = None, role_id: str = None, secret_id: str = None, mount_point: str = "secret"):
        import hvac
        self.vault_url = vault_url or os.environ.get("VAULT_ADDR", "http://127.0.0.1:8200")
        self.role_id = role_id or os.environ.get("VAULT_ROLE_ID")
        self.secret_id = secret_id or os.environ.get("VAULT_SECRET_ID")
        self.mount_point = mount_point
        self.client = hvac.Client(url=self.vault_url)
        self._authenticated = False

    def authenticate(self):
        if self.role_id and self.secret_id:
            self.client.auth.approle.login(role_id=self.role_id, secret_id=self.secret_id)
            self._authenticated = True
            logger.info("vault_authenticated_approle", url=self.vault_url)
        else:
            logger.warning("vault_missing_approle_credentials", url=self.vault_url)

    def get_secret(self, key: str, default: Optional[str] = None) -> Optional[str]:
        if not self._authenticated:
            try:
                self.authenticate()
            except Exception as exc:
                logger.error("vault_auth_failed", error=str(exc))
                return default
        try:
            read_response = self.client.secrets.kv.v2.read_secret_version(
                path="skillora",
                mount_point=self.mount_point
            )
            data = read_response.get("data", {}).get("data", {})
            return data.get(key, default)
        except Exception as exc:
            logger.error("vault_secret_read_failed", key=key, error=str(exc))
            return default

_provider: Optional[SecretsProvider] = None

def get_secrets_provider() -> SecretsProvider:
    global _provider
    if _provider is None:
        provider_type = os.environ.get("SECRETS_PROVIDER", "env").lower()
        if provider_type == "vault":
            _provider = VaultSecretsProvider()
        else:
            _provider = EnvSecretsProvider()
    return _provider

