"""Vista dedicada de Receta Médica por cita (/app/receta/{cita_id}).

- GET:  Muestra la hoja clínica de receta (Doctor, Paciente, Admin y Director).
- POST: Permite al Doctor de la cita (o Admin) emitir o actualizar la receta.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, joinedload

from app.base_datos.conexion import get_db
from app.base_datos.modelos import Cita, EstadoCita, EstadoPago, Receta
from app.seguridad.autenticacion import home_for_user, require_login
from app.seguridad.usuarios import ROLE_ADMIN, ROLE_DIRECTOR, ROLE_DOCTOR, ROLE_PATIENT
from app.vistas.utilidades import guardar_aviso, ir_a, renderizar_panel

router = APIRouter(tags=["Vistas receta"])

RUTA_RETORNO_POR_ROL = {
    ROLE_ADMIN: "/app/admin?seccion=citas",
    ROLE_DIRECTOR: "/app/director?seccion=citas",
    ROLE_DOCTOR: "/app/doctor?seccion=citas",
    ROLE_PATIENT: "/app/patient?seccion=recetas",
}


def _cargar_cita(db: Session, cita_id: int) -> Cita | None:
    return (
        db.query(Cita)
        .options(
            joinedload(Cita.doctor),
            joinedload(Cita.paciente),
            joinedload(Cita.pago),
            joinedload(Cita.receta),
        )
        .filter(Cita.id == cita_id)
        .first()
    )


def _puede_ver(usuario: dict, cita: Cita) -> bool:
    rol = usuario.get("role")
    if rol in (ROLE_ADMIN, ROLE_DIRECTOR):
        return True
    if rol == ROLE_DOCTOR:
        return cita.doctor_id == usuario.get("doctor_id")
    if rol == ROLE_PATIENT:
        return cita.paciente_id == usuario.get("patient_id")
    return False


def _puede_editar(usuario: dict, cita: Cita) -> bool:
    if cita.estado == EstadoCita.cancelada:
        return False
    rol = usuario.get("role")
    if rol == ROLE_ADMIN:
        return True
    if rol == ROLE_DOCTOR:
        return cita.doctor_id == usuario.get("doctor_id")
    return False


@router.get("/app/receta/{cita_id}", response_class=HTMLResponse)
def ver_receta(
    cita_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    usuario = require_login(request)
    if not isinstance(usuario, dict):
        return usuario

    cita = _cargar_cita(db, cita_id)
    url_volver = RUTA_RETORNO_POR_ROL.get(usuario.get("role", ""), home_for_user(usuario))

    if not cita:
        guardar_aviso(request, "La cita solicitada no existe", "error")
        return ir_a(url_volver)

    if not _puede_ver(usuario, cita):
        guardar_aviso(request, "No tienes permiso para consultar esa receta", "error")
        return ir_a(url_volver)

    paciente_nombre = cita.paciente.nombre_completo if cita.paciente else "Paciente"
    doctor_nombre = cita.doctor.nombre_completo if cita.doctor else "Médico"

    return renderizar_panel(
        request,
        "roles/receta.html",
        title=f"Receta #{cita.id} · Proyecto H",
        user=usuario,
        barra_superior="Consulta clínica",
        rol_etiqueta=usuario.get("role_label", "Consulta"),
        ruta_marca=url_volver,
        url_volver=url_volver,
        hero_eyebrow="Documento clínico",
        hero_titulo=f"Receta médica · Folio #{cita.id}",
        hero_subtitulo=f"{paciente_nombre} · Atendido por {doctor_nombre}",
        cita=cita,
        receta=cita.receta,
        puede_editar=_puede_editar(usuario, cita),
    )


@router.post("/app/receta/{cita_id}")
def guardar_receta(
    cita_id: int,
    request: Request,
    diagnostico: str = Form(...),
    medicamentos: str = Form(...),
    indicaciones: str = Form(""),
    marcar_realizada: str = Form("no"),
    db: Session = Depends(get_db),
):
    usuario = require_login(request)
    if not isinstance(usuario, dict):
        return ir_a("/login")

    cita = _cargar_cita(db, cita_id)
    url_volver = RUTA_RETORNO_POR_ROL.get(usuario.get("role", ""), home_for_user(usuario))

    if not cita:
        guardar_aviso(request, "La cita solicitada no existe", "error")
        return ir_a(url_volver)

    if cita.estado == EstadoCita.cancelada:
        guardar_aviso(request, "No se puede emitir receta en una cita cancelada", "error")
        return ir_a(f"/app/receta/{cita.id}")

    if not _puede_editar(usuario, cita):
        guardar_aviso(request, "Solo el médico tratante o el administrador pueden emitir recetas", "error")
        return ir_a(f"/app/receta/{cita.id}")

    diag_limpio = diagnostico.strip()
    meds_limpio = medicamentos.strip()
    ind_limpio = indicaciones.strip() or None

    if not diag_limpio or not meds_limpio:
        guardar_aviso(request, "El diagnóstico y los medicamentos son obligatorios", "error")
        return ir_a(f"/app/receta/{cita.id}")

    if cita.receta:
        cita.receta.diagnostico = diag_limpio
        cita.receta.medicamentos = meds_limpio
        cita.receta.indicaciones = ind_limpio
        cita.receta.updated_at = datetime.utcnow()
    else:
        db.add(
            Receta(
                cita_id=cita.id,
                diagnostico=diag_limpio,
                medicamentos=meds_limpio,
                indicaciones=ind_limpio,
            )
        )

    if marcar_realizada == "si" and cita.estado == EstadoCita.programada:
        cita.estado = EstadoCita.completada
        if cita.pago and cita.pago.estado == EstadoPago.pendiente:
            cita.pago.estado = EstadoPago.pagado
            cita.pago.metodo = cita.pago.metodo or "cash"
            cita.pago.fecha_pago = datetime.utcnow()

    db.commit()
    guardar_aviso(request, "Receta médica guardada correctamente")
    return ir_a(f"/app/receta/{cita.id}")
