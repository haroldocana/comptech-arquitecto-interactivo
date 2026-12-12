import logging
from fastapi import APIRouter, Request

router = APIRouter()
logger = logging.getLogger("paypal_webhook")


@router.post("/api/webhooks/paypal")
async def paypal_webhook(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    event_type = payload.get("event_type", "UNKNOWN")
    resource = payload.get("resource", {}) or {}
    subscription_id = (
        resource.get("id")
        or resource.get("billing_agreement_id")
        or resource.get("subscription_id")
    )
    plan_id = resource.get("plan_id")

    logger.info(
        "PayPal Webhook recibido: event_type=%s subscription_id=%s plan_id=%s",
        event_type,
        subscription_id,
        plan_id,
    )

    return {
        "status": "received",
        "event_type": event_type,
        "subscription_id": subscription_id,
        "plan_id": plan_id,
    }
