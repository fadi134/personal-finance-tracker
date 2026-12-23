from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.exceptions.handlers import register_exception_handlers
from app.api.routes import (
    transactions,
    import_routes,
    pdf_import,
    dashboard,
    budgets,
    financial_assistant,
    digital_twin,
    auth,
)

app = FastAPI(
    title="Personal Finance Tracker",
    version="1.0.0"
)
origins = [
    "http://localhost:5173",
]

register_exception_handlers(app)

# CORS remains outside the error boundary so error responses carry CORS headers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(transactions.router)
app.include_router(import_routes.router)
app.include_router(pdf_import.router)
app.include_router(dashboard.router)
app.include_router(budgets.router)
app.include_router(financial_assistant.router)
app.include_router(digital_twin.router)


@app.get("/")
def home():
    return {
        "message": "Backend is running successfully!"
    }