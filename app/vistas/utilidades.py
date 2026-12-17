"""Funciones compartidas para las vistas HTML (fechas, avisos y plantillas)."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

ZONA_MEXICO = ZoneInfo("America/Mexico_City")
DIR_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(DIR_TEMPLATES))

DIAS_SEMANA = [
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
]

ETIQUETAS_ESTADO = {
    "scheduled": "Programada",
    "completed": "Realizada",
    "cancelled": "Cancelada",
    "no_show": "Paciente tarde",
    "doctor_absent": "Doctor ausente",
    "pending": "Pendiente",
    "paid": "Pagado",
    "exempt": "Exento",
    "partial": "Parcial",
    "refund_pending": "Reembolso pendiente",
}


def ahora_mexico() -> datetime:
    return datetime.now(ZONA_MEXICO).replace(tzinfo=None)


def hoy_mexico() -> date:
    return ahora_mexico().date()


def hoy_iso() -> str:
    return hoy_mexico().isoformat()


def etiqueta(estado: str | None) -> str:
    if not estado:
        return "—"
    return ETIQUETAS_ESTADO.get(estado, estado)


def guardar_aviso(request: Request, texto: str, tipo: str = "ok") -> None:
    request.session["aviso"] = {"texto": texto, "tipo": tipo}


def sacar_aviso(request: Request) -> dict | None:
    return request.session.pop("aviso", None)


def ir_a(ruta: str) -> RedirectResponse:
    return RedirectResponse(url=ruta, status_code=303)


def cita_esta_pagada(cita) -> bool:
    return bool(cita.pago and cita.pago.estado.value == "paid")


def cita_es_proxima(cita) -> bool:
    if cita.estado.value != "scheduled":
        return False
    if cita_esta_pagada(cita):
        return False
    return cita.inicio >= ahora_mexico()


def formatear_fecha(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return dt.strftime("%d/%m/%Y %H:%M")


def formatear_hora(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return dt.strftime("%H:%M")


def renderizar_panel(request: Request, plantilla: str, **extra) -> HTMLResponse:
    """Envía al template Jinja2 las utilidades comunes más los datos de la vista."""
    contexto = {
        "aviso": sacar_aviso(request),
        "hoy": hoy_iso(),
        "dias_semana": DIAS_SEMANA,
        "etiqueta": etiqueta,
        "formatear_fecha": formatear_fecha,
        "formatear_hora": formatear_hora,
    }
    contexto.update(extra)
    return templates.TemplateResponse(request, plantilla, contexto)
