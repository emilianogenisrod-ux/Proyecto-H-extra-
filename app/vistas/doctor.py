"""Panel del doctor — consulta de horario, citas y resultados."""

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, joinedload

from app.base_datos.conexion import get_db
from app.base_datos.modelos import BloqueHorario, Cita, Doctor
from app.seguridad.autenticacion import require_roles
from app.seguridad.usuarios import ROLE_DOCTOR
from app.servicios.citas import aplicar_resultado_cita, separar_citas
from app.servicios.horarios import DIAS_LABORABLES
from app.vistas.utilidades import guardar_aviso, ir_a, renderizar_panel

router = APIRouter(tags=["Vistas doctor"])

SECCIONES = {
    "inicio": "Inicio",
    "horarios": "Mi horario",
    "citas": "Mis citas",
}


@router.get("/app/doctor", response_class=HTMLResponse)
def doctor_panel(
    request: Request,
    seccion: str = Query("inicio"),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_DOCTOR)
    if not isinstance(usuario, dict):
        return usuario

    if seccion not in SECCIONES:
        seccion = "inicio"

    doctor_id = usuario.get("doctor_id")
    doctor = db.get(Doctor, doctor_id) if doctor_id else None

    citas = []
    bloques = []
    if doctor_id:
        citas = (
            db.query(Cita)
            .options(joinedload(Cita.pago), joinedload(Cita.paciente), joinedload(Cita.receta))
            .filter(Cita.doctor_id == doctor_id)
            .order_by(Cita.inicio.desc())
            .all()
        )
        bloques = (
            db.query(BloqueHorario)
            .filter(
                BloqueHorario.doctor_id == doctor_id,
                BloqueHorario.dia_semana.in_(DIAS_LABORABLES),
            )
            .order_by(BloqueHorario.dia_semana, BloqueHorario.hora_inicio)
            .all()
        )

    proximas, historial = separar_citas(citas)
    subtitulo = f"{doctor.nombre_completo} · {doctor.especialidad}" if doctor else "Consultorio"

    return renderizar_panel(
        request,
        "roles/doctor.html",
        title=f"{SECCIONES[seccion]} · Doctor",
        user=usuario,
        barra_superior="Consultorio médico",
        rol_etiqueta="Doctor",
        ruta_base="/app/doctor",
        ruta_marca="/app/doctor?seccion=inicio",
        seccion=seccion,
        secciones=SECCIONES,
        hero_eyebrow="Consultorio",
        hero_titulo=SECCIONES[seccion],
        hero_subtitulo=subtitulo,
        doctor=doctor,
        proximas=proximas,
        historial=historial,
        bloques=bloques,
    )


@router.post("/app/doctor/citas/resultado")
def doctor_resultado(
    request: Request,
    cita_id: int = Form(...),
    resultado: str = Form(...),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_DOCTOR)
    if not isinstance(usuario, dict):
        return ir_a("/login")

    cita = db.get(Cita, cita_id)
    if not cita or cita.doctor_id != usuario.get("doctor_id"):
        guardar_aviso(request, "Cita no válida", "error")
        return ir_a("/app/doctor?seccion=citas")

    error = aplicar_resultado_cita(db, cita, resultado)
    if error:
        guardar_aviso(request, error, "error")
    else:
        guardar_aviso(request, "Estado actualizado")
    return ir_a("/app/doctor?seccion=citas")
