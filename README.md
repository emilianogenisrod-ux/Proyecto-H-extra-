# Proyecto-H — Gestor de Citas Hospitalarias

Aplicación web en **Python (FastAPI y HTML con Jinja2)** para la gestión de citas médicas hospitalarias.

## Enlace del sistema

- **Abrir en línea:** https://proyecto-h.iagentek.com.mx/login

## Nueva funcionalidad: Receta Médica (`/app/receta/{cita_id}`)

Extensión desarrollada para permitir la emisión, consulta e impresión de recetas clínicas vinculadas directamente a cada cita médica:

- **Vista dedicada con folio único (`REC-000X`):** Muestra los datos de la consulta, médico tratante, paciente, diagnóstico clínico, medicamentos y dosis, e indicaciones adicionales.
- **Emisión y edición por rol:** Únicamente el **Doctor** asignado a la cita o el **Administrador** pueden crear o actualizar la receta; no se permite emitir recetas en citas canceladas.
- **Cierre rápido de consulta:** Al guardar la receta en una cita programada, el médico puede marcarla como **Realizada** en el mismo paso.
- **Consulta e impresión para el paciente:** El **Paciente** (y **Dirección**) accede a su receta en **modo solo lectura** desde el historial de citas y puede imprimir la hoja clínica limpia desde el botón **Imprimir receta**.

## Ejecución local

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Abrir en el navegador: http://127.0.0.1:8000/login
