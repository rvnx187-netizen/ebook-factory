# 03 — Agendamentos

Agenda local para registrar atendimentos e evitar horários duplicados.

Execute `python -m uvicorn agenda_app.main:app --reload` nesta pasta e abra `http://127.0.0.1:8000`.

Inclui CRUD de agendamentos, validação de data/horário, estados `scheduled`, `done` e `cancelled`, além de bloqueio de conflito para o mesmo horário.
