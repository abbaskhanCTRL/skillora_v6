import uuid
from datetime import datetime, timezone, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, text
import structlog

from pydantic import BaseModel, Field
from app.core.config import settings
from app.core.database import get_db
from app.core.pii import secure_delete_file
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_raw_refresh_token,
    hash_token,
    compute_blind_index,
    generate_api_key,
)
from app.core.dependencies import get_current_user
from app.core.rate_limit import client_identity_key, rate_limiter
from app.models.models import (
    User,
    Tenant,
    AuditLog,
    RefreshTokenSession,
    ApiKey,
    Resume,
    CandidateSkill,
    CandidateProfile,
    Analysis,
    SkillGap,
    RoadmapItem,
    CareerOutcome,
    Notification,
    ConsentRecord,
    CandidateShare,
    SimulationScenario,
    CandidateProjectProgress,
    SkillAssessmentAttempt,
    ChatSession,
    ChatTurn,
    TailoredResume,
    AgentRun,
    RecruiterReviewNote,
    UserFeedback,
    EvidenceConflictDecision,
    SkillHistoryEvent,
    CareerMilestone,
    CareerPlan,
    MarketAlertEvent,
    MarketAlertSubscription,
    LearningResourceProgress,
    LearningResource,
    PortfolioArtifact,
    PassportShareLink,
    CopilotActionProposal,
    ExternalIntegrationToken,
    WebhookDelivery,
    WebhookEndpoint,
    ProductAnalyticsEvent,
)
from app.schemas.schemas import (
    ResponseEnvelope,
    AuthUserData,
    UserRegisterRequest,
    UserLoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
)

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

def _resolve_user_name(email: str, req_name: Optional[str] = None) -> str:
    if req_name:
        return req_name
    email_l = email.lower()
    if email_l == "demo@skillora.ai":
        return "Alex Morgan"
    if "admin" in email_l:
        return "Skillora Admin"
    return email_l.split("@")[0].replace(".", " ").title()

@router.post("/register", response_model=ResponseEnvelope[TokenResponse])
async def register(req: UserRegisterRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    rate_limiter.check(client_identity_key(request, "register"), limit=60, window_seconds=60, bucket_name="auth_register")
    if req.role and req.role.strip().lower() != "candidate":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is restricted to candidate accounts.",
        )

    email_clean = req.email.strip().lower()
    email_idx = compute_blind_index(email_clean)
    existing = await db.execute(
        text("SELECT id FROM lookup_user_for_auth(:idx)"),
        {"idx": email_idx}
    )
    if existing.fetchone():
        raise HTTPException(status_code=400, detail="Email already registered")

    # 1. Explicit primary keys upfront to maintain RLS consistency
    tenant_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    tenant = Tenant(id=tenant_id, name=req.tenant_name or "Personal Workspace")
    db.add(tenant)
    await db.flush()

    # 2. Set tenant context for user creation
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, false)"),
        {"tid": tenant_id}
    )

    # 3. Create user (always forced to 'candidate' server-side)
    user = User(
        id=user_id,
        tenant_id=tenant_id,
        email=email_clean,
        email_blind_index=email_idx,
        password_hash=hash_password(req.password),
        role="candidate",
        is_active=True,
    )
    db.add(user)
    await db.flush()

    # 4. Issue access token and rotating refresh token session
    access_token = create_access_token({"sub": user_id, "tenant_id": tenant_id, "role": user.role})
    raw_refresh = create_raw_refresh_token()
    family_id = str(uuid.uuid4())
    token_hash = hash_token(raw_refresh)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session = RefreshTokenSession(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        user_id=user_id,
        family_id=family_id,
        token_hash=token_hash,
        expires_at=expires_at,
        is_revoked=False,
    )
    db.add(session)

    audit = AuditLog(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        user_id=user_id,
        action="AUTH_REGISTER_SUCCESS",
        resource_type="user",
        resource_id=user_id,
    )
    db.add(audit)
    await db.commit()

    user_name = _resolve_user_name(user.email, req.name or req.full_name)
    user_obj = AuthUserData(
        id=user_id,
        email=user.email,
        name=user_name,
        full_name=user_name,
        role=user.role,
        tenant_id=tenant_id,
        is_active=True,
    )

    # Set cookies for browser session persistence
    response.set_cookie(
        key="skillora_refresh_token",
        value=raw_refresh,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key="skillora_access_token",
        value=access_token,
        httponly=False,
        samesite="lax",
        path="/",
    )

    token_data = TokenResponse(
        access_token=access_token,
        token=access_token,
        refresh_token=raw_refresh,
        user_id=user_id,
        tenant_id=tenant_id,
        role=user.role,
        user=user_obj,
    )
    token_data.data = token_data.model_dump()
    return ResponseEnvelope(data=token_data, meta={"action": "register"})

