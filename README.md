# Proyecto-H — Gestor de Citas Hospitalarias

Aplicación web para citas médicas y emisión de recetas clínicas construida con **Python, FastAPI, SQLAlchemy 2, Pydantic v2 y Jinja2**.

## Enlaces

- **Sistema en línea:** https://proyecto-h.iagentek.com.mx/login
- **Repositorio:** https://github.com/emilianogenisrod-ux/Proyecto-H-extra-

## Tecnologías

| Capa | Tecnología |
|------|------------|
| Backend | Python · FastAPI · Uvicorn |
| ORM | SQLAlchemy 2 |
| Plantillas HTML | Jinja2 |
| BD (local) | SQLite (`data/hospital.db`) |
| BD (producción) | PostgreSQL |
| Archivos | MinIO / carpeta `media/` |

## Mapa de carpetas (dónde está cada cosa)

```text
proyecto-H/
├── app/
│   ├── main.py                 # Punto de entrada: inicia FastAPI, login y sesión
│   ├── config.py               # Lee las variables de configuración (.env)
│   │
│   ├── base_datos/             # 1. TODO LO DE BASE DE DATOS
│   │   ├── conexion.py         #    Conexión SQLAlchemy y creación de tablas
│   │   ├── modelos.py          #    Tablas: Doctor, Paciente, BloqueHorario, Cita, Pago, Receta
│   │   └── semilla.py          #    Datos iniciales de ejemplo si la BD está vacía
│   │
│   ├── seguridad/              # 2. LOGIN, ROLES Y CONTRASEÑAS
│   │   ├── autenticacion.py    #    Inicio de sesión y permisos por rol
│   │   ├── usuarios.py         #    Catálogo de cuentas (admin, director, doctor, paciente)
│   │   └── claves.py           #    Verificación segura de contraseñas
│   │
│   ├── servicios/              # 3. REGLAS DEL HOSPITAL (LÓGICA DE NEGOCIO)
│   │   ├── citas.py            #    Agendar, reprogramar, cancelar y resultados de citas
│   │   ├── disponibilidad.py   #    Cálculo de espacios libres y reloj Ciudad de México
│   │   ├── horarios.py         #    4 turnos fijos (Lun–Vie) y sorteo aleatorio para doctores
│   │   ├── especialidades.py   #    Especialidades médicas y validación de género
│   │   └── almacenamiento.py   #    Cliente MinIO para avatares/archivos
│   │
│   ├── vistas/                 # 4. PANTALLAS WEB HTML (GET muestra, POST guarda)
│   │   ├── utilidades.py       #    Formato de fechas, avisos y motor Jinja2
│   │   ├── admin.py            #    Panel Administrador (/app/admin)
│   │   ├── doctor.py           #    Panel Doctor (/app/doctor)
│   │   ├── paciente.py         #    Portal Paciente (/app/patient)
│   │   ├── director.py         #    Panel Dirección (/app/director)
│   │   └── receta.py           #    Hoja y emisión de Receta Médica (/app/receta/{cita_id})
│   │
│   ├── api/                    # 5. RUTAS REST JSON (/api/*)
│   │   ├── esquemas.py         #    Modelos Pydantic de validación
│   │   └── citas.py, doctores.py, pacientes.py, horarios.py, pagos.py, medios.py
│   │
│   ├── templates/              # 6. ARCHIVOS HTML (Jinja2)
│   │   ├── base_panel.html     #    Diseño base compartido por todos los paneles
│   │   ├── login.html, loading.html, error.html
│   │   ├── partials/profile_menu.html
│   │   └── roles/ (admin.html, doctor.html, paciente.html, director.html, receta.html)
│   │
│   └── static/                 # 7. ESTILOS CSS, JS DEL PERFIL Y VIDEO DEL LOGIN
│       ├── css/ (master.css, styles.css)
│       ├── js/profile-menu.js
│       └── video/login-bg.mp4
│
├── sql/                        # Scripts SQL de PostgreSQL (esquema hospital-*)
├── tests/                      # Pruebas automatizadas (test_api.py, test_vistas_python.py)
├── deploy/                     # Configuración Docker Swarm y scripts de despliegue VPS
├── docs/                       # Diagramas y reportes del proyecto
├── data/                       # Base de datos local (hospital.db)
└── media/                      # Archivos subidos localmente (avatares, imágenes)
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

## Pruebas

```powershell
pytest -v
```
