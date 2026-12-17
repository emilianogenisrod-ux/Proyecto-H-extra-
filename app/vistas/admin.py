"""Panel de administrador — gestión completa del hospital con formularios Python."""

from datetime import datetime

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session, joinedload

from app.base_datos.conexion import get_db
from app.base_datos.modelos import BloqueHorario, Cita, Doctor, EstadoCita, EstadoPago, Paciente, Pago
from app.seguridad.autenticacion import require_roles
from app.seguridad.usuarios import ROLE_ADMIN, list_demo_accounts
from app.servicios.citas import (
    agendar_cita_panel,
    aplicar_resultado_cita,
    borrar_paciente_cascada,
    cancelar_cita_panel,
    consultar_slots_dia,
    reprogramar_cita_panel,
    separar_citas,
)
from app.servicios.especialidades import ESPECIALIDADES, validar_genero_especialidad
from app.servicios.horarios import (
    DIAS_LABORABLES,
    TURNOS_FIJOS,
    asignar_turno_fijo,
    generar_horarios_aleatorios,
)
from app.vistas.utilidades import DIAS_SEMANA, guardar_aviso, hoy_iso, hoy_mexico, ir_a, renderizar_panel

router = APIRouter(tags=["Vistas admin"])

SECCIONES = {
    "inicio": "Inicio",
    "doctores": "Doctores",
    "pacientes": "Pacientes",
    "horarios": "Horarios",
    "citas": "Citas",
    "pagos": "Pagos",
    "usuarios": "Usuarios",
}

SUBTITULOS = {
    "inicio": "Resumen general del hospital, citas próximas y pagos pendientes.",
    "doctores": "Registro y administración del personal médico por especialidad.",
    "pacientes": "Directorio de pacientes registrados y datos de contacto.",
    "horarios": "Configuración de turnos semanales de atención médica.",
    "citas": "Programación de consultas, seguimiento y emisión de recetas.",
    "pagos": "Control de cobros de consulta y estados de pago.",
    "usuarios": "Cuentas institucionales con acceso al sistema.",
}


def _resumen_horarios_lun_vie(bloques: list[BloqueHorario]) -> str:
    habiles = sorted(
        (b for b in bloques if b.dia_semana in DIAS_LABORABLES),
        key=lambda b: (b.dia_semana, b.hora_inicio),
    )
    if not habiles:
        return "Sin horario asignado"
    return " · ".join(
        f"{DIAS_SEMANA[b.dia_semana][:3]} {str(b.hora_inicio)[:5]}-{str(b.hora_fin)[:5]}"
        for b in habiles
    )


def _es_admin(request: Request) -> dict | None:
    usuario = require_roles(request, ROLE_ADMIN)
    return usuario if isinstance(usuario, dict) else None


