from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.exceptions.handlers import register_exception_handlers
from app.database.init_db import create_tables
from app.api.routes import (
    transactions,
    import_routes,
    pdf_import,
    dashboard,
    auth,
)

app = FastAPI(
    title="Personal Finance Tracker",
    version="1.0.0"
)
origins = [
    "http://localhost:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
create_tables()

app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(import_routes.router)
app.include_router(pdf_import.router)
app.include_router(dashboard.router)
register_exception_handlers(app)


@app.get("/")
def home():
    return {
        "message": "Backend is running successfully!"
    }