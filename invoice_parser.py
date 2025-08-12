"""
Invoice Parser using LlamaIndex for intelligent PDF extraction
"""
import json
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from loguru import logger

from llama_index.readers.file.docs.base import PDFReader
from llama_index.llms.openai import OpenAI

from pydantic import BaseModel, Field, field_validator
from typing import Literal

from config import settings


class InvoiceItem(BaseModel):
    """Model for individual invoice line items"""
    description: str = Field(..., description="Item description")
    quantity: Optional[float] = Field(None, description="Quantity")
    unit_price: Optional[float] = Field(None, description="Unit price")
    total: Optional[float] = Field(None, description="Line total")
    
    @field_validator('total', 'unit_price')
    def validate_amounts(cls, v):
        if v is not None and v < 0:
            raise ValueError("Amount cannot be negative")
        return v


class InvoiceData(BaseModel):
    """Model for extracted invoice data"""
    supplier: Literal["CNW", "TLE", "L&H"] = Field(..., description="Supplier name (must be CNW, TLE, or L&H)")
    invoice_number: str = Field(..., description="Invoice number")
    invoice_date: str = Field(..., description="Invoice date in ISO format. PDF date format is DD/MM/YYYY")
    
    subtotal: float = Field(0.0, description="Subtotal amount before tax")
    tax_amount: float = Field(0.0, description="Tax/GST amount")
    total_amount: float = Field(0.0, description="Total amount including tax")
    
    items: List[InvoiceItem] = Field(default_factory=list, description="Line items")
    
    @field_validator('supplier')
    def validate_supplier(cls, v):
        """Validate and normalize supplier name"""
        if not v:
            raise ValueError("Supplier is required")
        
        # Normalize the supplier name
        v_upper = str(v).upper().strip()
        
        # Check for exact matches
        if v_upper in ["CNW", "TLE", "L&H", "L & H"]:
            if v_upper == "L & H":
                return "L&H"
            return v_upper
        
        # Check for partial matches
        if "CNW" in v_upper:
            return "CNW"
        elif "TLE" in v_upper:
            return "TLE"
        elif "L&H" in v_upper or "L & H" in v_upper:
            return "L&H"
        
        # If no match found, raise an error
        raise ValueError(f"Supplier must be one of: CNW, TLE, or L&H. Got: {v}")
    
    @field_validator('invoice_date')
    def validate_date(cls, v):
        if v:
            try:
                # Try to parse the date to ensure it's valid
                datetime.fromisoformat(v.replace('/', '-'))
            except:
                # Try alternative formats
                for fmt in ['%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y']:
                    try:
                        dt = datetime.strptime(v, fmt)
                        return dt.date().isoformat()
                    except:
                        continue
        return v


class InvoiceParser:
    """Parse invoices using LlamaIndex"""

    def __init__(self):
        llm = OpenAI(model=settings.openai_model, temperature=0)
        self.sllm = llm.as_structured_llm(InvoiceData)
        self.pdf_reader = PDFReader()
    
    def parse_invoice(self, pdf_file: Path) -> InvoiceData:
        """Parse an invoice PDF file"""
        documents = self.pdf_reader.load_data(pdf_file)
        result = self.sllm.complete(documents[0].text)
        return json.loads(json.loads(result.model_dump_json(indent=2))['text'])
    
    
# Example usage and testing
if __name__ == "__main__":
    # Test with sample invoices
    parser = InvoiceParser()
    
    # Test with CNW invoice
    test_files = [
        Path("test_invoice.pdf")
    ]
    
    for pdf_file in test_files:
        if pdf_file.exists():
            try:
                logger.info(f"\nTesting with {pdf_file}")
                invoice_data = parser.parse_invoice(pdf_file)
                print(f"\n{pdf_file.name} - Extracted Data:")
                print(invoice_data)
            except Exception as e:
                logger.error(f"Failed to parse {pdf_file}: {e}")
