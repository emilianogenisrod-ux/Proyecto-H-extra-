"""Panel del paciente — agendar, reprogramar, pagos, recetas y perfil."""

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, joinedload

from app.base_datos.conexion import get_db
from app.base_datos.modelos import Cita, Doctor, EstadoCita, Paciente
from app.seguridad.autenticacion import require_roles
from app.seguridad.usuarios import ROLE_PATIENT
from app.servicios.citas import (
    agendar_cita_panel,
    aplicar_resultado_cita,
    consultar_slots_dia,
    reprogramar_cita_panel,
    separar_citas,
)
from app.servicios.especialidades import ESPECIALIDADES
from app.vistas.utilidades import guardar_aviso, hoy_iso, ir_a, renderizar_panel

router = APIRouter(tags=["Vistas paciente"])

SECCIONES = {
    "inicio": "Inicio",
    "agendar": "Agendar",
    "citas": "Mis citas",
    "recetas": "Mis recetas",
    "pagos": "Pagos",
    "perfil": "Mi perfil",
}


def _paciente_de_sesion(usuario: dict, db: Session) -> Paciente | None:
    pid = usuario.get("patient_id")
    return db.get(Paciente, pid) if pid else None


@router.get("/app/patient", response_class=HTMLResponse)
def paciente_panel(
    request: Request,
    seccion: str = Query("inicio"),
    doctor_id: int | None = Query(None),
    dia: str | None = Query(None),
    especialidad: str = Query(""),
    reprog: int | None = Query(None),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_PATIENT)
    if not isinstance(usuario, dict):
        return usuario

    if seccion not in SECCIONES:
        seccion = "inicio"

    paciente = _paciente_de_sesion(usuario, db)
    citas = []
    if paciente:
        citas = (
            db.query(Cita)
            .options(joinedload(Cita.pago), joinedload(Cita.doctor), joinedload(Cita.receta))
            .filter(Cita.paciente_id == paciente.id)
            .order_by(Cita.inicio.desc())
            .all()
        )

    proximas, historial = separar_citas(citas)
    cita_activa = proximas[0] if proximas else None

    doctores = db.query(Doctor).filter(Doctor.activo.is_(True)).order_by(Doctor.nombre_completo).all()
    if especialidad:
        doctores = [d for d in doctores if d.especialidad == especialidad]

    dia_agenda = dia or hoy_iso()
    slots = consultar_slots_dia(db, doctor_id, dia_agenda)

    cita_reprog = None
    slots_reprog = []
    doctor_reprog_id = None
    if reprog and paciente:
        cita_reprog = (
            db.query(Cita)
            .options(joinedload(Cita.doctor), joinedload(Cita.paciente))
            .filter(Cita.id == reprog, Cita.paciente_id == paciente.id)
            .first()
        )
        if cita_reprog:
            doctor_reprog_id = doctor_id or cita_reprog.doctor_id
            if (
                cita_reprog.estado == EstadoCita.doctor_ausente
                and doctor_reprog_id == cita_reprog.doctor_id
            ):
                alterno = (
                    db.query(Doctor)
                    .filter(
                        Doctor.activo.is_(True),
                        Doctor.id != cita_reprog.doctor_id,
                        Doctor.especialidad == cita_reprog.doctor.especialidad,
                    )
                    .order_by(Doctor.nombre_completo)
                    .first()
                )
                doctor_reprog_id = alterno.id if alterno else None
            slots_reprog = consultar_slots_dia(
                db,
                doctor_reprog_id,
                dia_agenda,
                excluir_cita_id=cita_reprog.id,
            )

    pagos = [c.pago for c in citas if c.pago]
    recetas = [c for c in citas if c.receta]
    subtitulo = f"Hola, {paciente.nombre_completo}" if paciente else "Portal del paciente"

    return renderizar_panel(
        request,
        "roles/paciente.html",
        title=f"{SECCIONES[seccion]} · Paciente",
        user=usuario,
        barra_superior="Portal del paciente",
        rol_etiqueta="Paciente",
        ruta_base="/app/patient",
        ruta_marca="/app/patient?seccion=inicio",
        seccion=seccion,
        secciones=SECCIONES,
        hero_eyebrow="Portal del paciente",
        hero_titulo=SECCIONES[seccion],
        hero_subtitulo=subtitulo,
        paciente=paciente,
        proximas=proximas,
        historial=historial,
        cita_activa=cita_activa,
        doctores=doctores,
        especialidades=ESPECIALIDADES,
        especialidad=especialidad,
        doctor_id=doctor_id,
        dia_agenda=dia_agenda,
        slots=slots,
        cita_reprog=cita_reprog,
        doctor_reprog_id=doctor_reprog_id,
        slots_reprog=slots_reprog,
        pagos=pagos,
        recetas=recetas,
    )


