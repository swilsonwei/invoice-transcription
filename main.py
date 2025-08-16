from __future__ import annotations

from datetime import date, datetime
from typing import Generator, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, condecimal
from sqlalchemy import Date, DateTime, Text
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


# -------------------------------
# Database setup
# -------------------------------


class Base(DeclarativeBase):
    pass


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(index=True)
    amount: Mapped[float] = mapped_column()
    currency: Mapped[str] = mapped_column(default="USD")
    status: Mapped[str] = mapped_column(default="draft")
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(index=True)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


DATABASE_URL = "sqlite:///./app.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


# -------------------------------
# Schemas
# -------------------------------


class InvoiceBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    amount: condecimal(gt=-1, max_digits=12, decimal_places=2) | float
    currency: str = Field(default="USD", min_length=1, max_length=8)
    status: str = Field(default="draft", min_length=1, max_length=32)
    due_date: Optional[date] = None
    description: Optional[str] = None


class InvoiceCreate(InvoiceBase):
    pass


class InvoiceUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    amount: Optional[condecimal(gt=-1, max_digits=12, decimal_places=2) | float] = None
    currency: Optional[str] = Field(default=None, min_length=1, max_length=8)
    status: Optional[str] = Field(default=None, min_length=1, max_length=32)
    due_date: Optional[date] = None
    description: Optional[str] = None


class InvoiceRead(InvoiceBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TranscriptBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)


class TranscriptCreate(TranscriptBase):
    pass


class TranscriptUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content: Optional[str] = Field(default=None, min_length=1)


class TranscriptRead(TranscriptBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# -------------------------------
# FastAPI app
# -------------------------------


app = FastAPI(title="SmartOrg - Invoicing & Transcriber")

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# ------------- HTML PAGES -------------


@app.get("/", response_class=HTMLResponse)
def read_index(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "app_name": "SmartOrg",
        },
    )


@app.get("/invoices", response_class=HTMLResponse)
def read_invoices_page(request: Request):
    return templates.TemplateResponse(
        "invoices.html",
        {
            "request": request,
            "app_name": "SmartOrg",
        },
    )


@app.get("/transcripts", response_class=HTMLResponse)
def read_transcripts_page(request: Request):
    return templates.TemplateResponse(
        "transcripts.html",
        {
            "request": request,
            "app_name": "SmartOrg",
        },
    )


# ------------- INVOICE REST API -------------


@app.get("/api/invoices", response_model=List[InvoiceRead])
def list_invoices(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    invoices = db.query(Invoice).order_by(Invoice.id.desc()).offset(skip).limit(limit).all()
    return invoices


@app.get("/api/invoices/{invoice_id}", response_model=InvoiceRead)
def get_invoice(invoice_id: int, db: Session = Depends(get_db)):
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return invoice


@app.post("/api/invoices", response_model=InvoiceRead, status_code=201)
def create_invoice(payload: InvoiceCreate, db: Session = Depends(get_db)):
    invoice = Invoice(
        title=payload.title,
        amount=float(payload.amount),
        currency=payload.currency,
        status=payload.status,
        due_date=payload.due_date,
        description=payload.description,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


@app.put("/api/invoices/{invoice_id}", response_model=InvoiceRead)
def update_invoice(invoice_id: int, payload: InvoiceUpdate, db: Session = Depends(get_db)):
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    for field_name, field_value in payload.model_dump(exclude_unset=True).items():
        setattr(invoice, field_name, float(field_value) if field_name == "amount" and field_value is not None else field_value)

    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice


@app.delete("/api/invoices/{invoice_id}", status_code=204)
def delete_invoice(invoice_id: int, db: Session = Depends(get_db)):
    invoice = db.get(Invoice, invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    db.delete(invoice)
    db.commit()
    return HTMLResponse(status_code=204)


# ------------- TRANSCRIPT REST API -------------


@app.get("/api/transcripts", response_model=List[TranscriptRead])
def list_transcripts(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    transcripts = (
        db.query(Transcript).order_by(Transcript.id.desc()).offset(skip).limit(limit).all()
    )
    return transcripts


@app.get("/api/transcripts/{transcript_id}", response_model=TranscriptRead)
def get_transcript(transcript_id: int, db: Session = Depends(get_db)):
    transcript = db.get(Transcript, transcript_id)
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return transcript


@app.post("/api/transcripts", response_model=TranscriptRead, status_code=201)
def create_transcript(payload: TranscriptCreate, db: Session = Depends(get_db)):
    transcript = Transcript(title=payload.title, content=payload.content)
    db.add(transcript)
    db.commit()
    db.refresh(transcript)
    return transcript


@app.put("/api/transcripts/{transcript_id}", response_model=TranscriptRead)
def update_transcript(transcript_id: int, payload: TranscriptUpdate, db: Session = Depends(get_db)):
    transcript = db.get(Transcript, transcript_id)
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not found")

    for field_name, field_value in payload.model_dump(exclude_unset=True).items():
        setattr(transcript, field_name, field_value)

    db.add(transcript)
    db.commit()
    db.refresh(transcript)
    return transcript


@app.delete("/api/transcripts/{transcript_id}", status_code=204)
def delete_transcript(transcript_id: int, db: Session = Depends(get_db)):
    transcript = db.get(Transcript, transcript_id)
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not found")
    db.delete(transcript)
    db.commit()
    return HTMLResponse(status_code=204)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)


