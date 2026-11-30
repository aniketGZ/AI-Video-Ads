"""
Credit ledger, user profile persistence, and CSV export helpers for AI Ad Studio.

Uses pricing.py as the single source of truth for plan allowances and per-action credit costs.
Persists to local SQLite (database.DB_PATH) and syncs asynchronously to Supabase PostgreSQL
when SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY/ANON_KEY are configured.
"""

import csv
import io
import logging
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException

import database
from pricing import PLANS

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _user_identity(user: Optional[Dict[str, Any]], plan: str) -> Dict[str, str]:
    if user and (user.get("id") or user.get("email")):
        uid = str(user.get("id") or "").strip() or str(user.get("email")).strip().lower()
        email = str(user.get("email") or "guest@local").strip().lower()
        meta = user.get("user_metadata") or {}
        name = str(meta.get("name") or meta.get("full_name") or email.split("@")[0]).strip()
        avatar = str(meta.get("avatar_url") or meta.get("picture") or "").strip()
        is_admin = bool(user.get("is_admin") or email == "aniket@growthz.ai")
        return {
            "id": uid,
            "email": email,
            "display_name": name,
            "avatar_url": avatar,
            "is_admin": "1" if is_admin else "0",
            "plan": "enterprise" if is_admin else (plan if plan in PLANS else "free"),
        }
    eff_plan = plan if plan in PLANS else "free"
    return {
        "id": "guest",
        "email": "guest@local",
        "display_name": "Guest Creator",
        "avatar_url": "",
        "is_admin": "0",
        "plan": eff_plan,
    }


async def _supabase_upsert_profile(record: Dict[str, Any]) -> None:
    if not database._is_supabase_ready():
        return
    try:
        url = f"{database._get_supabase_url()}/rest/v1/user_profiles"
        headers = {
            "apikey": database._get_supabase_key(),
            "Authorization": f"Bearer {database._get_supabase_key()}",
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        }
        async with httpx.AsyncClient(timeout=6.0) as client:
            await client.post(url, headers=headers, json=record)
    except Exception as e:
        logger.warning(f"Supabase user_profiles sync failed: {e}")