@router.post("/app/patient/citas/crear")
def paciente_crear_cita(
    request: Request,
    doctor_id: int = Form(...),
    inicio: str = Form(...),
    notas: str = Form(""),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_PATIENT)
    if not isinstance(usuario, dict):
        return ir_a("/login")

    paciente = _paciente_de_sesion(usuario, db)
    if not paciente:
        guardar_aviso(request, "Paciente no vinculado a la cuenta", "error")
        return ir_a("/app/patient?seccion=agendar")

    _cita, error = agendar_cita_panel(
        db,
        doctor_id=doctor_id,
        paciente=paciente,
        inicio_iso=inicio,
        notas=notas,
        mensaje_cita_duplicada="Ya tienes una cita próxima. Cancélala o termínala antes de agendar otra.",
    )
    if error:
        guardar_aviso(request, error, "error")
        destino = "citas" if "cita próxima" in error else "agendar"
        return ir_a(f"/app/patient?seccion={destino}")

    guardar_aviso(request, "Cita agendada")
    return ir_a("/app/patient?seccion=citas")


@router.post("/app/patient/citas/resultado")
def paciente_resultado(
    request: Request,
    cita_id: int = Form(...),
    resultado: str = Form(...),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_PATIENT)
    if not isinstance(usuario, dict):
        return ir_a("/login")

    paciente = _paciente_de_sesion(usuario, db)
    cita = db.get(Cita, cita_id)
    if not paciente or not cita or cita.paciente_id != paciente.id:
        guardar_aviso(request, "Cita no válida", "error")
        return ir_a("/app/patient?seccion=citas")

    error = aplicar_resultado_cita(db, cita, resultado)
    if error:
        guardar_aviso(request, error, "error")
    else:
        guardar_aviso(request, "Estado actualizado")
    return ir_a("/app/patient?seccion=citas")


@router.post("/app/patient/citas/reprogramar")
def paciente_reprogramar(
    request: Request,
    cita_id: int = Form(...),
    doctor_id: int = Form(...),
    inicio: str = Form(...),
    db: Session = Depends(get_db),
):
    usuario = require_roles(request, ROLE_PATIENT)
    if not isinstance(usuario, dict):
        return ir_a("/login")

    paciente = _paciente_de_sesion(usuario, db)
    cita = (
        db.query(Cita)
        .options(joinedload(Cita.doctor), joinedload(Cita.paciente))
        .filter(Cita.id == cita_id)
        .first()
    )
    if not paciente or not cita or cita.paciente_id != paciente.id:
        guardar_aviso(request, "Cita no válida", "error")
        return ir_a("/app/patient?seccion=citas")

    error = reprogramar_cita_panel(db, cita=cita, doctor_id=doctor_id, inicio_iso=inicio)
    if error:
        guardar_aviso(request, error, "error")
        return ir_a(f"/app/patient?seccion=citas&reprog={cita_id}")

    guardar_aviso(request, "Cita reprogramada")
    return ir_a("/app/patient?seccion=citas")
