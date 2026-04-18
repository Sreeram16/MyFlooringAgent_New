from fastapi import FastAPI
from pydantic import BaseModel
from agent_openai import FlooringAgent
from fastapi.middleware.cors import CORSMiddleware
import uuid

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 🔥 STORE SESSIONS
SESSIONS = {}

class Request(BaseModel):
    message: str
    session_id: str = None

@app.post("/chat")
def chat(req: Request):

    # 🔥 create session if not exists
    session_id = req.session_id or str(uuid.uuid4())

    if session_id not in SESSIONS:
        SESSIONS[session_id] = FlooringAgent()

    agent = SESSIONS[session_id]

    response = agent.handle(req.message)

    return {
        "response": response,
        "session_id": session_id
    }