@router.post("/login", response_model=ResponseEnvelope[TokenResponse])
async def login(req: UserLoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    rate_limiter.check(client_identity_key(request, "login"), limit=60, window_seconds=60, bucket_name="auth_login")
    target_email = (req.email or req.username or "").strip().lower()
    if not target_email:
        raise HTTPException(status_code=400, detail="Email or username is required")

    email_idx = compute_blind_index(target_email)
    
    # Pre-Authentication Isolation via SECURITY DEFINER function lookup_user_for_auth
    res = await db.execute(
        text("SELECT id, tenant_id, password_hash, role, is_active FROM lookup_user_for_auth(:idx)"),
        {"idx": email_idx}
    )
    row = res.fetchone()

    valid_pwd = False
    if row:
        valid_pwd = verify_password(req.password, row[2])

    if not row or not valid_pwd:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id, tenant_id, pwd_hash, role, is_active = row[0], row[1], row[2], row[3], row[4]

    if not is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is deactivated"
        )

    # Establish tenant RLS boundary
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, false)"),
        {"tid": str(tenant_id)}
    )

    access_token = create_access_token({"sub": user_id, "tenant_id": tenant_id, "role": role})
    raw_refresh = create_raw_refresh_token()
    family_id = str(uuid.uuid4())
    token_hash = hash_token(raw_refresh)
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    session = RefreshTokenSession(
        tenant_id=tenant_id,
        user_id=user_id,
        family_id=family_id,
        token_hash=token_hash,
        expires_at=expires_at,
        is_revoked=False,
    )
    db.add(session)

    audit = AuditLog(
        tenant_id=tenant_id,
        user_id=user_id,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="user",
        resource_id=user_id,
    )
    db.add(audit)
    await db.commit()

    user_name = _resolve_user_name(target_email)
    user_obj = AuthUserData(
        id=user_id,
        email=target_email,
        name=user_name,
        full_name=user_name,
        role=role,
        tenant_id=tenant_id,
        is_active=is_active,
    )

    response.set_cookie(
        key="skillora_refresh_token",
        value=raw_refresh,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key="skillora_access_token",
        value=access_token,
        httponly=False,
        samesite="lax",
        path="/",
    )

    token_data = TokenResponse(
        access_token=access_token,
        token=access_token,
        refresh_token=raw_refresh,
        user_id=user_id,
        tenant_id=tenant_id,
        role=role,
        user=user_obj,
    )
    token_data.data = token_data.model_dump()
    return ResponseEnvelope(data=token_data, meta={"action": "login"})

async def _lookup_refresh_session(
    db: AsyncSession, token_hash: str
) -> Optional[RefreshTokenSession]:
    """Resolve a refresh session pre-auth via SECURITY DEFINER and bind tenant RLS context."""
    row = (
        await db.execute(
            text(
                "SELECT id, tenant_id FROM lookup_refresh_session_for_auth(:token_hash)"
            ),
            {"token_hash": token_hash},
        )
    ).fetchone()
    if not row:
        return None
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, false)"),
        {"tid": str(row[1])},
    )
    res = await db.execute(
        select(RefreshTokenSession).where(RefreshTokenSession.id == row[0])
    )
    return res.scalar_one_or_none()