@router.get("/app/admin", response_class=HTMLResponse)
def admin_inicio(
    request: Request,
    seccion: str = Query("inicio"),
    db: Session = Depends(get_db),
    q: str = Query(""),
    especialidad: str = Query(""),
    doctor_id: int | None = Query(None),
    dia: str | None = Query(None),
):
    usuario = require_roles(request, ROLE_ADMIN)
    if not isinstance(usuario, dict):
        return usuario

    if seccion not in SECCIONES:
        seccion = "inicio"

    extra: dict = {}

    if seccion == "inicio":
        citas = (
            db.query(Cita)
            .options(
                joinedload(Cita.pago),
                joinedload(Cita.doctor),
                joinedload(Cita.paciente),
                joinedload(Cita.receta),
            )
            .all()
        )
        proximas, _ = separar_citas(citas)
        extra.update(
            {
                "n_doctores": db.query(Doctor).filter(Doctor.activo.is_(True)).count(),
                "n_pacientes": db.query(Paciente).count(),
                "n_hoy": sum(1 for c in proximas if c.inicio.date() == hoy_mexico()),
                "n_pagos_pendientes": db.query(Pago)
                .filter(Pago.estado == EstadoPago.pendiente)
                .count(),
                "proximas": proximas[:10],
            }
        )

    elif seccion == "doctores":
        lista = (
            db.query(Doctor)
            .options(joinedload(Doctor.horarios))
            .order_by(Doctor.nombre_completo)
            .all()
        )
        if especialidad:
            lista = [d for d in lista if d.especialidad == especialidad]
        if q.strip():
            texto = q.strip().lower()
            lista = [d for d in lista if texto in (d.nombre_completo or "").lower()]
        resumenes = {d.id: _resumen_horarios_lun_vie(d.horarios) for d in lista}
        extra.update(
            {
                "doctores": lista,
                "resumenes_horario": resumenes,
                "q": q,
                "filtro_especialidad": especialidad,
            }
        )

    elif seccion == "pacientes":
        lista = db.query(Paciente).order_by(Paciente.nombre_completo).all()
        if q.strip():
            texto = q.strip().lower()
            lista = [
                p
                for p in lista
                if texto in (p.nombre_completo or "").lower()
                or texto in (p.documento or "").lower()
            ]
        extra.update({"pacientes": lista, "q": q})

    elif seccion == "horarios":
        # Una sola consulta con joinedload (sin N+1 consultas por cada doctor)
        doctores = (
            db.query(Doctor)
            .options(joinedload(Doctor.horarios))
            .filter(Doctor.activo.is_(True))
            .order_by(Doctor.nombre_completo)
            .all()
        )
        if especialidad:
            doctores = [d for d in doctores if d.especialidad == especialidad]
        if q.strip():
            texto = q.strip().lower()
            doctores = [d for d in doctores if texto in (d.nombre_completo or "").lower()]

        filas = [
            {"doctor": d, "resumen": _resumen_horarios_lun_vie(d.horarios)}
            for d in doctores
        ]

        doctor_sel = next((d for d in doctores if d.id == doctor_id), None)
        if not doctor_sel and doctor_id:
            doctor_sel = (
                db.query(Doctor)
                .options(joinedload(Doctor.horarios))
                .filter(Doctor.id == doctor_id)
                .first()
            )

        agenda_semana = []
        if doctor_sel:
            por_dia: dict[int, list[BloqueHorario]] = {dia: [] for dia in DIAS_LABORABLES}
            for b in sorted(doctor_sel.horarios, key=lambda x: x.hora_inicio):
                if b.dia_semana in por_dia:
                    por_dia[b.dia_semana].append(b)
            for dia in DIAS_LABORABLES:
                agenda_semana.append(
                    {
                        "dia_num": dia,
                        "dia_nombre": DIAS_SEMANA[dia],
                        "bloques": por_dia[dia],
                    }
                )

        extra.update(
            {
                "filas_horarios": filas,
                "q": q,
                "filtro_especialidad": especialidad,
                "doctor_sel": doctor_sel,
                "agenda_semana": agenda_semana,
                "turnos_fijos": TURNOS_FIJOS,
                "dias_laborables": DIAS_LABORABLES,
                "doctor_id": doctor_id,
            }
        )

    elif seccion == "citas":
        doctores = db.query(Doctor).filter(Doctor.activo.is_(True)).order_by(Doctor.nombre_completo).all()
        pacientes = db.query(Paciente).order_by(Paciente.nombre_completo).all()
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

        dia_agenda = dia or hoy_iso()
        slots = consultar_slots_dia(db, doctor_id, dia_agenda)

        cita_reprog = None
        slots_reprog = []
        doctor_reprog_id = None
        reprog_param = request.query_params.get("reprog")
        if reprog_param and reprog_param.isdigit():
            cita_reprog = (
                db.query(Cita)
                .options(joinedload(Cita.doctor), joinedload(Cita.paciente))
                .filter(Cita.id == int(reprog_param))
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

        extra.update(
            {
                "doctores": doctores,
                "pacientes": pacientes,
                "proximas": proximas,
                "historial": historial,
                "slots": slots,
                "doctor_agenda": doctor_id,
                "dia_agenda": dia_agenda,
                "cita_reprog": cita_reprog,
                "doctor_reprog_id": doctor_reprog_id,
                "slots_reprog": slots_reprog,
                "especialidad_cita": especialidad,
            }
        )

    elif seccion == "pagos":
        pagos = (
            db.query(Pago)
            .options(
                joinedload(Pago.cita).joinedload(Cita.paciente),
                joinedload(Pago.cita).joinedload(Cita.doctor),
            )
            .order_by(Pago.id.desc())
            .all()
        )
        extra.update({"pagos": pagos})

    elif seccion == "usuarios":
        cuentas = [
            {"nombre": u["name"], "correo": u["email"], "rol": u["role_label"]}
            for u in list_demo_accounts()
        ]
        extra.update({"cuentas": cuentas})

    return renderizar_panel(
        request,
        "roles/admin.html",
        title=f"{SECCIONES[seccion]} · Proyecto H",
        user=usuario,
        barra_superior="Administración hospitalaria",
        rol_etiqueta="Administrador",
        sidebar_titulo="Módulos",
        ruta_base="/app/admin",
        ruta_marca="/app/admin?seccion=inicio",
        seccion=seccion,
        secciones=SECCIONES,
        hero_eyebrow="Administración",
        hero_titulo=SECCIONES[seccion],
        hero_subtitulo=SUBTITULOS[seccion],
        especialidades=ESPECIALIDADES,
        **extra,
    )


# ---------- DOCTORES ----------
@router.post("/app/admin/doctores/crear")
def admin_crear_doctor(
    request: Request,
    nombre_completo: str = Form(...),
    especialidad: str = Form(...),
    sexo: str = Form(...),
    minutos_consulta: int = Form(30),
    tarifa: float = Form(500),
    telefono: str = Form(""),
    correo: str = Form(""),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    aviso = validar_genero_especialidad(especialidad, sexo_doctor=sexo)
    if aviso:
        guardar_aviso(request, aviso, "error")
        return ir_a("/app/admin?seccion=doctores")

    doctor = Doctor(
        nombre_completo=nombre_completo.strip(),
        especialidad=especialidad,
        sexo=sexo,
        minutos_consulta=30,
        tarifa=tarifa or 500,
        telefono=telefono or None,
        correo=correo or None,
        activo=True,
    )
    db.add(doctor)
    db.flush()
    generar_horarios_aleatorios(db, doctor, reemplazar=True)
    guardar_aviso(
        request,
        f"Doctor creado con horarios aleatorios asignados (Lunes a Viernes): {doctor.nombre_completo}",
    )
    return ir_a("/app/admin?seccion=doctores")


@router.post("/app/admin/doctores/borrar")
def admin_borrar_doctor(
    request: Request,
    doctor_id: int = Form(...),
    redistribuir: str = Form("no"),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        guardar_aviso(request, "Doctor no encontrado", "error")
        return ir_a("/app/admin?seccion=doctores")

    citas = db.query(Cita).filter(Cita.doctor_id == doctor_id).all()
    if citas and redistribuir != "si":
        guardar_aviso(
            request,
            "Este doctor tiene citas. Confirma el borrado con redistribución (marca la casilla).",
            "error",
        )
        return ir_a("/app/admin?seccion=doctores")

    if citas:
        colegas = (
            db.query(Doctor)
            .filter(
                Doctor.id != doctor_id,
                Doctor.activo.is_(True),
                Doctor.especialidad == doctor.especialidad,
            )
            .all()
        )
        if not colegas:
            guardar_aviso(request, "No hay otro doctor de la misma especialidad", "error")
            return ir_a("/app/admin?seccion=doctores")
        for i, cita in enumerate(citas):
            cita.doctor_id = colegas[i % len(colegas)].id

    db.query(BloqueHorario).filter(BloqueHorario.doctor_id == doctor_id).delete(
        synchronize_session=False
    )
    db.query(Doctor).filter(Doctor.id == doctor_id).delete(synchronize_session=False)
    db.commit()
    guardar_aviso(request, "Doctor eliminado")
    return ir_a("/app/admin?seccion=doctores")


# ---------- PACIENTES ----------
@router.post("/app/admin/pacientes/crear")
def admin_crear_paciente(
    request: Request,
    nombre_completo: str = Form(...),
    documento: str = Form(...),
    sexo: str = Form(...),
    telefono: str = Form(""),
    correo: str = Form(""),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    if db.query(Paciente).filter(Paciente.documento == documento.strip()).first():
        guardar_aviso(request, "Ese documento ya está registrado", "error")
        return ir_a("/app/admin?seccion=pacientes")

    paciente = Paciente(
        nombre_completo=nombre_completo.strip(),
        documento=documento.strip(),
        sexo=sexo,
        telefono=telefono or None,
        correo=correo or None,
    )
    db.add(paciente)
    db.commit()
    guardar_aviso(request, f"Paciente creado: {paciente.nombre_completo}")
    return ir_a("/app/admin?seccion=pacientes")


@router.post("/app/admin/pacientes/borrar")
def admin_borrar_paciente(
    request: Request,
    paciente_id: int = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    borrar_paciente_cascada(db, paciente_id)
    guardar_aviso(request, "Paciente eliminado (también sus citas, pagos y recetas)")
    return ir_a("/app/admin?seccion=pacientes")


# ---------- HORARIOS FIJOS (LUNES A VIERNES) ----------
@router.post("/app/admin/horarios/fijo")
def admin_asignar_horario_fijo(
    request: Request,
    doctor_id: int = Form(...),
    dia: str = Form("todos"),
    clave_turno: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        guardar_aviso(request, "Doctor no encontrado", "error")
        return ir_a("/app/admin?seccion=horarios")

    dia_num: int | None = None
    if dia != "todos":
        if not dia.isdigit() or int(dia) not in DIAS_LABORABLES:
            guardar_aviso(request, "Solo se permiten días de Lunes a Viernes", "error")
            return ir_a(f"/app/admin?seccion=horarios&doctor_id={doctor_id}")
        dia_num = int(dia)

    try:
        asignar_turno_fijo(db, doctor, clave_turno=clave_turno, dia_semana=dia_num)
    except ValueError as exc:
        guardar_aviso(request, str(exc), "error")
        return ir_a(f"/app/admin?seccion=horarios&doctor_id={doctor_id}")

    alcance = "Lunes a Viernes" if dia_num is None else DIAS_SEMANA[dia_num]
    guardar_aviso(request, f"Turno fijo asignado ({alcance})")
    return ir_a(f"/app/admin?seccion=horarios&doctor_id={doctor_id}")


@router.post("/app/admin/horarios/aleatorio")
def admin_horarios_aleatorios(
    request: Request,
    doctor_id: int = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        guardar_aviso(request, "Doctor no encontrado", "error")
        return ir_a("/app/admin?seccion=horarios")

    generar_horarios_aleatorios(db, doctor, reemplazar=True)
    guardar_aviso(request, "Horarios fijos sorteados al azar (Lunes a Viernes)")
    return ir_a(f"/app/admin?seccion=horarios&doctor_id={doctor_id}")


@router.post("/app/admin/horarios/borrar")
def admin_borrar_horario(
    request: Request,
    bloque_id: int = Form(...),
    doctor_id: int = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")
    db.query(BloqueHorario).filter(BloqueHorario.id == bloque_id).delete(synchronize_session=False)
    db.commit()
    guardar_aviso(request, "Turno eliminado")
    return ir_a(f"/app/admin?seccion=horarios&doctor_id={doctor_id}")


# ---------- CITAS ----------
@router.post("/app/admin/citas/crear")
def admin_crear_cita(
    request: Request,
    doctor_id: int = Form(...),
    paciente_id: int = Form(...),
    inicio: str = Form(...),
    notas: str = Form(""),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    paciente = db.get(Paciente, paciente_id)
    _cita, error = agendar_cita_panel(
        db,
        doctor_id=doctor_id,
        paciente=paciente,
        inicio_iso=inicio,
        notas=notas,
    )
    if error:
        guardar_aviso(request, error, "error")
    else:
        guardar_aviso(request, "Cita agendada")
    return ir_a("/app/admin?seccion=citas")


@router.post("/app/admin/citas/resultado")
def admin_resultado_cita(
    request: Request,
    cita_id: int = Form(...),
    resultado: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    cita = db.get(Cita, cita_id)
    if not cita:
        guardar_aviso(request, "Cita no encontrada", "error")
        return ir_a("/app/admin?seccion=citas")

    error = aplicar_resultado_cita(db, cita, resultado)
    if error:
        guardar_aviso(request, error, "error")
    else:
        guardar_aviso(request, "Estado de la cita actualizado")
    return ir_a("/app/admin?seccion=citas")


@router.post("/app/admin/citas/cancelar")
def admin_cancelar_cita(
    request: Request,
    cita_id: int = Form(...),
    motivo: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    cita = db.query(Cita).options(joinedload(Cita.pago)).filter(Cita.id == cita_id).first()
    if not cita:
        guardar_aviso(request, "Cita no encontrada", "error")
        return ir_a("/app/admin?seccion=citas")

    cancelar_cita_panel(db, cita, motivo)
    guardar_aviso(request, "Cita cancelada")
    return ir_a("/app/admin?seccion=citas")


@router.post("/app/admin/citas/reprogramar")
def admin_reprogramar_cita(
    request: Request,
    cita_id: int = Form(...),
    doctor_id: int = Form(...),
    inicio: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    cita = (
        db.query(Cita)
        .options(joinedload(Cita.doctor), joinedload(Cita.paciente))
        .filter(Cita.id == cita_id)
        .first()
    )
    error = reprogramar_cita_panel(db, cita=cita, doctor_id=doctor_id, inicio_iso=inicio)
    if error:
        guardar_aviso(request, error, "error")
        return ir_a(f"/app/admin?seccion=citas&reprog={cita_id}")

    guardar_aviso(request, "Cita reprogramada")
    return ir_a("/app/admin?seccion=citas")


# ---------- PAGOS ----------
@router.post("/app/admin/pagos/actualizar")
def admin_actualizar_pago(
    request: Request,
    pago_id: int = Form(...),
    estado: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _es_admin(request):
        return ir_a("/login")

    pago = db.get(Pago, pago_id)
    if not pago:
        guardar_aviso(request, "Pago no encontrado", "error")
        return ir_a("/app/admin?seccion=pagos")

    if estado == "paid":
        pago.estado = EstadoPago.pagado
        pago.metodo = pago.metodo or "cash"
        pago.fecha_pago = datetime.utcnow()
        guardar_aviso(request, "Pago marcado como pagado · la cita pasa al historial")
    elif estado == "exempt":
        pago.estado = EstadoPago.exento
        guardar_aviso(request, "Pago marcado como exento")
    else:
        guardar_aviso(request, "Estado no válido", "error")
        return ir_a("/app/admin?seccion=pagos")

    db.commit()
    return ir_a("/app/admin?seccion=pagos")
