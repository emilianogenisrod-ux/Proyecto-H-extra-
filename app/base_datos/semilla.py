"""Carga de datos iniciales si la base de datos arranca vacía (3 doctores y 2 pacientes por especialidad)."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.base_datos.modelos import Cita, Doctor, EstadoCita, EstadoPago, Paciente, Pago
from app.servicios.horarios import generar_horarios_aleatorios


def seed_if_empty(db: Session) -> None:
    if db.query(Doctor).count() > 0:
        return

    datos_doctores = [
        # Medicina General (3)
        ("Dr. Javier Mendoza", "Medicina General", "M", 500.0, "555-1101", "javier.mendoza@hospital.mx"),
        ("Dra. Claudia Navarro", "Medicina General", "F", 500.0, "555-1102", "claudia.navarro@hospital.mx"),
        ("Dr. Ricardo Salazar", "Medicina General", "M", 550.0, "555-1103", "ricardo.salazar@hospital.mx"),
        # Pediatría (3)
        ("Dra. Valeria Ortiz", "Pediatría", "F", 600.0, "555-1201", "valeria.ortiz@hospital.mx"),
        ("Dr. Fernando Castillo", "Pediatría", "M", 600.0, "555-1202", "fernando.castillo@hospital.mx"),
        ("Dra. Mariana Delgado", "Pediatría", "F", 650.0, "555-1203", "mariana.delgado@hospital.mx"),
        # Ginecología (3 — solo doctoras sexo F)
        ("Dra. Gabriela Reyes", "Ginecología", "F", 750.0, "555-1301", "gabriela.reyes@hospital.mx"),
        ("Dra. Patricia Morales", "Ginecología", "F", 750.0, "555-1302", "patricia.morales@hospital.mx"),
        ("Dra. Lucía Herrera", "Ginecología", "F", 800.0, "555-1303", "lucia.herrera@hospital.mx"),
        # Dermatología (3)
        ("Dra. Andrea Fuentes", "Dermatología", "F", 700.0, "555-1401", "andrea.fuentes@hospital.mx"),
        ("Dr. Alejandro Vargas", "Dermatología", "M", 700.0, "555-1402", "alejandro.vargas@hospital.mx"),
        ("Dra. Daniela Paredes", "Dermatología", "F", 750.0, "555-1403", "daniela.paredes@hospital.mx"),
    ]

    doctores: list[Doctor] = []
    for nombre, esp, sexo, tarifa, tel, correo in datos_doctores:
        doctor = Doctor(
            nombre_completo=nombre,
            especialidad=esp,
            sexo=sexo,
            minutos_consulta=30,
            tarifa=tarifa,
            telefono=tel,
            correo=correo,
            activo=True,
        )
        db.add(doctor)
        db.flush()
        generar_horarios_aleatorios(db, doctor, reemplazar=True)
        doctores.append(doctor)

    datos_pacientes = [
        # Medicina General (2)
        ("Luis Alberto Romero", "PAC-MG-01", "M", "555-2101", "luis.romero@correo.mx"),
        ("Elena Guadalupe Cruz", "PAC-MG-02", "F", "555-2102", "elena.cruz@correo.mx"),
        # Pediatría (2)
        ("Mateo Sánchez Ríos", "PAC-PED-01", "M", "555-2201", "mateo.sanchez@correo.mx"),
        ("Camila Flores Vega", "PAC-PED-02", "F", "555-2202", "camila.flores@correo.mx"),
        # Ginecología (2 — mujeres sexo F)
        ("Andrea Jiménez Soto", "PAC-GIN-01", "F", "555-2301", "andrea.jimenez@correo.mx"),
        ("Mónica Aguilar León", "PAC-GIN-02", "F", "555-2302", "monica.aguilar@correo.mx"),
        # Dermatología (2)
        ("Diego Hernández Luna", "PAC-DER-01", "M", "555-2401", "diego.hernandez@correo.mx"),
        ("Paola Estrada Campos", "PAC-DER-02", "F", "555-2402", "paola.estrada@correo.mx"),
    ]

    pacientes: list[Paciente] = []
    for nombre, doc, sexo, tel, correo in datos_pacientes:
        paciente = Paciente(
            nombre_completo=nombre,
            documento=doc,
            sexo=sexo,
            telefono=tel,
            correo=correo,
        )
        db.add(paciente)
        pacientes.append(paciente)
    db.flush()

    hoy = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    lunes = hoy + timedelta(days=(7 - hoy.weekday()) % 7 or 7)

    cita1_inicio = lunes.replace(hour=10, minute=0)
    cita1 = Cita(
        doctor_id=doctores[0].id,
        paciente_id=pacientes[0].id,
        inicio=cita1_inicio,
        fin=cita1_inicio + timedelta(minutes=30),
        estado=EstadoCita.programada,
        notas="Consulta de medicina general",
    )
    db.add(cita1)
    db.flush()
    db.add(
        Pago(
            cita_id=cita1.id,
            monto=doctores[0].tarifa,
            estado=EstadoPago.pendiente,
        )
    )
    db.commit()
