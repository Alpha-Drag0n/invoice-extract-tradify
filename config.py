"""
Configuration settings for the Invoice Processing Assistant
"""
import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Email Configuration
    
    # OpenAI Configuration for LlamaIndex
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = "gpt-4o"
    
    # Tradify API Configuration
    tradify_username: str = os.getenv("TRADIFY_USERNAME", "")
    tradify_password: str = os.getenv("TRADIFY_PASSWORD", "")
    
    # Job Number Pattern
    job_number_pattern: str = r"^JB\d{5}"  # Pattern for JB followed by 5 digits


    class Config:
        env_file = ".env"
        case_sensitive = False

# Create global settings instance
settings = Settings()
