import json
import logging
import os
from typing import Any, Optional

import httpx
from fastapi import APIRouter, HTTPException, Request

from models import BitacoraSoporte, SessionLocal, SuscripcionPago

router = APIRouter()
logger = logging.getLogger("paypal_webhook")


def _config_paypal() -> dict[str, Any]:
    return {
        "api_base": (os.getenv("PAYPAL_API_BASE") or "https://api-m.paypal.com").rstrip("/"),
        "client_id": (os.getenv("PAYPAL_CLIENT_ID") or "").strip(),
        "client_secret": (os.getenv("PAYPAL_CLIENT_SECRET") or "").strip(),
        "webhook_id": (os.getenv("PAYPAL_WEBHOOK_ID") or "").strip(),
        "verify_signature": (os.getenv("PAYPAL_VERIFY_SIGNATURE") or "true").strip().lower() == "true",
    }


async def _obtener_access_token_paypal(cfg: dict[str, Any]) -> str:
    if not cfg["client_id"] or not cfg["client_secret"]:
        raise RuntimeError("Faltan PAYPAL_CLIENT_ID o PAYPAL_CLIENT_SECRET en las variables de entorno.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{cfg['api_base']}/v1/oauth2/token",
            auth=(cfg["client_id"], cfg["client_secret"]),
            data={"grant_type": "client_credentials"},
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()
        token = data.get("access_token")
        if not token:
            raise RuntimeError("PayPal no devolvió access_token.")
        return str(token)


async def _verificar_firma_paypal(request: Request, webhook_event: dict[str, Any], cfg: dict[str, Any]) -> bool:
    if not cfg["verify_signature"]:
        return True

    if not cfg["webhook_id"]:
        raise RuntimeError("Falta PAYPAL_WEBHOOK_ID en las variables de entorno.")

    headers = request.headers
    transmission_id = (headers.get("PAYPAL-TRANSMISSION-ID") or "").strip()
    transmission_time = (headers.get("PAYPAL-TRANSMISSION-TIME") or "").strip()
    transmission_sig = (headers.get("PAYPAL-TRANSMISSION-SIG") or "").strip()
    cert_url = (headers.get("PAYPAL-CERT-URL") or "").strip()
    auth_algo = (headers.get("PAYPAL-AUTH-ALGO") or "").strip()

    if not all([transmission_id, transmission_time, transmission_sig, cert_url, auth_algo]):
        logger.warning("Encabezados de firma de PayPal incompletos en la petición.")
        return False

    access_token = await _obtener_access_token_paypal(cfg)
    body_verificacion = {
        "transmission_id": transmission_id,
        "transmission_time": transmission_time,
        "cert_url": cert_url,
        "auth_algo": auth_algo,
        "transmission_sig": transmission_sig,
        "webhook_id": cfg["webhook_id"],
        "webhook_event": webhook_event,
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{cfg['api_base']}/v1/notifications/verify-webhook-signature",
            json=body_verificacion,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
        )
        resp.raise_for_status()
        resultado = resp.json()
        estado = str(resultado.get("verification_status") or "").upper()
        logger.info("Verificación de firma PayPal: verification_status=%s", estado)
        return estado == "SUCCESS"


@router.post("/api/webhooks/paypal")
async def paypal_webhook(request: Request):
    cfg = _config_paypal()
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception:
        logger.warning("Cuerpo de webhook PayPal no es JSON válido.")
        payload = {}

    if not isinstance(payload, dict):
        payload = {}

    try:
        firma_valida = await _verificar_firma_paypal(request, payload, cfg)
    except Exception as exc:
        logger.exception("Error verificando firma de PayPal: %s", exc)
        raise HTTPException(status_code=503, detail="No se pudo verificar la firma del webhook.") from exc

    if not firma_valida:
        raise HTTPException(status_code=400, detail="Firma de webhook de PayPal inválida.")

    event_type = str(payload.get("event_type") or "UNKNOWN")[:80]
    resource = payload.get("resource") if isinstance(payload.get("resource"), dict) else {}
    subscription_id: Optional[str] = (
        resource.get("id")
        or resource.get("billing_agreement_id")
        or resource.get("subscription_id")
    )
    plan_id: Optional[str] = resource.get("plan_id")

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
            f"Webhook PayPal verificado ({event_type}) · subscription_id={subscription_id or 'N/A'} "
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
        "PayPal Webhook verificado y recibido: event_type=%s subscription_id=%s plan_id=%s evento_id=%s",
        event_type,
        subscription_id,
        plan_id,
        evento_id,
    )

    return {
        "status": "received",
        "verified": True,
        "event_type": event_type,
        "subscription_id": subscription_id,
        "plan_id": plan_id,
        "evento_id": evento_id,
    }
