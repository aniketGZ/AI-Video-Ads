"""
API routes for saving user generations, organizing projects/folders, and user profile stats.
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from access import current_user, current_plan
from pricing import PLANS
import credits
import database

router = APIRouter(tags=["Saved Creatives & Projects"])


# ===========================================================================
# Pydantic Request Schemas
# ===========================================================================

class SaveCreativePayload(BaseModel):
    type: str  # 'image' | 'video'
    title: str
    prompt: str
    media_url: str
    aspect_ratio: Optional[str] = "9:16"
    model_params: Optional[Dict[str, Any]] = None
    tags: Optional[List[str]] = None
    reference_images: Optional[List[str]] = None
    folder_id: Optional[str] = None
    is_favorite: Optional[bool] = False


class FavoritePayload(BaseModel):
    id: str
    is_favorite: bool


class MoveCreativePayload(BaseModel):
    folder_id: Optional[str] = None


class ProjectPayload(BaseModel):
    name: str
    description: Optional[str] = ""
    color: Optional[str] = "#8d3624"
    icon: Optional[str] = "folder"


class UpdateProfilePayload(BaseModel):
    name: Optional[str] = None
    company: Optional[str] = None
    brand_url: Optional[str] = None


# ===========================================================================
# Project / Folder Endpoints
# ===========================================================================

@router.get("/api/projects")
async def get_projects(user: Optional[Dict[str, Any]] = Depends(current_user)):
    """List all projects/folders for current user."""
    projects = await database.list_projects(user)
    return {"status": "ok", "projects": projects, "count": len(projects)}


@router.post("/api/projects")
async def create_new_project(payload: ProjectPayload, user: Optional[Dict[str, Any]] = Depends(current_user)):
    """Create a new project folder."""
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="Project name is required")
    record = await database.create_project(user, payload.model_dump())
    return {"status": "ok", "project": record}


@router.patch("/api/projects/{project_id}")
async def update_existing_project(
    project_id: str,
    payload: ProjectPayload,
    user: Optional[Dict[str, Any]] = Depends(current_user),
):
    """Update project name, description, color, or icon."""
    updated = await database.update_project(user, project_id, payload.model_dump())
    if not updated:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"status": "ok", "project": updated}


@router.delete("/api/projects/{project_id}")
async def remove_project(project_id: str, user: Optional[Dict[str, Any]] = Depends(current_user)):
    """Delete a project folder and unassign its items."""
    success = await database.delete_project(user, project_id)
    return {"status": "ok" if success else "error"}


# ===========================================================================
# Saved Creatives Endpoints
# ===========================================================================

@router.post("/api/saved/create")
async def create_saved_item(payload: SaveCreativePayload, user: Optional[Dict[str, Any]] = Depends(current_user)):
    """Save an ad creative, prompt, uploaded references, and folder metadata."""
    record = await database.save_creative(user, payload.model_dump())
    return {"status": "ok", "creative": record}


@router.get("/api/saved/list")
async def get_saved_items(
    type: Optional[str] = None,
    favorites: Optional[bool] = False,
    folder_id: Optional[str] = None,
    q: Optional[str] = None,
    user: Optional[Dict[str, Any]] = Depends(current_user),
):
    """Retrieve saved creatives and prompts filtered by type, folder, favorites, or search query."""
    items = await database.list_saved_creatives(
        user,
        media_type=type,
        only_favorites=bool(favorites),
        folder_id=folder_id,
        search=q,
    )
    return {"status": "ok", "creatives": items, "count": len(items)}


@router.post("/api/saved/{cid}/move")
async def move_creative_folder(
    cid: str,
    payload: MoveCreativePayload,
    user: Optional[Dict[str, Any]] = Depends(current_user),
):
    """Move a creative into a project folder or unassign it."""
    success = await database.move_creative_to_project(user, cid, payload.folder_id)
    return {"status": "ok" if success else "error"}


@router.post("/api/saved/favorite")
async def set_favorite(payload: FavoritePayload, user: Optional[Dict[str, Any]] = Depends(current_user)):
    """Toggle favorite on a saved creative."""
    success = await database.toggle_favorite(user, payload.id, payload.is_favorite)
    return {"status": "ok" if success else "error"}


@router.delete("/api/saved/{cid}")
async def remove_saved_item(cid: str, user: Optional[Dict[str, Any]] = Depends(current_user)):
    """Delete a saved creative from the user's collection."""
    success = await database.delete_creative(user, cid)
    return {"status": "ok" if success else "error"}


# ===========================================================================
# User Profile & Stats Endpoints
# ===========================================================================

