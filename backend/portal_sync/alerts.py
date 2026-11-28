"""Admin alerts when a portal session expires (in-app + WhatsApp through the existing Twilio setup)."""
import logging

from .common import PORTALS, new_id, now_iso

log = logging.getLogger("portal_sync.alerts")


async def session_expired(db, account: dict, reason: str) -> None:
    """Alert Admins once per expiry. Safe to call repeatedly; never raises."""
    try:
        res = await db.portal_accounts.update_one(
            {"id": account["id"], "expiry_alerted_at": None}, {"$set": {"expiry_alerted_at": now_iso()}})
        if not res.modified_count:
            return
        label = PORTALS[account["portal"]]["label"]
        name = account.get("label") or label
        msg = (f"{label} portal session expired for account '{name}'. Automatic sync is paused. "
               f"Open External Portal Synchronization and choose Reconnect. {reason}".strip())
        q = {"$or": [{"role": {"$in": ["admin", "super_admin"]}}]}
        if account.get("company_id"):
            q["$or"].append({"role": "company_admin", "company_id": account["company_id"]})
        users = await db.users.find(q, {"_id": 0, "id": 1, "name": 1, "email": 1, "mobile": 1, "phone": 1}).to_list(200)
        now = now_iso()
        if users:
            await db.notifications.insert_many([{
                "id": new_id(), "user_id": u["id"], "type": "portal_session_expired", "ref_id": account["id"],
                "message": msg, "link": "/portal-sync", "read": False, "created_at": now} for u in users])
        import twilio_service
        await twilio_service.load_runtime_overrides(db)
        body = msg + "\n\nReply STOP to opt out."
        for u in users:
            raw = u.get("mobile") or u.get("phone") or ""
            phone = twilio_service.normalise_phone(raw)
            skip = None
            if not phone:
                skip = "no_valid_mobile"
            elif await db.wa_optouts.find_one({"phone": phone}):
                skip = "opted_out"
            elif not twilio_service.is_configured() or not twilio_service.get_whatsapp_from():
                skip = "whatsapp_not_configured"
            if skip:
                await db.notification_logs.insert_one({
                    "id": new_id(), "channel": "whatsapp", "recipient": phone or raw, "body": body,
                    "event_type": "portal_session_expired", "event_id": account["id"],
                    "recipient_user_id": u["id"], "recipient_name": u.get("name") or u.get("email"),
                    "status": "skipped", "skip_reason": skip, "error_message": skip, "created_at": now})
                continue
            await twilio_service.send_message(
                db, channel="whatsapp", to=phone, body=body, event_type="portal_session_expired",
                event_id=account["id"],
                extra={"recipient_user_id": u["id"], "recipient_name": u.get("name") or u.get("email")})
    except Exception:  # noqa: BLE001
        log.exception("portal session-expiry alert failed")
