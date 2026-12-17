"""Catálogo de turnos fijos (Lunes a Viernes) y asignación aleatoria para doctores.

Cada turno fijo dura 2 horas (4 consultas de 30 minutos por día) para mantener
una agenda ligera, ordenada y únicamente en días hábiles (Lunes a Viernes).
"""

from __future__ import annotations

import random
from datetime import time

from sqlalchemy.orm import Session

from app.base_datos.modelos import BloqueHorario, Doctor

# Días hábiles permitidos: 0 = Lunes ... 4 = Viernes
DIAS_LABORABLES: tuple[int, ...] = (0, 1, 2, 3, 4)

# Catálogo cerrado de horarios fijos (clave -> etiqueta, hora_inicio, hora_fin)
TURNOS_FIJOS: dict[str, tuple[str, time, time]] = {
    "matutino_1": ("Mañana 1 · 08:00 – 10:00", time(8, 0), time(10, 0)),
    "matutino_2": ("Mañana 2 · 10:00 – 12:00", time(10, 0), time(12, 0)),
    "vespertino_1": ("Tarde 1 · 13:00 – 15:00", time(13, 0), time(15, 0)),
    "vespertino_2": ("Tarde 2 · 16:00 – 18:00", time(16, 0), time(18, 0)),
}

LISTA_TURNOS: list[tuple[time, time]] = [
    (ini, fin) for _etiqueta, ini, fin in TURNOS_FIJOS.values()
]


def _se_traslapan(a_ini: time, a_fin: time, b_ini: time, b_fin: time) -> bool:
    return a_ini < b_fin and b_ini < a_fin


def _contar_choques(
    dia: int,
    ini: time,
    fin: time,
    ocupados: list[BloqueHorario],
) -> int:
    return sum(
        1
        for b in ocupados
        if b.dia_semana == dia and _se_traslapan(ini, fin, b.hora_inicio, b.hora_fin)
    )


def asignar_turno_fijo(
    db: Session,
    doctor: Doctor,
    *,
    clave_turno: str,
    dia_semana: int | None = None,
) -> list[BloqueHorario]:
    """Asigna un turno fijo del catálogo en un día hábil (0-4) o en toda la semana (Lun-Vie)."""
    if clave_turno not in TURNOS_FIJOS:
        raise ValueError("Selecciona un turno fijo válido")

    _etiqueta, hora_inicio, hora_fin = TURNOS_FIJOS[clave_turno]

    if dia_semana is None:
        dias_objetivo = list(DIAS_LABORABLES)
    else:
        if dia_semana not in DIAS_LABORABLES:
            raise ValueError("Solo se permiten días de Lunes a Viernes")
        dias_objetivo = [dia_semana]

    # Reemplaza únicamente los días seleccionados (1 turno fijo por día, sin duplicar ni dejar Sáb/Dom)
    (
        db.query(BloqueHorario)
        .filter(
            BloqueHorario.doctor_id == doctor.id,
            BloqueHorario.dia_semana.in_(dias_objetivo + [5, 6]),
        )
        .delete(synchronize_session=False)
    )
    db.flush()

    creados: list[BloqueHorario] = []
    for dia in dias_objetivo:
        bloque = BloqueHorario(
            doctor_id=doctor.id,
            dia_semana=dia,
            hora_inicio=hora_inicio,
            hora_fin=hora_fin,
        )
        db.add(bloque)
        creados.append(bloque)

    db.commit()
    return creados


def generar_horarios_aleatorios(
    db: Session,
    doctor: Doctor,
    reemplazar: bool = False,
) -> list[BloqueHorario]:
    """Asigna al azar 1 turno fijo por día de Lunes a Viernes, repartiendo carga entre doctores."""
    existentes = db.query(BloqueHorario).filter(BloqueHorario.doctor_id == doctor.id).count()
    if existentes and not reemplazar:
        raise ValueError("El doctor ya tiene horarios. Usa reemplazar=true para regenerarlos.")

    if reemplazar and existentes:
        db.query(BloqueHorario).filter(BloqueHorario.doctor_id == doctor.id).delete(
            synchronize_session=False
        )
        db.flush()

    ocupados = (
        db.query(BloqueHorario)
        .join(Doctor, Doctor.id == BloqueHorario.doctor_id)
        .filter(BloqueHorario.doctor_id != doctor.id, Doctor.activo.is_(True))
        .all()
    )

    creados: list[BloqueHorario] = []
    for dia in DIAS_LABORABLES:
        # Calcula choques de cada turno fijo en ese día y elige al azar entre los más despejados
        opciones = [
            (_contar_choques(dia, ini, fin, ocupados), ini, fin)
            for ini, fin in LISTA_TURNOS
        ]
        menor_choque = min(op[0] for op in opciones)
        mejores = [(ini, fin) for choques, ini, fin in opciones if choques == menor_choque]
        # Mezcla con azar real para que no todos los días queden idénticos
        if len(mejores) == 1 and len(LISTA_TURNOS) > 1 and random.random() < 0.35:
            ini, fin = random.choice(LISTA_TURNOS)
        else:
            ini, fin = random.choice(mejores)

        bloque = BloqueHorario(
            doctor_id=doctor.id,
            dia_semana=dia,
            hora_inicio=ini,
            hora_fin=fin,
        )
        db.add(bloque)
        creados.append(bloque)

    db.commit()
    for bloque in creados:
        db.refresh(bloque)
    return creados
