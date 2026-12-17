"""Pruebas de las vistas HTML en Python (paneles por rol y vista de Receta Médica)."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as main_module
from app.base_datos.conexion import Base, get_db
from app.base_datos.modelos import (
    BloqueHorario,
    Cita,
    Doctor,
    EstadoCita,
    EstadoPago,
    Paciente,
    Pago,
)
from app.main import app
from app.seguridad.autenticacion import ensure_role_entities
from app.servicios.horarios import DIAS_LABORABLES, LISTA_TURNOS

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture()
def entorno_aislado(monkeypatch):
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(main_module, "SessionLocal", TestingSessionLocal)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestingSessionLocal() as db:
        ensure_role_entities(db)

    yield TestingSessionLocal

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def _entrar(correo: str, clave: str) -> TestClient:
    c = TestClient(app)
    r = c.post("/login", data={"email": correo, "password": clave}, follow_redirects=False)
    assert r.status_code == 303
    return c


def test_admin_panel_python(entorno_aislado):
    c = _entrar("emiliano@farma", "emiliano123")
    r = c.get("/app/admin?seccion=doctores")
    assert r.status_code == 200
    assert "Doctores" in r.text
    assert "Administración" in r.text


def test_doctor_panel_python(entorno_aislado):
    c = _entrar("doctor@farma", "doctor123")
    r = c.get("/app/doctor?seccion=inicio")
    assert r.status_code == 200
    assert "Consultorio" in r.text or "Doctor" in r.text


def test_paciente_panel_python(entorno_aislado):
    c = _entrar("paciente@farma", "paciente123")
    r = c.get("/app/patient?seccion=agendar")
    assert r.status_code == 200
    assert "Agendar" in r.text


def test_director_panel_python(entorno_aislado):
    c = _entrar("director@farma", "director123")
    r = c.get("/app/director?seccion=inicio")
    assert r.status_code == 200
    assert "Direcci" in r.text


def test_flujo_receta_medica_doctor_y_paciente(entorno_aislado):
    with entorno_aislado() as db:
        doctor = db.query(Doctor).filter(Doctor.correo == "doctor@farma").first()
        paciente = db.query(Paciente).filter(Paciente.correo == "paciente@farma").first()
        inicio = datetime.now() + timedelta(days=1)
        cita = Cita(
            doctor_id=doctor.id,
            paciente_id=paciente.id,
            inicio=inicio,
            fin=inicio + timedelta(minutes=30),
            estado=EstadoCita.programada,
        )
        db.add(cita)
        db.flush()
        db.add(Pago(cita_id=cita.id, monto=doctor.tarifa, estado=EstadoPago.pendiente))
        db.commit()
        cita_id = cita.id

    # 1. El doctor abre la vista dedicada de receta y emite diagnóstico + medicamentos
    cliente_doctor = _entrar("doctor@farma", "doctor123")
    vista_inicial = cliente_doctor.get(f"/app/receta/{cita_id}")
    assert vista_inicial.status_code == 200
    assert "Hoja de Receta Médica" in vista_inicial.text
    assert "Emitir receta médica" in vista_inicial.text

    guardar = cliente_doctor.post(
        f"/app/receta/{cita_id}",
        data={
            "diagnostico": "Faringitis aguda",
            "medicamentos": "Amoxicilina 500 mg cada 8 horas por 7 días",
            "indicaciones": "Reposo e hidratación abundante",
            "marcar_realizada": "si",
        },
        follow_redirects=True,
    )
    assert guardar.status_code == 200
    assert "Faringitis aguda" in guardar.text
    assert "Amoxicilina 500 mg" in guardar.text
    assert "Receta médica guardada correctamente" in guardar.text

    # 2. El paciente consulta la receta en modo lectura (sin formulario de edición)
    cliente_paciente = _entrar("paciente@farma", "paciente123")
    vista_paciente = cliente_paciente.get(f"/app/receta/{cita_id}")
    assert vista_paciente.status_code == 200
    assert "Faringitis aguda" in vista_paciente.text
    assert "Editar receta médica" not in vista_paciente.text

    # 3. Un paciente no puede sobrescribir la receta por POST
    intento_paciente = cliente_paciente.post(
        f"/app/receta/{cita_id}",
        data={
            "diagnostico": "Intento no autorizado",
            "medicamentos": "Ninguno",
        },
        follow_redirects=True,
    )
    assert "Solo el médico tratante o el administrador pueden emitir recetas" in intento_paciente.text
    assert "Intento no autorizado" not in intento_paciente.text


def test_no_emitir_receta_en_cita_cancelada(entorno_aislado):
    with entorno_aislado() as db:
        doctor = db.query(Doctor).filter(Doctor.correo == "doctor@farma").first()
        paciente = db.query(Paciente).filter(Paciente.correo == "paciente@farma").first()
        inicio = datetime.now() + timedelta(days=2)
        cita = Cita(
            doctor_id=doctor.id,
            paciente_id=paciente.id,
            inicio=inicio,
            fin=inicio + timedelta(minutes=30),
            estado=EstadoCita.cancelada,
            motivo_cancelacion="Paciente canceló",
        )
        db.add(cita)
        db.commit()
        cita_id = cita.id

    cliente_doctor = _entrar("doctor@farma", "doctor123")
    r = cliente_doctor.post(
        f"/app/receta/{cita_id}",
        data={
            "diagnostico": "No debería guardarse",
            "medicamentos": "Ninguno",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert "No se puede emitir receta en una cita cancelada" in r.text
    assert "No debería guardarse" not in r.text


def test_crear_doctor_asigna_horarios_fijos_aleatorios_lun_vie(entorno_aislado):
    cliente_admin = _entrar("emiliano@farma", "emiliano123")
    r = cliente_admin.post(
        "/app/admin/doctores/crear",
        data={
            "nombre_completo": "Dra. Elena Torres",
            "especialidad": "Pediatría",
            "sexo": "F",
            "tarifa": "650",
            "telefono": "555-7777",
            "correo": "elena@hospital.mx",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert "Dra. Elena Torres" in r.text
    assert "horarios aleatorios asignados" in r.text

    with entorno_aislado() as db:
        doctora = db.query(Doctor).filter(Doctor.correo == "elena@hospital.mx").first()
        assert doctora is not None
        bloques = (
            db.query(BloqueHorario)
            .filter(BloqueHorario.doctor_id == doctora.id)
            .order_by(BloqueHorario.dia_semana)
            .all()
        )
        assert [b.dia_semana for b in bloques] == list(DIAS_LABORABLES)
        for b in bloques:
            assert (b.hora_inicio, b.hora_fin) in LISTA_TURNOS

    # Configurar un turno fijo específico para toda la semana (Lunes a Viernes)
    r_fijo = cliente_admin.post(
        "/app/admin/horarios/fijo",
        data={
            "doctor_id": str(doctora.id),
            "dia": "todos",
            "clave_turno": "vespertino_1",
        },
        follow_redirects=True,
    )
    assert r_fijo.status_code == 200
    assert "Turno fijo asignado" in r_fijo.text
    assert "13:00 – 15:00" in r_fijo.text


def test_acciones_cita_pasada_y_reagendar(entorno_aislado):
    with entorno_aislado() as db:
        doctor = db.query(Doctor).filter(Doctor.correo == "doctor@farma").first()
        paciente = db.query(Paciente).filter(Paciente.correo == "paciente@farma").first()
        ayer = datetime.now() - timedelta(days=1)

        c1 = Cita(
            doctor_id=doctor.id,
            paciente_id=paciente.id,
            inicio=ayer,
            fin=ayer + timedelta(minutes=30),
            estado=EstadoCita.programada,
        )
        c2 = Cita(
            doctor_id=doctor.id,
            paciente_id=paciente.id,
            inicio=ayer - timedelta(days=1),
            fin=ayer - timedelta(days=1) + timedelta(minutes=30),
            estado=EstadoCita.no_asistio,
        )
        c3 = Cita(
            doctor_id=doctor.id,
            paciente_id=paciente.id,
            inicio=ayer - timedelta(days=2),
            fin=ayer - timedelta(days=2) + timedelta(minutes=30),
            estado=EstadoCita.programada,
        )
        db.add_all([c1, c2, c3])
        db.flush()
        db.add_all(
            [
                Pago(cita_id=c1.id, monto=doctor.tarifa, estado=EstadoPago.pendiente),
                Pago(cita_id=c2.id, monto=doctor.tarifa, estado=EstadoPago.pendiente),
                Pago(cita_id=c3.id, monto=doctor.tarifa, estado=EstadoPago.pagado),
            ]
        )
        db.commit()

    cliente_paciente = _entrar("paciente@farma", "paciente123")
    r_pac = cliente_paciente.get("/app/patient?seccion=citas")
    assert r_pac.status_code == 200
    assert "Llegué tarde" in r_pac.text
    assert "Doctor no llegó" in r_pac.text
    assert "Reagendar cita" in r_pac.text
    assert "Pagada" in r_pac.text

    cliente_doctor = _entrar("doctor@farma", "doctor123")
    r_doc = cliente_doctor.get("/app/doctor?seccion=citas")
    assert r_doc.status_code == 200
    assert "Paciente tarde" in r_doc.text