@router.post("/refresh", response_model=ResponseEnvelope[TokenResponse])
async def refresh_tokens(
    response: Response,
    request: Request,
    req: Optional[RefreshTokenRequest] = None,
    db: AsyncSession = Depends(get_db)
):
    refresh_val = None
    if req and req.refresh_token:
        refresh_val = req.refresh_token.strip()
    elif "skillora_refresh_token" in request.cookies:
        refresh_val = (request.cookies.get("skillora_refresh_token") or "").strip()

    if not refresh_val:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No refresh token provided",
        )

    token_h = hash_token(refresh_val)
    session = await _lookup_refresh_session(db, token_h)

    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )

    now = datetime.now(timezone.utc)

    # REUSE DETECTION: Always revoke the session family if a rotated/revoked token is replayed
    if session.is_revoked:
        await db.execute(
            update(RefreshTokenSession)
            .where(RefreshTokenSession.family_id == session.family_id)
            .values(is_revoked=True)
        )
        audit = AuditLog(
            tenant_id=session.tenant_id,
            user_id=session.user_id,
            action="AUTH_REFRESH_TOKEN_REUSE_REVOCATION",
            resource_type="session_family",
            resource_id=session.family_id,
        )
        db.add(audit)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token reuse detected. All sessions in this lineage have been revoked."
        )

    expires_at = session.expires_at if session.expires_at.tzinfo else session.expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        session.is_revoked = True
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token expired"
        )

    session.is_revoked = True

    user_res = await db.execute(select(User).where(User.id == session.user_id))
    user = user_res.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer active"
        )

    new_raw_refresh = create_raw_refresh_token()
    new_token_hash = hash_token(new_raw_refresh)
    new_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    new_session = RefreshTokenSession(
        tenant_id=session.tenant_id,
        user_id=session.user_id,
        family_id=session.family_id,
        token_hash=new_token_hash,
        expires_at=new_expires_at,
        is_revoked=False,
    )
    db.add(new_session)

    new_access_token = create_access_token({
        "sub": user.id,
        "tenant_id": user.tenant_id,
        "role": user.role
    })

    audit = AuditLog(
        tenant_id=session.tenant_id,
        user_id=user.id,
        action="AUTH_TOKEN_ROTATED",
        resource_type="user",
        resource_id=user.id,
    )
    db.add(audit)
    await db.commit()

    user_name = _resolve_user_name(user.email)
    user_obj = AuthUserData(
        id=user.id,
        email=user.email,
        name=user_name,
        full_name=user_name,
        role=user.role,
        tenant_id=user.tenant_id,
        is_active=user.is_active,
    )

    response.set_cookie(
        key="skillora_refresh_token",
        value=new_raw_refresh,
        httponly=True,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key="skillora_access_token",
        value=new_access_token,
        httponly=False,
        samesite="lax",
        path="/",
    )

    token_data = TokenResponse(
        access_token=new_access_token,
        token=new_access_token,
        refresh_token=new_raw_refresh,
        user_id=user.id,
        tenant_id=user.tenant_id,
        role=user.role,
        user=user_obj,
    )
    token_data.data = token_data.model_dump()
    return ResponseEnvelope(data=token_data, meta={"action": "refresh"})

@router.post("/logout", response_model=ResponseEnvelope[dict])
async def logout(
    response: Response,
    request: Request,
    req: Optional[RefreshTokenRequest] = None,
    db: AsyncSession = Depends(get_db),
):
    response.delete_cookie("skillora_refresh_token", path="/")
    response.delete_cookie("skillora_access_token", path="/")

    refresh_val = (req.refresh_token if req else None) or request.cookies.get("skillora_refresh_token")
    if refresh_val:
        token_h = hash_token(refresh_val)
        session = await _lookup_refresh_session(db, token_h)
        if session:
            await db.execute(
                update(RefreshTokenSession)
                .where(RefreshTokenSession.family_id == session.family_id)
                .values(is_revoked=True)
            )
            await db.commit()

    return ResponseEnvelope(data={"message": "Logged out successfully"})

@router.post("/password-reset/request")
async def request_password_reset(payload: Optional[dict] = None):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Password reset email delivery is not configured in this deployment.",
    )

@router.post("/password-reset/confirm")
async def confirm_password_reset(payload: Optional[dict] = None):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Self-service password reset confirmation requires configured verification tokens.",
    )

@router.get("/oauth/{provider}/login")
async def oauth_login(provider: str):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"OAuth provider '{provider}' SSO is not configured on this server.",
    )

@router.post("/oauth/callback", response_model=ResponseEnvelope[TokenResponse])
async def oauth_callback(response: Response, payload: Optional[dict] = None):
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="OAuth SSO callback is disabled because external provider verification is not configured.",
    )

@router.get("/me", response_model=ResponseEnvelope[UserResponse])
async def get_me(user: User = Depends(get_current_user)):
    user_name = _resolve_user_name(user.email)
    user_data = UserResponse(
        id=user.id,
        email=user.email,
        name=user_name,
        tenant_id=user.tenant_id,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at or datetime.now(timezone.utc),
    )
    return ResponseEnvelope(data=user_data)

