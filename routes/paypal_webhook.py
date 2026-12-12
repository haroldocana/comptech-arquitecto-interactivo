import json
import logging
from fastapi import APIRouter, Request

from models import BitacoraSoporte, SessionLocal, SuscripcionPago

router = APIRouter()
logger = logging.getLogger("paypal_webhook")


@router.post("/api/webhooks/paypal")
async def paypal_webhook(request: Request):
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    event_type = str(payload.get("event_type") or "UNKNOWN")[:80]
    resource = payload.get("resource") if isinstance(payload.get("resource"), dict) else {}
    subscription_id = (
        resource.get("id")
        or resource.get("billing_agreement_id")
        or resource.get("subscription_id")
    )
    plan_id = resource.get("plan_id")

    db = SessionLocal()
    empresa_id = None
    usuario_id = None
    evento_id = None

    try:
        if subscription_id:
            pago = (
                db.query(SuscripcionPago)
                .filter(SuscripcionPago.subscription_id == str(subscription_id).strip())
                .order_by(SuscripcionPago.id.desc())
                .first()
            )
            if pago:
                empresa_id = pago.empresa_id
                usuario_id = pago.usuario_id

        resumen_json = json.dumps(payload, ensure_ascii=False)[:1400]
        detalle = (
            f"Webhook PayPal ({event_type}) · subscription_id={subscription_id or 'N/A'} "
            f"· plan_id={plan_id or 'N/A'} · payload={resumen_json}"
        )[:2000]

        evento = BitacoraSoporte(
            empresa_id=empresa_id,
            usuario_objetivo_id=usuario_id,
            actor_email="paypal_webhook",
            actor_rol="webhook_externo",
            accion=f"paypal_{event_type.lower()}"[:80],
            detalle=detalle,
        )
        db.add(evento)
        db.commit()
        db.refresh(evento)
        evento_id = evento.id
    except Exception as exc:
        db.rollback()
        logger.exception("Error guardando webhook de PayPal en bitácora: %s", exc)
    finally:
        db.close()

    logger.info(
        "PayPal Webhook recibido: event_type=%s subscription_id=%s plan_id=%s evento_id=%s",
        event_type,
        subscription_id,
        plan_id,
        evento_id,
    )

    return {
        "status": "received",
        "event_type": event_type,
        "subscription_id": subscription_id,
        "plan_id": plan_id,
        "evento_id": evento_id,
    }
