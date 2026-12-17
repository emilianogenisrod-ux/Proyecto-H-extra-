# Proyecto-H — Gestor de Citas Hospitalarias

Sistema web hecho en Python (FastAPI y plantillas HTML con Jinja2) para administrar citas médicas de un hospital.

## Página en línea

https://proyecto-h.iagentek.com.mx/login

## Función nueva del extraordinario

Para el extraordinario agregué un apartado nuevo de **Receta Médica**, pensado para que cada cita pueda tener su propia receta guardada dentro del sistema.

Cuando un doctor atiende una cita (o desde la cuenta de administrador), puede entrar a la pantalla de receta de esa consulta y llenar el diagnóstico, los medicamentos y las indicaciones para el paciente. Si la cita todavía está pendiente, ahí mismo trae una casilla para marcarla como realizada al guardar. Si la cita ya fue cancelada, el sistema no deja crear la receta.

Por el lado del paciente, en su lista de citas le aparece el botón para abrir y leer su receta, pero sin opciones para modificarla. El director también puede ver las recetas en modo lectura.

## Cómo correrlo en local

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Después abre en tu navegador: http://127.0.0.1:8000/login
