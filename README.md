# Proyecto-H — Gestor de Citas Hospitalarias

Aplicación web en **Python (FastAPI y HTML con Jinja2)** para la gestión de citas médicas, turnos de doctores, control de pagos y emisión de recetas clínicas.

## Enlace del sistema

- **Abrir en línea:** https://proyecto-h.iagentek.com.mx/login

## Funcionalidades principales

- **Roles con acceso independiente:** Administrador, Doctor, Paciente y Dirección.
- **Doctores y horarios fijos (Lunes a Viernes):** Alta de doctores por especialidad con asignación automática de turnos fijos de 2 horas (consultas de 30 minutos).
- **Gestión de citas y pagos:** Agendar citas validando disponibilidad, marcar resultado (`Realizada`, `Paciente tarde`, `Doctor ausente`), reagendar y llevar el historial.
- **Receta médica (`/app/receta/{cita_id}`):** Emisión y edición de diagnóstico, medicamentos e indicaciones por parte del doctor o administrador, con consulta en modo lectura e impresión para el paciente.

## Estructura general

```text
proyecto-H/
├── app/
│   ├── main.py          # Punto de entrada del servidor y login
│   ├── base_datos/      # Conexión y definición de tablas
│   ├── seguridad/       # Roles, usuarios y sesiones
│   ├── servicios/       # Reglas de citas, horarios y disponibilidad
│   ├── vistas/          # Pantallas por rol y vista de recetas
│   ├── templates/       # Plantillas HTML
│   └── static/          # Estilos CSS y recursos visuales
└── sql/                 # Esquema de base de datos
```

## Ejecución local

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Abrir en el navegador: http://127.0.0.1:8000/login
