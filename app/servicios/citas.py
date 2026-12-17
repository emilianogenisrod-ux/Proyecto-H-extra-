"""Operaciones de negocio de citas reutilizadas por los paneles HTML (Admin, Doctor y Paciente)."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session, joinedload

from app.base_datos.modelos import Cita, Doctor, EstadoCita, EstadoPago, Paciente, Pago, Receta
from app.servicios.disponibilidad import (
    ahora_mexico,
    fecha_agenda_valida,
    generar_espacios_libres,
    horario_disponible,
)
from app.servicios.especialidades import validar_genero_especialidad


def cita_es_proxima(cita: Cita) -> bool:
    """True si la cita está programada, aún no está pagada y su hora es futura en CDMX."""
    if cita.estado.value != "scheduled":
        return False
    if cita.pago and cita.pago.estado.value == "paid":
        return False
    return cita.inicio >= ahora_mexico()


def separar_citas(citas: list[Cita]) -> tuple[list[Cita], list[Cita]]:
    """Separa una lista de citas en (próximas ordenadas por fecha ascendente, historial)."""
    proximas = sorted((c for c in citas if cita_es_proxima(c)), key=lambda c: c.inicio)
    historial = [c for c in citas if not cita_es_proxima(c)]
    return proximas, historial


def paciente_tiene_cita_proxima(db: Session, paciente_id: int) -> Cita | None:
    """Devuelve la cita próxima activa del paciente si ya tiene una (regla: máximo 1)."""
    citas = (
        db.query(Cita)
        .options(joinedload(Cita.pago))
        .filter(Cita.paciente_id == paciente_id, Cita.estado == EstadoCita.programada)
        .all()
    )
    for c in citas:
        if cita_es_proxima(c):
            return c
    return None


def consultar_slots_dia(
    db: Session,
    doctor_id: int | None,
    dia_texto: str | None,
    excluir_cita_id: int | None = None,
) -> list[tuple[datetime, datetime]]:
    """Calcula los horarios libres de un doctor para una fecha YYYY-MM-DD."""
    if not doctor_id or not dia_texto:
        return []
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        return []
    try:
        fecha = datetime.strptime(dia_texto, "%Y-%m-%d").date()
    except ValueError:
        fecha = ahora_mexico().date()
    return generar_espacios_libres(db, doctor, fecha, excluir_cita_id=excluir_cita_id)


def agendar_cita_panel(
    db: Session,
    *,
    doctor_id: int,
    paciente: Paciente | None,
    inicio_iso: str,
    notas: str = "",
    mensaje_cita_duplicada: str = "Ese paciente ya tiene una cita próxima",
) -> tuple[Cita | None, str | None]:
    """Valida reglas de agenda y crea la Cita + Pago pendiente. Devuelve (cita, error)."""
    doctor = db.get(Doctor, doctor_id)
    if not doctor or not doctor.activo:
        return None, "Doctor no disponible"
    if not paciente:
        return None, "Paciente no encontrado"

    if paciente_tiene_cita_proxima(db, paciente.id):
        return None, mensaje_cita_duplicada

    try:
        ini = datetime.fromisoformat(inicio_iso)
    except ValueError:
        return None, "Horario inválido"

    error_fecha = fecha_agenda_valida(ini)
    if error_fecha:
        return None, error_fecha

    error_genero = validar_genero_especialidad(
        doctor.especialidad, sexo_doctor=doctor.sexo, sexo_paciente=paciente.sexo
    )
    if error_genero:
        return None, error_genero

    fin = ini + timedelta(minutes=doctor.minutos_consulta)
    if not horario_disponible(db, doctor, ini, fin):
        return None, "Ese horario ya no está libre"

    cita = Cita(
        doctor_id=doctor.id,
        paciente_id=paciente.id,
        inicio=ini,
        fin=fin,
        estado=EstadoCita.programada,
        notas=notas.strip() or None,
    )
    db.add(cita)
    db.flush()
    db.add(Pago(cita_id=cita.id, monto=doctor.tarifa, estado=EstadoPago.pendiente))
    db.commit()
    return cita, None


def reprogramar_cita_panel(
    db: Session,
    *,
    cita: Cita | None,
    doctor_id: int,
    inicio_iso: str,
) -> str | None:
    """Valida y reprograma una cita existente. Devuelve mensaje de error o None si tuvo éxito."""
    doctor = db.get(Doctor, doctor_id)
    if not cita or not doctor:
        return "Datos incompletos"

    if cita.estado in (EstadoCita.cancelada, EstadoCita.completada):
        return "No se puede reprogramar una cita cancelada o ya realizada"

    if cita.estado == EstadoCita.doctor_ausente and doctor_id == cita.doctor_id:
        return "Elige otro doctor (el anterior faltó)"

    if cita.doctor and doctor.especialidad != cita.doctor.especialidad:
        return "Debe ser la misma especialidad"

    error_genero = validar_genero_especialidad(
        doctor.especialidad,
        sexo_doctor=doctor.sexo,
        sexo_paciente=cita.paciente.sexo if cita.paciente else None,
    )
    if error_genero:
        return error_genero

    try:
        ini = datetime.fromisoformat(inicio_iso)
    except ValueError:
        return "Horario inválido"

    error_fecha = fecha_agenda_valida(ini)
    if error_fecha:
        return error_fecha

    fin = ini + timedelta(minutes=doctor.minutos_consulta)
    if not horario_disponible(db, doctor, ini, fin, excluir_cita_id=cita.id):
        return "Ese horario no está libre"

    cita.doctor_id = doctor.id
    cita.inicio = ini
    cita.fin = fin
    if cita.estado in (EstadoCita.no_asistio, EstadoCita.doctor_ausente):
        cita.estado = EstadoCita.programada
    db.commit()
    return None


def aplicar_resultado_cita(db: Session, cita: Cita, resultado: str) -> str | None:
    """Actualiza el desenlace de una cita (realizada, paciente tarde o doctor ausente)."""
    if cita.estado != EstadoCita.programada:
        return "Esta cita ya no está programada"
    if resultado == "completed":
        cita.estado = EstadoCita.completada
        if cita.pago and cita.pago.estado == EstadoPago.pendiente:
            cita.pago.estado = EstadoPago.pagado
            cita.pago.metodo = cita.pago.metodo or "cash"
            cita.pago.fecha_pago = datetime.utcnow()
    elif resultado == "patient_late":
        cita.estado = EstadoCita.no_asistio
    elif resultado == "doctor_absent":
        cita.estado = EstadoCita.doctor_ausente
    else:
        return "Resultado no válido"

    db.commit()
    return None


def cancelar_cita_panel(db: Session, cita: Cita, motivo: str) -> None:
    """Cancela una cita y ajusta el estado de su pago (reembolso o exento)."""
    cita.estado = EstadoCita.cancelada
    cita.motivo_cancelacion = motivo.strip()
    cita.cancelada_en = datetime.utcnow()
    if cita.pago:
        if cita.pago.estado == EstadoPago.pagado:
            cita.pago.estado = EstadoPago.devolucion
        elif cita.pago.estado == EstadoPago.pendiente:
            cita.pago.estado = EstadoPago.exento
    db.commit()


def borrar_paciente_cascada(db: Session, paciente_id: int) -> None:
    """Elimina recetas, pagos, citas y finalmente al paciente respetando llaves foráneas."""
    cita_ids = [r[0] for r in db.query(Cita.id).filter(Cita.paciente_id == paciente_id).all()]
    if cita_ids:
        db.query(Receta).filter(Receta.cita_id.in_(cita_ids)).delete(synchronize_session=False)
        db.query(Pago).filter(Pago.cita_id.in_(cita_ids)).delete(synchronize_session=False)
        db.query(Cita).filter(Cita.paciente_id == paciente_id).delete(synchronize_session=False)
    db.query(Paciente).filter(Paciente.id == paciente_id).delete(synchronize_session=False)
    db.commit()
