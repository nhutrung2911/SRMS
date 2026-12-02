@echo off
start cmd /k "cd fastapi_backend && .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload"
start cmd /k "cd project && npm run dev"