@router.get("/api/user/profile")
async def get_user_profile_data(
    user: Optional[Dict[str, Any]] = Depends(current_user),
    plan: str = Depends(current_plan),
):
    """Get complete user profile, membership tier, real credit ledger balance, and recent transactions."""
    profile = await credits.ensure_user_profile(user, plan)
    stats = await database.get_user_stats(user)
    recent_tx = await credits.list_credit_transactions(user, plan, limit=20)
    plan_info = PLANS.get(profile["plan"], PLANS["free"])

    is_admin_or_top = bool(
        profile["plan"] == "enterprise"
        or (user and ((user.get("email") or "").strip().lower() == "aniket@growthz.ai" or user.get("is_admin")))
    )

    user_data = {
        "id": profile["id"],
        "email": profile["email"],
        "name": profile["display_name"],
        "company": profile.get("company", ""),
        "brand_url": profile.get("brand_url", ""),
        "avatar_url": profile.get("avatar_url", ""),
        "plan": profile["plan"],
        "plan_label": "Enterprise (Max Access)" if is_admin_or_top else plan_info.get("label", profile["plan"].title()),
        "is_authenticated": bool(user),
        "is_admin": is_admin_or_top,
        "created_at": profile.get("created_at"),
    }

    return {
        "status": "ok",
        "user": user_data,
        "stats": stats,
        "credits": {
            "total": int(profile["credits_total"]),
            "used": int(profile["credits_used"]),
            "remaining": int(profile["credits_remaining"]),
        },
        "transactions": recent_tx,
    }


@router.patch("/api/user/profile")
@router.post("/api/user/profile")
async def update_user_profile_data(
    payload: UpdateProfilePayload,
    user: Optional[Dict[str, Any]] = Depends(current_user),
    plan: str = Depends(current_plan),
):
    """Update display name, company, and brand URL in the database (and Supabase Auth metadata if configured)."""
    updated = await credits.update_user_profile_fields(
        user,
        plan,
        display_name=payload.name,
        company=payload.company,
        brand_url=payload.brand_url,
    )
    return {
        "status": "ok",
        "user": {
            "id": updated["id"],
            "email": updated["email"],
            "name": updated["display_name"],
            "company": updated.get("company", ""),
            "brand_url": updated.get("brand_url", ""),
            "plan": updated["plan"],
        },
    }


@router.get("/api/export/creatives.csv")
async def export_creatives_csv(
    user: Optional[Dict[str, Any]] = Depends(current_user),
    plan: str = Depends(current_plan),
):
    """Download the user's generated creatives as a CSV spreadsheet."""
    items = await database.list_saved_creatives(user, limit=5000)
    flat_rows = []
    for it in items:
        mp = it.get("model_params") or {}
        flat_rows.append({
            "id": it.get("id", ""),
            "type": it.get("type", ""),
            "title": it.get("title", ""),
            "aspect_ratio": it.get("aspect_ratio", ""),
            "model": mp.get("model", ""),
            "resolution": mp.get("resolution", ""),
            "prompt": it.get("prompt", ""),
            "media_url": it.get("media_url", ""),
            "folder_id": it.get("folder_id", ""),
            "is_favorite": it.get("is_favorite", False),
            "created_at": it.get("created_at", ""),
        })
    cols = ["id", "type", "title", "aspect_ratio", "model", "resolution", "prompt", "media_url", "folder_id", "is_favorite", "created_at"]
    csv_body = credits.rows_to_csv(flat_rows, cols)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ad_studio_generations.csv"'},
    )


@router.get("/api/export/credits.csv")
async def export_credits_csv(
    user: Optional[Dict[str, Any]] = Depends(current_user),
    plan: str = Depends(current_plan),
):
    """Download the credit transaction ledger as CSV."""
    is_admin = bool(user and (user.get("is_admin") or (user.get("email") or "").strip().lower() == "aniket@growthz.ai"))
    txs = await credits.list_credit_transactions(user, plan, limit=5000, all_users=is_admin)
    cols = ["id", "user_email", "action", "amount", "balance_after", "status", "model", "reference_id", "notes", "created_at"]
    csv_body = credits.rows_to_csv(txs, cols)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ad_studio_credits_ledger.csv"'},
    )


@router.get("/api/export/users.csv")
async def export_users_csv(
    user: Optional[Dict[str, Any]] = Depends(current_user),
    plan: str = Depends(current_plan),
):
    """Download user profiles & credit balances as CSV (all users for admin, own row otherwise)."""
    rows = await credits.list_user_profiles(user, plan)
    cols = [
        "id", "email", "display_name", "company", "brand_url", "plan",
        "credits_total", "credits_used", "credits_remaining",
        "total_images", "total_videos", "created_at", "last_seen_at",
    ]
    csv_body = credits.rows_to_csv(rows, cols)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="ad_studio_users.csv"'},
    )
