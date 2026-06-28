from fastapi import FastAPI

app = FastAPI(
    title="Medical Telegram Warehouse API",
    description="Analytical API over the medical_warehouse data warehouse.",
    version="0.1.0",
)


@app.get("/health")
def health_check():
    return {"status": "ok"}
