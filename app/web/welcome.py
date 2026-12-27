"""The public page at the bare address. Loading it uses no database and shows no customer data."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.web.pages import pages

router = APIRouter(include_in_schema=False)


@router.head("/")
@router.get("/")
def welcome(request: Request) -> HTMLResponse:
    return pages.TemplateResponse(request, "welcome.html")