# --- API Keys Management (Section 1.7) ---
@router.post("/keys", response_model=ResponseEnvelope[ApiKeyResponse])
async def create_new_api_key(
    req: ApiKeyCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Generates an sk_ prefixed API key; plaintext secret returned once."""
    generated = generate_api_key()
    api_key = ApiKey(
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        name=req.name,
        prefix=generated["prefix"],
        key_digest=generated["key_digest"],
        scopes=req.scopes,
        rate_tier="standard",
        is_revoked=False,
    )
    db.add(api_key)

    audit = AuditLog(
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="API_KEY_CREATED",
        resource_type="api_key",
        resource_id=api_key.id,
    )
    db.add(audit)
    await db.flush()

    key_resp = ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        prefix=api_key.prefix,
        full_key=generated["full_key"],
        secret=generated["full_key"],
        scopes=api_key.scopes,
        created_at=api_key.created_at,
        last_used_at=None,
        is_revoked=api_key.is_revoked,
    )
    await db.commit()
    return ResponseEnvelope(data=key_resp, meta={"notice": "Store full_key securely; it will not be displayed again."})

@router.get("/keys", response_model=ResponseEnvelope[List[ApiKeyResponse]])
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(
        select(ApiKey).where(
            ApiKey.tenant_id == current_user.tenant_id,
            ApiKey.is_revoked == False
        )
    )
    keys = res.scalars().all()
    resp_list = [
        ApiKeyResponse(
            id=k.id,
            name=k.name,
            prefix=k.prefix,
            full_key=None,
            scopes=k.scopes,
            created_at=k.created_at,
            is_revoked=k.is_revoked,
        )
        for k in keys
    ]
    return ResponseEnvelope(data=resp_list)

@router.delete("/keys/{key_id}", response_model=ResponseEnvelope[dict])
async def revoke_api_key(
    key_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    res = await db.execute(
        select(ApiKey).where(ApiKey.id == key_id, ApiKey.tenant_id == current_user.tenant_id)
    )
    key_rec = res.scalar_one_or_none()
    if not key_rec:
        raise HTTPException(status_code=404, detail="API key not found")

    key_rec.is_revoked = True
    audit = AuditLog(
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="API_KEY_REVOKED",
        resource_type="api_key",
        resource_id=key_id,
    )
    db.add(audit)
    await db.commit()
    return ResponseEnvelope(data={"message": f"API key {key_id} revoked successfully"})


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: Optional[str] = None
    confirm_phrase: str = "DELETE"


@router.post("/change-password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(current_user.tenant_id)},
    )
    if not verify_password(req.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if req.current_password == req.new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must differ from current password",
        )

    current_user.password_hash = hash_password(req.new_password)
    await db.execute(
        update(RefreshTokenSession)
        .where(RefreshTokenSession.user_id == current_user.id, RefreshTokenSession.tenant_id == current_user.tenant_id)
        .values(is_revoked=True)
    )
    db.add(
        AuditLog(
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            action="PASSWORD_CHANGED",
            resource_type="user",
            resource_id=current_user.id,
        )
    )
    from app.services.notification_service import create_notification

    await create_notification(
        db,
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
        notification_type="security_update",
        title="Password Updated",
        message="Your account password was changed and existing refresh sessions were revoked.",
        resource_type="user",
        resource_id=current_user.id,
        dedup_key=f"pwd-changed:{current_user.id}:{int(datetime.now(timezone.utc).timestamp())}",
        metadata={"href": "/settings"},
    )
    await db.commit()
    return {"data": {"changed": True}, "changed": True, "message": "Password changed successfully"}


@router.delete("/me")
async def delete_my_account(
    response: Response,
    req: Optional[DeleteAccountRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Irreversible account deletion / PII erasure workflow:
    - Removes uploaded resume files from disk
    - Deletes owned career artifacts, consents, shares, notifications, API keys, refresh tokens
    - Scrubs User email, blind index, and password hash; marks deleted_at & inactive
    - Preserves immutable AuditLog trail
    """
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(current_user.tenant_id)},
    )
    if req and req.confirm_phrase.strip().upper() != "DELETE":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Confirmation phrase must be 'DELETE'",
        )

    now = datetime.now(timezone.utc)
    user_id = current_user.id
    tenant_id = current_user.tenant_id

    # Collect uploaded file paths to remove cleanly after commit
    resumes = (
        await db.execute(
            select(Resume).where(Resume.user_id == user_id, Resume.tenant_id == tenant_id)
        )
    ).scalars().all()
    file_paths = [r.file_path for r in resumes if r.file_path]

    analyses = (
        await db.execute(
            select(Analysis.id).where(Analysis.user_id == user_id, Analysis.tenant_id == tenant_id)
        )
    ).scalars().all()

    if analyses:
        await db.execute(RoadmapItem.__table__.delete().where(RoadmapItem.analysis_id.in_(analyses)))
        await db.execute(SkillGap.__table__.delete().where(SkillGap.analysis_id.in_(analyses)))
    await db.execute(SimulationScenario.__table__.delete().where(SimulationScenario.user_id == user_id))
    await db.execute(ChatTurn.__table__.delete().where(ChatTurn.user_id == user_id))
    await db.execute(ChatSession.__table__.delete().where(ChatSession.user_id == user_id))
    await db.execute(TailoredResume.__table__.delete().where(TailoredResume.user_id == user_id))
    await db.execute(SkillAssessmentAttempt.__table__.delete().where(SkillAssessmentAttempt.user_id == user_id))
    await db.execute(CandidateProjectProgress.__table__.delete().where(CandidateProjectProgress.user_id == user_id))
    await db.execute(AgentRun.__table__.delete().where(AgentRun.user_id == user_id))
    await db.execute(Analysis.__table__.delete().where(Analysis.user_id == user_id))
    await db.execute(CandidateSkill.__table__.delete().where(CandidateSkill.user_id == user_id))
    await db.execute(CareerOutcome.__table__.delete().where(CareerOutcome.user_id == user_id))
    await db.execute(Notification.__table__.delete().where(Notification.user_id == user_id))
    await db.execute(ConsentRecord.__table__.delete().where(ConsentRecord.user_id == user_id))
    await db.execute(RecruiterReviewNote.__table__.delete().where(RecruiterReviewNote.recruiter_user_id == user_id))
    await db.execute(CandidateShare.__table__.delete().where(CandidateShare.candidate_user_id == user_id))
    await db.execute(UserFeedback.__table__.delete().where(UserFeedback.user_id == user_id))
    await db.execute(EvidenceConflictDecision.__table__.delete().where(EvidenceConflictDecision.user_id == user_id))
    await db.execute(SkillHistoryEvent.__table__.delete().where(SkillHistoryEvent.user_id == user_id))
    await db.execute(CareerMilestone.__table__.delete().where(CareerMilestone.user_id == user_id))
    await db.execute(CareerPlan.__table__.delete().where(CareerPlan.user_id == user_id))
    await db.execute(MarketAlertEvent.__table__.delete().where(MarketAlertEvent.user_id == user_id))
    await db.execute(MarketAlertSubscription.__table__.delete().where(MarketAlertSubscription.user_id == user_id))
    await db.execute(LearningResourceProgress.__table__.delete().where(LearningResourceProgress.user_id == user_id))
    await db.execute(LearningResource.__table__.delete().where(LearningResource.user_id == user_id))
    await db.execute(PortfolioArtifact.__table__.delete().where(PortfolioArtifact.user_id == user_id))
    await db.execute(PassportShareLink.__table__.delete().where(PassportShareLink.user_id == user_id))
    await db.execute(CopilotActionProposal.__table__.delete().where(CopilotActionProposal.user_id == user_id))
    await db.execute(ExternalIntegrationToken.__table__.delete().where(ExternalIntegrationToken.user_id == user_id))
    await db.execute(WebhookDelivery.__table__.delete().where(WebhookDelivery.user_id == user_id))
    await db.execute(WebhookEndpoint.__table__.delete().where(WebhookEndpoint.user_id == user_id))
    await db.execute(ProductAnalyticsEvent.__table__.delete().where(ProductAnalyticsEvent.user_id == user_id))
    await db.execute(CandidateProfile.__table__.delete().where(CandidateProfile.user_id == user_id))
    await db.execute(Resume.__table__.delete().where(Resume.user_id == user_id))

    await db.execute(
        update(RefreshTokenSession)
        .where(RefreshTokenSession.user_id == user_id, RefreshTokenSession.tenant_id == tenant_id)
        .values(is_revoked=True)
    )
    await db.execute(
        update(ApiKey)
        .where(ApiKey.user_id == user_id, ApiKey.tenant_id == tenant_id)
        .values(is_revoked=True)
    )

    current_user.deletion_requested_at = current_user.deletion_requested_at or now
    current_user.deleted_at = now
    current_user.is_active = False
    current_user.email = f"deleted-{user_id}@redacted.local"
    current_user.email_blind_index = f"deleted:{uuid.uuid4().hex}"
    current_user.password_hash = hash_password(uuid.uuid4().hex + "!Deleted")

    db.add(
        AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action="ACCOUNT_DELETED",
            resource_type="user",
            resource_id=user_id,
        )
    )
    await db.commit()

    for path in file_paths:
        secure_delete_file(path)

    response.delete_cookie("skillora_access_token")
    response.delete_cookie("skillora_refresh_token")

    payload = {
        "deleted": True,
        "user_id": user_id,
        "deleted_at": now.isoformat(),
        "erased_files": len(file_paths),
    }
    return {"data": payload, **payload}
