"""CONSORT Check backend."""


def main() -> None:
    import uvicorn

    uvicorn.run("consort_check_backend.main:app", host="0.0.0.0", port=8000, reload=True)