async def _supabase_insert_tx(tx: Dict[str, Any]) -> None:
    if not database._is_supabase_ready():
        return
    try:
        url = f"{database._get_supabase_url()}/rest/v1/credit_transactions"
        headers = {
            "apikey": database._get_supabase_key(),
            "Authorization": f"Bearer {database._get_supabase_key()}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        }
        async with httpx.AsyncClient(timeout=6.0) as client:
            await client.post(url, headers=headers, json=tx)
    except Exception as e:
        logger.warning(f"Supabase credit_transactions insert failed: {e}")


async def ensure_user_profile(user: Optional[Dict[str, Any]], plan: str) -> Dict[str, Any]:
    """Ensure a user_profiles row exists and return it with synced generation counts."""
    database.init_db()
    ident = _user_identity(user, plan)
    now = _now_iso()
    plan_credits = int(PLANS.get(ident["plan"], PLANS["free"])["credits"])

    with sqlite3.connect(database.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM user_profiles WHERE id = ? OR LOWER(email) = ?",
            (ident["id"], ident["email"]),
        )
        row = cur.fetchone()

        # Real generation counts from saved_creatives
        cur.execute(
            """
            SELECT
                SUM(CASE WHEN type = 'image' THEN 1 ELSE 0 END) AS img_cnt,
                SUM(CASE WHEN type = 'video' THEN 1 ELSE 0 END) AS vid_cnt
            FROM saved_creatives
            WHERE user_id = ? OR LOWER(user_email) = ?
            """,
            (ident["id"], ident["email"]),
        )
        cnt_row = cur.fetchone()
        img_cnt = int((cnt_row["img_cnt"] if cnt_row else 0) or 0)
        vid_cnt = int((cnt_row["vid_cnt"] if cnt_row else 0) or 0)

        if row is None:
            record = {
                "id": ident["id"],
                "email": ident["email"],
                "display_name": ident["display_name"],
                "company": "",
                "brand_url": "",
                "avatar_url": ident["avatar_url"],
                "plan": ident["plan"],
                "credits_total": plan_credits,
                "credits_used": 0,
                "credits_remaining": plan_credits,
                "total_images": img_cnt,
                "total_videos": vid_cnt,
                "created_at": now,
                "updated_at": now,
                "last_seen_at": now,
            }
            cur.execute(
                """
                INSERT INTO user_profiles
                    (id, email, display_name, company, brand_url, avatar_url, plan,
                     credits_total, credits_used, credits_remaining, total_images, total_videos,
                     created_at, updated_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["id"], record["email"], record["display_name"], record["company"],
                    record["brand_url"], record["avatar_url"], record["plan"],
                    record["credits_total"], record["credits_used"], record["credits_remaining"],
                    record["total_images"], record["total_videos"],
                    record["created_at"], record["updated_at"], record["last_seen_at"],
                ),
            )
            tx_id = str(uuid.uuid4())
            tx = {
                "id": tx_id,
                "user_id": record["id"],
                "user_email": record["email"],
                "action": "plan_grant",
                "amount": plan_credits,
                "balance_after": plan_credits,
                "status": "confirmed",
                "model": "",
                "reference_id": ident["plan"],
                "notes": f"Initial {PLANS[ident['plan']]['label']} plan credit grant",
                "created_at": now,
            }
            cur.execute(
                """
                INSERT INTO credit_transactions
                    (id, user_id, user_email, action, amount, balance_after, status, model, reference_id, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tx["id"], tx["user_id"], tx["user_email"], tx["action"], tx["amount"],
                    tx["balance_after"], tx["status"], tx["model"], tx["reference_id"],
                    tx["notes"], tx["created_at"],
                ),
            )
            conn.commit()
            await _supabase_upsert_profile(record)
            await _supabase_insert_tx(tx)
            return record

        # Existing profile: sync plan upgrades & generation counts
        record = dict(row)
        new_total = max(int(record["credits_total"]), plan_credits) if ident["plan"] != "free" else int(record["credits_total"])
        new_remaining = int(record["credits_remaining"])
        if new_total > int(record["credits_total"]):
            new_remaining += new_total - int(record["credits_total"])

        cur.execute(
            """
            UPDATE user_profiles
            SET plan = ?, credits_total = ?, credits_remaining = ?,
                total_images = ?, total_videos = ?, last_seen_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (ident["plan"], new_total, new_remaining, img_cnt, vid_cnt, now, now, record["id"]),
        )
        conn.commit()
        record.update({
            "plan": ident["plan"],
            "credits_total": new_total,
            "credits_remaining": new_remaining,
            "total_images": img_cnt,
            "total_videos": vid_cnt,
            "last_seen_at": now,
            "updated_at": now,
        })
        return record


async def update_user_profile_fields(
    user: Optional[Dict[str, Any]],
    plan: str,
    *,
    display_name: Optional[str] = None,
    company: Optional[str] = None,
    brand_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Update editable profile fields in SQLite and Supabase."""
    profile = await ensure_user_profile(user, plan)
    now = _now_iso()
    new_name = profile["display_name"] if display_name is None else display_name.strip()[:80]
    new_company = profile.get("company", "") if company is None else company.strip()[:100]
    new_url = profile.get("brand_url", "") if brand_url is None else brand_url.strip()[:250]

    with sqlite3.connect(database.DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE user_profiles
            SET display_name = ?, company = ?, brand_url = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_name, new_company, new_url, now, profile["id"]),
        )
        conn.commit()

    profile.update({
        "display_name": new_name,
        "company": new_company,
        "brand_url": new_url,
        "updated_at": now,
    })
    await _supabase_upsert_profile(profile)
    return profile


async def charge_credits(
    user: Optional[Dict[str, Any]],
    plan: str,
    action: str,
    cost: int,
    *,
    model: str = "",
    reference_id: str = "",
    notes: str = "",
) -> Optional[str]:
    """
    Deduct `cost` credits from the user's balance and record a transaction.
    Raises HTTP 402 if the user has insufficient credits (admins/enterprise bypass hard block).
    Returns the transaction ID (used for refund_credits on failure).
    """
    cost = max(0, int(cost))
    if cost == 0:
        return None

    profile = await ensure_user_profile(user, plan)
    ident = _user_identity(user, plan)
    is_unlimited = ident["is_admin"] == "1"
    now = _now_iso()
    tx_id = str(uuid.uuid4())

    with sqlite3.connect(database.DB_PATH) as conn:
        conn.isolation_level = "IMMEDIATE"
        cur = conn.cursor()
        if is_unlimited:
            cur.execute(
                """
                UPDATE user_profiles
                SET credits_used = credits_used + ?, updated_at = ?
                WHERE id = ?
                """,
                (cost, now, profile["id"]),
            )
            cur.execute("SELECT credits_remaining FROM user_profiles WHERE id = ?", (profile["id"],))
            bal_row = cur.fetchone()
            new_bal = int(bal_row[0]) if bal_row else int(profile["credits_remaining"])
        else:
            cur.execute(
                """
                UPDATE user_profiles
                SET credits_remaining = credits_remaining - ?,
                    credits_used = credits_used + ?,
                    updated_at = ?
                WHERE id = ? AND credits_remaining >= ?
                """,
                (cost, cost, now, profile["id"], cost),
            )
            if cur.rowcount == 0:
                conn.rollback()
                raise HTTPException(
                    status_code=402,
                    detail=f"Not enough credits for {action.replace('_', ' ')} (requires {cost} credits, you have {profile['credits_remaining']}). Upgrade or buy a top-up at /pricing.",
                )
            cur.execute("SELECT credits_remaining FROM user_profiles WHERE id = ?", (profile["id"],))
            bal_row = cur.fetchone()
            new_bal = int(bal_row[0]) if bal_row else 0

        tx = {
            "id": tx_id,
            "user_id": profile["id"],
            "user_email": profile["email"],
            "action": action,
            "amount": -cost,
            "balance_after": new_bal,
            "status": "confirmed",
            "model": model or "",
            "reference_id": reference_id or "",
            "notes": notes or "",
            "created_at": now,
        }
        cur.execute(
            """
            INSERT INTO credit_transactions
                (id, user_id, user_email, action, amount, balance_after, status, model, reference_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tx["id"], tx["user_id"], tx["user_email"], tx["action"], tx["amount"],
                tx["balance_after"], tx["status"], tx["model"], tx["reference_id"],
                tx["notes"], tx["created_at"],
            ),
        )
        conn.commit()

    profile["credits_remaining"] = new_bal
    profile["credits_used"] = int(profile["credits_used"]) + cost
    profile["updated_at"] = now
    await _supabase_upsert_profile(profile)
    await _supabase_insert_tx(tx)
    return tx_id


async def refund_credits(
    user: Optional[Dict[str, Any]],
    plan: str,
    tx_id: Optional[str],
    reason: str = "Generation failed",
) -> None:
    """Refund a previously charged credit transaction if the operation failed."""
    if not tx_id:
        return
    database.init_db()
    now = _now_iso()
    refund_tx = None
    updated_profile = None

    with sqlite3.connect(database.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM credit_transactions WHERE id = ?", (tx_id,))
        orig = cur.fetchone()
        if not orig or orig["status"] == "refunded" or int(orig["amount"]) >= 0:
            return
        refund_amt = abs(int(orig["amount"]))
        uid = orig["user_id"]
        email = orig["user_email"]

        cur.execute("UPDATE credit_transactions SET status = 'refunded' WHERE id = ?", (tx_id,))
        cur.execute(
            """
            UPDATE user_profiles
            SET credits_remaining = credits_remaining + ?,
                credits_used = MAX(0, credits_used - ?),
                updated_at = ?
            WHERE id = ?
            """,
            (refund_amt, refund_amt, now, uid),
        )
        cur.execute("SELECT * FROM user_profiles WHERE id = ?", (uid,))
        p_row = cur.fetchone()
        new_bal = int(p_row["credits_remaining"]) if p_row else refund_amt
        updated_profile = dict(p_row) if p_row else None

        refund_tx = {
            "id": str(uuid.uuid4()),
            "user_id": uid,
            "user_email": email,
            "action": "refund",
            "amount": refund_amt,
            "balance_after": new_bal,
            "status": "confirmed",
            "model": orig["model"] or "",
            "reference_id": tx_id,
            "notes": f"Refund ({orig['action']}): {reason[:120]}",
            "created_at": now,
        }
        cur.execute(
            """
            INSERT INTO credit_transactions
                (id, user_id, user_email, action, amount, balance_after, status, model, reference_id, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                refund_tx["id"], refund_tx["user_id"], refund_tx["user_email"],
                refund_tx["action"], refund_tx["amount"], refund_tx["balance_after"],
                refund_tx["status"], refund_tx["model"], refund_tx["reference_id"],
                refund_tx["notes"], refund_tx["created_at"],
            ),
        )
        conn.commit()

    if updated_profile:
        await _supabase_upsert_profile(updated_profile)
    if refund_tx:
        await _supabase_insert_tx(refund_tx)


async def list_credit_transactions(
    user: Optional[Dict[str, Any]],
    plan: str,
    *,
    limit: int = 50,
    all_users: bool = False,
) -> List[Dict[str, Any]]:
    """Return recent credit transactions for the caller (or all users for admin)."""
    database.init_db()
    ident = _user_identity(user, plan)
    with sqlite3.connect(database.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        if all_users and ident["is_admin"] == "1":
            cur.execute(
                "SELECT * FROM credit_transactions ORDER BY created_at DESC LIMIT ?",
                (int(limit),),
            )
        else:
            cur.execute(
                """
                SELECT * FROM credit_transactions
                WHERE user_id = ? OR LOWER(user_email) = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (ident["id"], ident["email"], int(limit)),
            )
        return [dict(r) for r in cur.fetchall()]


async def list_user_profiles(
    user: Optional[Dict[str, Any]],
    plan: str,
) -> List[Dict[str, Any]]:
    """Return all user_profiles if admin, otherwise only the caller's profile."""
    profile = await ensure_user_profile(user, plan)
    ident = _user_identity(user, plan)
    with sqlite3.connect(database.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        if ident["is_admin"] == "1":
            cur.execute("SELECT * FROM user_profiles ORDER BY last_seen_at DESC")
            return [dict(r) for r in cur.fetchall()]
        return [profile]


def rows_to_csv(rows: List[Dict[str, Any]], columns: List[str]) -> str:
    """Serialize a list of dicts into RFC-4180 CSV text."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in columns})
    return buf.getvalue()
