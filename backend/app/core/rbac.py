from pathlib import Path
from typing import Callable
import casbin
from fastapi import Depends, HTTPException, status
from app.models.models import User
from app.core.dependencies import get_current_user

# Model and Policy paths in spec/
SPEC_DIR = Path(__file__).resolve().parent.parent.parent / "spec"
MODEL_PATH = str(SPEC_DIR / "rbac_model.conf")
POLICY_PATH = str(SPEC_DIR / "rbac_policy.csv")

_enforcer: casbin.Enforcer = None

def get_enforcer() -> casbin.Enforcer:
    global _enforcer
    if _enforcer is None:
        _enforcer = casbin.Enforcer(MODEL_PATH, POLICY_PATH)
    return _enforcer

def check_permission(role: str, resource: str, action: str) -> bool:
    """Evaluates whether the given role has permission to perform action on resource."""
    enforcer = get_enforcer()
    return bool(enforcer.enforce(role, resource, action))

def require_permission(resource: str, action: str) -> Callable:
    """FastAPI dependency factory enforcing Casbin RBAC."""
    async def permission_dependency(current_user: User = Depends(get_current_user)) -> User:
        allowed = check_permission(current_user.role, resource, action)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: role '{current_user.role}' lacks permission to '{action}' on resource '{resource}'"
            )
        return current_user
    return permission_dependency

