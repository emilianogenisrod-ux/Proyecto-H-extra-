"""Panel del director — resumen institucional en modo lectura."""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, joinedload

from app.base_datos.conexion import get_db
from app.base_datos.modelos import Cita, Doctor, EstadoPago, Paciente, Pago, Receta
from app.seguridad.autenticacion import require_roles
from app.seguridad.usuarios import ROLE_DIRECTOR
from app.servicios.citas import separar_citas
from app.vistas.utilidades import hoy_mexico, renderizar_panel

router = APIRouter(tags=["Vistas director"])

SECCIONES = {
    "inicio": "Inicio",
    "citas": "Citas",
    "pagos": "Pagos",
    "personal": "Personal",
    "reportes": "Reportes",
}


@router.get("/app/director", response_class=HTMLResponse)
def director_panel(
    request: Request,
    seccion: str = Query("inicio"),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_DIRECTOR)
    if not isinstance(usuario, dict):
        return usuario

    if seccion not in SECCIONES:
        seccion = "inicio"

    citas = (
        db.query(Cita)
        .options(
            joinedload(Cita.pago),
            joinedload(Cita.doctor),
            joinedload(Cita.paciente),
            joinedload(Cita.receta),
        )
        .order_by(Cita.inicio.desc())
        .all()
    )
    proximas, historial = separar_citas(citas)

    doctores = db.query(Doctor).order_by(Doctor.nombre_completo).all()
    pacientes = db.query(Paciente).order_by(Paciente.nombre_completo).all()
    pagos = (
        db.query(Pago)
        .options(joinedload(Pago.cita).joinedload(Cita.paciente))
        .order_by(Pago.id.desc())
        .all()
    )

    return renderizar_panel(
        request,
        "roles/director.html",
        title=f"{SECCIONES[seccion]} · Dirección",
        user=usuario,
        barra_superior="Dirección general",
        rol_etiqueta="Dirección",
        ruta_base="/app/director",
        ruta_marca="/app/director?seccion=inicio",
        seccion=seccion,
        secciones=SECCIONES,
        hero_eyebrow="Dirección general",
        hero_titulo=SECCIONES[seccion],
        hero_subtitulo="Resumen del hospital para dirección.",
        n_doctores=db.query(Doctor).filter(Doctor.activo.is_(True)).count(),
        n_pacientes=db.query(Paciente).count(),
        n_hoy=sum(1 for c in proximas if c.inicio.date() == hoy_mexico()),
        n_pagos_pendientes=db.query(Pago).filter(Pago.estado == EstadoPago.pendiente).count(),
        n_recetas=db.query(Receta).count(),
        proximas=proximas,
        historial=historial,
        doctores=doctores,
        pacientes=pacientes,
        pagos=pagos,
    )
